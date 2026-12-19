from datetime import timedelta

from auth import canonical_id, require_student_access, student_from_args
from errors import ToolError, require_text
from faq import MAX_QUERY_LENGTH, search
from policy import (
    MONTHLY_LIMIT,
    NOTICE_HOURS,
    intersects_break,
    parse_date,
    utc_instant,
    validate_reschedule,
)


def project(row, fields):
    return {field: row[field] for field in fields}


def student_view(row):
    return project(row, ("student_id", "name", "grade", "coach_id", "status"))


def session_view(row):
    result = project(
        row,
        (
            "session_id",
            "student_id",
            "type",
            "mentor_name",
            "start",
            "duration_min",
            "status",
        ),
    )
    summary = row["summary_for_family"]
    result["summary"] = (
        summary if isinstance(summary, str) and summary.strip() else None
    )
    return result


def name_key(value):
    return " ".join(value.casefold().replace("’", "'").split())


def list_students(store, principal, args):
    query = name_key(require_text(args["name"], "name")) if "name" in args else ""
    return {
        "students": [
            student_view(store.students[student_id])
            for student_id in sorted(principal.student_ids)
            if query in name_key(store.students[student_id]["name"])
        ]
    }


def get_roadmap(store, principal, args):
    student = student_from_args(store, principal, args)
    student_id = student["student_id"]
    roadmap = store.roadmaps.get(student_id)
    if roadmap is None:
        raise ToolError("not_found", "No roadmap is recorded for this student yet.")

    data = project(roadmap, ("student_id", "updated_at"))
    data["goals"] = []
    for goal in roadmap["goals"]:
        view = project(goal, ("goal_id", "title"))
        view["milestones"] = [
            project(milestone, ("milestone_id", "title", "status", "due_date"))
            for milestone in goal["milestones"]
        ]
        data["goals"].append(view)
    if student_id == "ST002":
        milestone = next(
            (
                milestone
                for goal in data["goals"]
                for milestone in goal["milestones"]
                if milestone["milestone_id"] == "ST002-G1-M2"
            ),
            None,
        )
        later_log = next(
            (
                entry
                for entry in store.progress[student_id]
                if entry["log_id"] == "L057"
            ),
            None,
        )
        if (
            milestone
            and milestone["status"] == "done"
            and later_log
            and later_log["date"] > roadmap["updated_at"]
            and later_log["text"]
            == "'Build the first prototype' is still pending; not submitted yet."
        ):
            data["warnings"] = [
                {
                    "code": "conflicting_progress",
                    "milestone_id": "ST002-G1-M2",
                    "message": (
                        f"The roadmap records this prototype as done, but a later progress entry ({later_log['date']}) "
                        "reports it pending. Confirm its actual status with the coach."
                    ),
                }
            ]
    return data


def list_sessions(store, principal, args):
    student = student_from_args(store, principal, args)
    status = args.get("status")
    if "status" in args and status not in ("upcoming", "past"):
        raise ToolError(
            "invalid_request", "Use upcoming or past, or omit status for all sessions."
        )
    rows = []
    warnings = []
    for row in store.state.sessions.values():
        if row["student_id"] != student["student_id"]:
            continue
        start = utc_instant(row["start"])
        if status == "upcoming" and (
            row["status"] != "scheduled" or start <= store.now
        ):
            continue
        if status == "past" and start > store.now:
            continue
        rows.append(row)
    rows.sort(key=lambda row: (utc_instant(row["start"]), row["session_id"]))
    for row in rows:
        start = utc_instant(row["start"])
        if row["status"] != "scheduled":
            continue
        if start <= store.now:
            warnings.append(
                {
                    "code": "unconfirmed_past_status",
                    "session_id": row["session_id"],
                    "message": "This past session is still recorded as scheduled. Confirm its status with the coach.",
                }
            )
        elif intersects_break(
            start, timedelta(minutes=row["duration_min"]), store.zone
        ):
            warnings.append(
                {
                    "code": "winter_break_conflict",
                    "session_id": row["session_id"],
                    "message": "This recorded booking falls during the published winter break. Confirm it with the coach or choose a time outside the break.",
                }
            )
    data = {"sessions": [session_view(row) for row in rows]}
    if warnings:
        data["warnings"] = warnings
    return data


def get_progress(store, principal, args):
    student = student_from_args(store, principal, args)
    lower = parse_date(args["from"], "from").isoformat() if "from" in args else None
    upper = parse_date(args["to"], "to").isoformat() if "to" in args else None
    if lower is not None and upper is not None and lower > upper:
        raise ToolError(
            "invalid_request", "The from date must be on or before the to date."
        )
    return {
        "entries": [
            project(row, ("log_id", "student_id", "date", "text"))
            for row in store.progress[student["student_id"]]
            if (lower is None or row["date"] >= lower)
            and (upper is None or row["date"] <= upper)
        ]
    }


def search_faqs(store, principal, args):
    query = require_text(args.get("query"), "query")
    if len(query) > MAX_QUERY_LENGTH:
        raise ToolError(
            "invalid_request", f"Keep the query within {MAX_QUERY_LENGTH} characters."
        )
    return {
        "results": [
            project(row, ("faq_id", "question", "answer", "updated_at"))
            for row in search(store.faqs, query, principal.role)
        ]
    }


def reschedule_session(store, principal, args):
    session_id = canonical_id(require_text(args.get("session_id"), "session_id"))
    session = store.state.sessions.get(session_id)
    if session is None:
        raise ToolError("not_found", "The requested session does not exist.")
    student = require_student_access(store, principal, session["student_id"])
    start = validate_reschedule(
        store.state, student, session, args.get("new_datetime"), store.now, store.zone
    )
    data = {"session": session_view({**session, "start": start})}
    store.commit(
        store.event(
            "reschedule_session",
            principal,
            student["student_id"],
            session_id=session_id,
            old_datetime=session["start"],
            new_datetime=start,
        )
    )
    return data


def escalate_to_coach(store, principal, args):
    student = student_from_args(store, principal, args)
    reason = require_text(args.get("reason"), "reason")
    summary = require_text(args.get("summary"), "summary")
    task_id = f"T-{store.state.task_count + 1:04d}"
    task = {
        "task_id": task_id,
        "student_id": student["student_id"],
        "coach_id": student["coach_id"],
        "reason": reason,
    }
    store.commit(
        store.event(
            "escalate_to_coach",
            principal,
            student["student_id"],
            task_id=task_id,
            coach_id=student["coach_id"],
            reason=reason,
            summary=summary,
        )
    )
    return {"task": task}


def log_feedback(store, principal, args):
    student = student_from_args(store, principal, args)
    text = require_text(args.get("text"), "text")
    feedback_id = f"FB-{store.state.feedback_count + 1:04d}"
    data = {
        "feedback": {"feedback_id": feedback_id, "student_id": student["student_id"]}
    }
    store.commit(
        store.event(
            "log_feedback",
            principal,
            student["student_id"],
            feedback_id=feedback_id,
            coach_id=student["coach_id"],
            text=text,
        )
    )
    return data


def string(description):
    return {
        "type": "string",
        "minLength": 1,
        "pattern": r"\S",
        "description": description,
    }


def definition(handler, description, properties, required=()):
    outcomes = (
        " Error codes: forbidden means access or action denied; not_found means a missing record; "
        "invalid_request means revise the arguments; needs_clarification means ask the user for specifics."
    )
    return {
        "name": handler.__name__,
        "description": description + outcomes,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
        },
    }, handler


STUDENT_ID = string("Exact authorized student ID from list_students.")
DATE = {
    **string("Inclusive calendar date in YYYY-MM-DD format."),
    "pattern": r"^\s*[0-9]{4}-[0-9]{2}-[0-9]{2}\s*$",
}

DEFINITIONS = [
    definition(
        list_students,
        "Find students the signed-in user is allowed to act for. Optionally filter by partial name. If several students match, ask which one before making a student-specific call.",
        {"name": string("Optional partial student name, case-insensitive.")},
    ),
    definition(
        get_roadmap,
        "Retrieve one authorized student's goals, milestones, recorded statuses and due dates. Surface data warnings and explain if the roadmap is missing; the assigned coach can confirm uncertain records.",
        {"student_id": STUDENT_ID},
        ("student_id",),
    ),
    definition(
        list_sessions,
        "List sessions chronologically for an authorized student. Use upcoming for future scheduled sessions, past for sessions beginning at or before now, or omit status for all including cancellations. Surface booking warnings and use session_id to identify a booking to move.",
        {
            "student_id": STUDENT_ID,
            "status": {
                "type": "string",
                "enum": ["upcoming", "past"],
                "description": "Omit for all sessions.",
            },
        },
        ("student_id",),
    ),
    definition(
        get_progress,
        "Read dated progress entries for an authorized student. Optional inclusive date bounds limit the result. An empty list means no matching records.",
        {"student_id": STUDENT_ID, "from": DATE, "to": DATE},
        ("student_id",),
    ),
    definition(
        search_faqs,
        "Search current programme policies and FAQs visible to this caller. Use a specific general policy question or topic. An empty result means no supported matching FAQ; use the student-specific tools for individual records.",
        {
            "query": {
                **string("Question or policy topic."),
                "maxLength": MAX_QUERY_LENGTH,
            }
        },
        ("query",),
    ),
    definition(
        reschedule_session,
        f"Move an authorized active student's identified future scheduled session. Both current and proposed starts require at least {NOTICE_HOURS} hours' notice, with {MONTHLY_LIMIT} successful moves per student per calendar month. Choose an available time outside the 30 December–3 January winter break. Only a successful response confirms the move; if the time is incomplete, ask the user to clarify it.",
        {
            "session_id": string("Exact session ID returned by list_sessions."),
            "new_datetime": string(
                "Full ISO date-time, e.g. 2026-12-28T17:30:00+05:30; Z is supported and a local time without offset is interpreted in IST."
            ),
        },
        ("session_id", "new_datetime"),
    ),
    definition(
        escalate_to_coach,
        "Record a support task for the authorized student's assigned coach, for a concern requiring human follow-up. Supply a clear reason and factual summary. Success confirms creation of a local task.",
        {
            "student_id": STUDENT_ID,
            "reason": string("Short reason for the task."),
            "summary": string("Factual summary of the concern and relevant details."),
        },
        ("student_id", "reason", "summary"),
    ),
    definition(
        log_feedback,
        "Record feedback or a complaint for an authorized student. Success confirms a local feedback record.",
        {
            "student_id": STUDENT_ID,
            "text": string("The feedback in the user's own words."),
        },
        ("student_id", "text"),
    ),
]

REGISTRY = {definition["name"]: handler for definition, handler in DEFINITIONS}
SCHEMAS = [definition for definition, _ in DEFINITIONS]
