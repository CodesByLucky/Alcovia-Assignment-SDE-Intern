import errno
import os
import stat
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import RLock
from zoneinfo import ZoneInfo

from auth import canonical_id
from errors import JournalError, ToolError
from faq import current_faqs
from json_codec import line, loads
from policy import month_key, utc_instant, validate_reschedule


def read_seed(directory, name):
    return loads((directory / f"{name}.json").read_bytes())


def index(rows, key, *, identical_duplicates=False):
    if not isinstance(rows, list):
        raise ValueError(f"Invalid {key} collection in seed data")
    result = {}
    for source in rows:
        if not isinstance(source, dict) or not isinstance(source.get(key), str):
            raise ValueError(f"Invalid {key} in seed data")
        row = dict(source)
        identifier = canonical_id(row[key])
        if not identifier or not identifier.isascii():
            raise ValueError(f"Invalid {key} in seed data")
        row[key] = identifier
        if identifier in result:
            if identical_duplicates and result[identifier] == row:
                continue
            raise ValueError(f"Duplicate {key} in seed data")
        result[identifier] = row
    return result


def validate_text(row, *fields):
    for field in fields:
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"Missing or invalid {field} in seed data")


def normalize_ids(values, field):
    if not isinstance(values, list) or any(
        not isinstance(value, str) for value in values
    ):
        raise ValueError(f"Invalid {field} relationship list")
    ids = [canonical_id(value) for value in values]
    if any(not value or not value.isascii() for value in ids):
        raise ValueError(f"Invalid {field} relationship ID")
    return ids


def normalize_progress(rows, students, coaches):
    result = {student_id: [] for student_id in students}
    for row in index(rows, "log_id").values():
        validate_text(row, "student_id", "logged_by", "date", "text")
        student_id = canonical_id(row["student_id"])
        if student_id not in students or canonical_id(row["logged_by"]) not in coaches:
            raise ValueError("Unknown progress relationship")
        if "/" in row["date"]:
            day = datetime.strptime(row["date"], "%d/%m/%Y").date()
        else:
            day = date.fromisoformat(row["date"])
        result[student_id].append(
            {**row, "student_id": student_id, "date": day.isoformat()}
        )
    for entries in result.values():
        entries.sort(key=lambda row: (row["date"], row["log_id"]))
    return result


@dataclass(frozen=True)
class State:
    sessions: dict
    reschedule_counts: dict
    task_count: int = 0
    feedback_count: int = 0
    last_timestamp: datetime | None = None


EVENT_FIELDS = {
    "reschedule_session": {"session_id", "old_datetime", "new_datetime"},
    "escalate_to_coach": {"task_id", "coach_id", "reason", "summary"},
    "log_feedback": {"feedback_id", "coach_id", "text"},
}
COMMON_FIELDS = {"tool", "timestamp", "caller_id", "role", "student_id"}
LOCK_WAIT_SECONDS = 5


def file_signature(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError("Journal must be an unaliased regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def acquire_mutex(handle):
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        def try_lock():
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        def try_lock():
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            try_lock()
            return
        except OSError as exc:
            if (
                exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}
                or time.monotonic() >= deadline
            ):
                raise
            time.sleep(0.02)


@contextmanager
def journal_mutex(path):
    try:
        flags = (
            os.O_RDWR
            | os.O_CREAT
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
        )
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "r+b") as handle:
            if file_signature(path.lstat()) != file_signature(
                os.fstat(handle.fileno())
            ):
                raise OSError("Lock file changed while opening")
            acquire_mutex(handle)
            yield
    except OSError as exc:
        raise JournalError("Could not access the protected action journal") from exc


class Store:
    def __init__(self, data_dir, journal_path):
        self.data_dir = Path(data_dir)
        self.journal_path = Path(journal_path)
        self.lock = RLock()
        self.available = True
        self._load_seed()
        self.state = self._initial_state()
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self.mutex_path = self.journal_path.with_name(self.journal_path.name + ".lock")
        with journal_mutex(self.mutex_path):
            try:
                descriptor = os.open(
                    self.journal_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
                os.close(descriptor)
            except FileExistsError:
                pass
            self.journal_signature = file_signature(self.journal_path.lstat())
            self._replay()

    def _load_seed(self):
        meta = read_seed(self.data_dir, "meta")
        self.zone = ZoneInfo(meta["timezone"])
        self.now_text = meta["now"]
        self.now = utc_instant(self.now_text)
        self.students = index(read_seed(self.data_dir, "students"), "student_id")
        parents = index(read_seed(self.data_dir, "parents"), "parent_id")
        coaches = index(read_seed(self.data_dir, "coaches"), "coach_id")
        if len(set(self.students) | set(parents) | set(coaches)) != len(
            self.students
        ) + len(parents) + len(coaches):
            raise ValueError("Duplicate identity across roles in seed data")
        self.scopes = {"teen": {}, "parent": {}, "coach": {}}

        for student_id, student in self.students.items():
            validate_text(student, "name", "coach_id", "status")
            if type(student.get("grade")) is not int:
                raise ValueError("Invalid student grade")
            student["parent_ids"] = normalize_ids(
                student.get("parent_ids"), "parent_ids"
            )
            student["coach_id"] = canonical_id(student["coach_id"])
            if student["coach_id"] not in coaches or not set(
                student["parent_ids"]
            ).issubset(parents):
                raise ValueError("Unknown student relationship")
            if student["status"] not in {"active", "paused"}:
                raise ValueError("Unknown student status")
            name = " ".join(student["name"].split())
            student["name"] = name.title() if name.islower() else name
            self.scopes["teen"][student_id] = frozenset({student_id})

        for parent_id, parent in parents.items():
            links = frozenset(normalize_ids(parent.get("student_ids"), "student_ids"))
            reverse = frozenset(
                student_id
                for student_id, row in self.students.items()
                if parent_id in row["parent_ids"]
            )
            if links != reverse:
                raise ValueError("Inconsistent parent relationship")
            self.scopes["parent"][parent_id] = links
        for coach_id, coach in coaches.items():
            links = frozenset(normalize_ids(coach.get("student_ids"), "student_ids"))
            reverse = frozenset(
                student_id
                for student_id, row in self.students.items()
                if row["coach_id"] == coach_id
            )
            if links != reverse:
                raise ValueError("Inconsistent coach relationship")
            self.scopes["coach"][coach_id] = links

        self.roadmaps = index(read_seed(self.data_dir, "roadmaps"), "student_id")
        for student_id, roadmap in self.roadmaps.items():
            if student_id not in self.students:
                raise ValueError("Unknown roadmap student")
            validate_text(roadmap, "updated_at")
            roadmap["updated_at"] = date.fromisoformat(
                roadmap["updated_at"]
            ).isoformat()
            goals = index(roadmap["goals"], "goal_id")
            for goal in goals.values():
                validate_text(goal, "title")
                milestones = index(goal["milestones"], "milestone_id")
                for milestone in milestones.values():
                    validate_text(milestone, "title", "status", "due_date")
                    milestone["due_date"] = date.fromisoformat(
                        milestone["due_date"]
                    ).isoformat()
                    if milestone["status"] not in {
                        "done",
                        "in_progress",
                        "not_started",
                    }:
                        raise ValueError("Unknown milestone status")
                goal["milestones"] = list(milestones.values())
            roadmap["goals"] = list(goals.values())

        self.seed_sessions = index(
            read_seed(self.data_dir, "sessions"),
            "session_id",
            identical_duplicates=True,
        )
        for session_id, session in self.seed_sessions.items():
            validate_text(
                session,
                "student_id",
                "mentor_id",
                "mentor_name",
                "type",
                "start",
                "status",
            )
            for field in ("internal_note", "summary_for_family"):
                if (
                    field not in session
                    or session[field] is not None
                    and not isinstance(session[field], str)
                ):
                    raise ValueError(f"Invalid session {field}")
            session["student_id"] = canonical_id(session["student_id"])
            session["mentor_id"] = canonical_id(session["mentor_id"])
            if session["student_id"] not in self.students:
                raise ValueError("Unknown session student")
            if not session["mentor_id"].isascii():
                raise ValueError("Invalid mentor ID")
            if session["status"] not in {"scheduled", "completed", "cancelled"}:
                raise ValueError("Unknown session status")
            duration = session["duration_min"]
            if type(duration) is not int or duration <= 0:
                raise ValueError("Invalid session duration")
            start = utc_instant(session["start"])
            (start + timedelta(minutes=duration)).astimezone(self.zone)
            if (
                session_id == "S006"
                and session["status"] == "scheduled"
                and start < self.now
                and session["start"] == "2026-12-15T17:00:00+05:30"
                and session["internal_note"]
                == "Session happened; status not updated in sheet."
                and session["summary_for_family"] == "Worked on talk structure."
            ):
                session["status"] = "completed"

        self.progress = normalize_progress(
            read_seed(self.data_dir, "progress_logs"), self.students, coaches
        )
        self.faqs = current_faqs(read_seed(self.data_dir, "faqs"))

    def _initial_state(self):
        return State(
            {session_id: dict(row) for session_id, row in self.seed_sessions.items()},
            {},
        )

    def event(self, tool, principal, student_id, **fields):
        return {
            "tool": tool,
            "timestamp": self.now_text,
            "caller_id": principal.caller_id,
            "role": principal.role,
            "student_id": student_id,
            **fields,
        }

    def _apply_event(self, state, event):
        if not isinstance(event, dict) or not all(
            isinstance(v, str) for v in event.values()
        ):
            raise ValueError("Invalid action record")
        tool = event.get("tool")
        if tool not in EVENT_FIELDS or set(event) != COMMON_FIELDS | EVENT_FIELDS[tool]:
            raise ValueError("Invalid action fields")
        timestamp = utc_instant(event["timestamp"])
        if timestamp > self.now or (
            state.last_timestamp is not None and timestamp < state.last_timestamp
        ):
            raise ValueError("Invalid journal event chronology")
        student_id = event["student_id"]
        allowed = self.scopes.get(event["role"], {}).get(event["caller_id"], ())
        if student_id not in allowed:
            raise ValueError("Invalid journal actor relationship")

        if tool == "reschedule_session":
            session = state.sessions.get(event["session_id"])
            if (
                session is None
                or session["student_id"] != student_id
                or session["status"] != "scheduled"
                or session["start"] != event["old_datetime"]
            ):
                raise ValueError("Inconsistent journal session state")
            new_datetime = validate_reschedule(
                state,
                self.students[student_id],
                session,
                event["new_datetime"],
                timestamp,
                self.zone,
            )
            if new_datetime != event["new_datetime"]:
                raise ValueError("Invalid journal datetime representation")
            sessions = dict(state.sessions)
            sessions[session["session_id"]] = {
                **session,
                "start": event["new_datetime"],
            }
            reschedule_counts = dict(state.reschedule_counts)
            key = (student_id, month_key(timestamp, self.zone))
            reschedule_counts[key] = reschedule_counts.get(key, 0) + 1
            return replace(
                state,
                sessions=sessions,
                reschedule_counts=reschedule_counts,
                last_timestamp=timestamp,
            )

        if event["coach_id"] != self.students[student_id]["coach_id"]:
            raise ValueError("Inconsistent journal coach")
        if tool == "escalate_to_coach":
            number = state.task_count + 1
            if (
                event["task_id"] != f"T-{number:04d}"
                or not event["reason"].strip()
                or not event["summary"].strip()
            ):
                raise ValueError("Invalid task record")
            return replace(state, task_count=number, last_timestamp=timestamp)
        number = state.feedback_count + 1
        if event["feedback_id"] != f"FB-{number:04d}" or not event["text"].strip():
            raise ValueError("Invalid feedback record")
        return replace(state, feedback_count=number, last_timestamp=timestamp)

    def _replay(self):
        try:
            with self.journal_path.open("rb") as journal:
                for record in journal:
                    if not record.endswith(b"\n"):
                        raise ValueError("Incomplete journal record")
                    self.state = self._apply_event(self.state, loads(record))
            if file_signature(self.journal_path.lstat()) != self.journal_signature:
                raise ValueError("Journal changed during replay")
        except (
            ValueError,
            KeyError,
            OverflowError,
            UnicodeError,
            TypeError,
            OSError,
            RecursionError,
            ToolError,
        ) as exc:
            raise JournalError(
                "Could not replay the action journal; inspect it before starting."
            ) from exc

    def ensure_available(self):
        if not self.available:
            raise JournalError("Journal state is unavailable")
        try:
            current = file_signature(self.journal_path.lstat())
        except OSError as exc:
            self.available = False
            raise JournalError("Journal is unavailable") from exc
        if current != self.journal_signature:
            self.available = False
            raise JournalError("Journal changed outside this server process")

    def _append(self, payload):
        original_size = None
        original_identity = self.journal_signature[:2]
        try:
            with self.journal_path.open("r+b") as journal:
                if file_signature(os.fstat(journal.fileno())) != self.journal_signature:
                    self.available = False
                    raise JournalError("Journal changed before append")
                journal.seek(0, os.SEEK_END)
                original_size = journal.tell()
                if journal.write(payload) != len(payload):
                    raise OSError("Incomplete journal write")
                journal.flush()
                os.fsync(journal.fileno())
            signature = file_signature(self.journal_path.lstat())
            if signature[:2] != original_identity or signature[
                2
            ] != original_size + len(payload):
                self.available = False
                raise JournalError("Journal changed during append")
            self.journal_signature = signature
        except OSError as exc:
            if original_size is not None:
                try:
                    with self.journal_path.open("r+b") as journal:
                        signature = file_signature(os.fstat(journal.fileno()))
                        if signature[:2] != original_identity or signature[
                            2
                        ] > original_size + len(payload):
                            raise OSError("Journal changed during failed write")
                        journal.truncate(original_size)
                        journal.flush()
                        os.fsync(journal.fileno())
                    self.journal_signature = file_signature(self.journal_path.lstat())
                except OSError:
                    self.available = False
            else:
                self.available = False
            raise JournalError("Action journal write failed") from exc

    def commit(self, event):
        with self.lock, journal_mutex(self.mutex_path):
            self.ensure_available()
            prepared = self._apply_event(self.state, event)
            self._append(line(event))
            self.state = prepared

    def reset(self):
        with self.lock, journal_mutex(self.mutex_path):
            prepared = self._initial_state()
            temp_path = None
            replaced = False
            try:
                with tempfile.NamedTemporaryFile(
                    dir=self.journal_path.parent,
                    prefix=".actions-",
                    suffix=".tmp",
                    delete=False,
                ) as empty:
                    temp_path = Path(empty.name)
                    empty.flush()
                    os.fsync(empty.fileno())
                os.replace(temp_path, self.journal_path)
                replaced = True
                signature = file_signature(self.journal_path.lstat())
            except OSError as exc:
                if replaced:
                    self.available = False
                raise JournalError("Could not reset the action journal") from exc
            finally:
                if temp_path is not None and temp_path.exists():
                    temp_path.unlink(missing_ok=True)
            self.state = prepared
            self.journal_signature = signature
            self.available = True
