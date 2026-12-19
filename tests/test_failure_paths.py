import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import API, assert_error, change_seed
from werkzeug.exceptions import MethodNotAllowed

import store
from app import REGISTRY
from errors import JournalError


@pytest.mark.parametrize(
    "name,field,value",
    [
        ("students", "student_id", ""),
        ("students", "student_id", "ＳＴ００１"),
        ("students", "name", " "),
        ("students", "parent_ids", [""]),
        ("students", "grade", True),
        ("students", "coach_id", "C999"),
        ("students", "status", "unknown"),
        ("coaches", "student_ids", []),
        ("progress_logs", "student_id", "ST999"),
        ("progress_logs", "logged_by", "C999"),
        ("roadmaps", "student_id", "ST999"),
        ("sessions", "summary_for_family", {}),
        ("sessions", "student_id", "ST999"),
        ("sessions", "mentor_id", "Ｍ０１"),
        ("sessions", "status", "unknown"),
        ("sessions", "duration_min", 0),
        ("faqs", "question", ""),
        ("faqs", "audience", "unknown"),
    ],
)
def test_invalid_source_fields_fail_startup(tmp_path, seed, name, field, value):
    change_seed(seed, name, lambda rows: rows[0].update({field: value}))
    with pytest.raises(ValueError):
        API(tmp_path, seed)


@pytest.mark.parametrize("name", ["parents", "faqs"])
def test_non_object_source_record_fails_startup(tmp_path, seed, name):
    change_seed(seed, name, lambda rows: rows.__setitem__(0, None))
    with pytest.raises(ValueError):
        API(tmp_path, seed)


def test_invalid_milestone_status_fails_startup(tmp_path, seed):
    change_seed(
        seed,
        "roadmaps",
        lambda rows: rows[0]["goals"][0]["milestones"][0].update(status="unknown"),
    )
    with pytest.raises(ValueError, match="milestone status"):
        API(tmp_path, seed)


@pytest.mark.parametrize("value", ["20261221T100000+0530", "2026-12-21T10:00:00"])
def test_seed_clock_requires_extended_aware_timestamp(tmp_path, seed, value):
    change_seed(seed, "meta", lambda meta: meta.update(now=value))
    with pytest.raises(ValueError):
        API(tmp_path, seed)


def test_duplicate_faq_identifier_fails_startup(tmp_path, seed):
    change_seed(seed, "faqs", lambda rows: rows.append(dict(rows[0])))
    with pytest.raises(ValueError, match="FAQ identity"):
        API(tmp_path, seed)


def test_absent_roadmap_contradiction_does_not_emit_warning(tmp_path, seed):
    def update(rows):
        next(row for row in rows if row["log_id"] == "L057")["text"] = (
            "Prototype submitted."
        )

    change_seed(seed, "progress_logs", update)
    api = API(tmp_path, seed)
    roadmap = api.ok("get_roadmap", {"student_id": "ST002"}, "ST002")
    assert "warnings" not in roadmap


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Are sessions held on 2026-12-32?", []),
        ("Are sessions held on 32/12/2026?", []),
        ("Move my dental appointment after my mentor session", []),
        ("Show me the privacy policy", ["F019"]),
        ("What payment methods can I use for my invoice due tomorrow?", ["F014"]),
        ("Can I change my mentor session?", ["F017"]),
        ("Can I switch to a different mentor for my next session?", ["F010"]),
        ("Can I request a refund for a concert?", []),
        ("?!;", []),
        ("What does Alcovia include for university applications?", ["F024"]),
    ],
)
def test_faq_relevance_boundaries(api, query, expected):
    results = api.ok("search_faqs", {"query": query})["results"]
    assert [row["faq_id"] for row in results] == expected


def test_unexpected_tool_error_does_not_expose_details(api, monkeypatch):
    def broken_handler(*args):
        raise RuntimeError("private internal record")

    monkeypatch.setitem(REGISTRY, "list_students", broken_handler)
    response = api.request("list_students", {})
    body = assert_error(response, "invalid_request", 500)
    assert "private internal record" not in str(body)


def test_method_error_without_allow_metadata_remains_json(api, monkeypatch):
    def broken_handler(*args):
        raise MethodNotAllowed()

    monkeypatch.setitem(REGISTRY, "list_students", broken_handler)
    assert_error(api.request("list_students", {}), "invalid_request", 405)


@pytest.mark.parametrize(
    "record",
    [
        [],
        {"tool": 5},
        {
            "tool": "log_feedback",
            "timestamp": "2026-12-21T10:00:00+05:30",
            "caller_id": "ST001",
            "role": "teen",
            "student_id": "ST001",
            "coach_id": "C01",
            "feedback_id": "FB-0002",
            "text": "bad counter",
        },
        {
            "tool": "reschedule_session",
            "timestamp": "2026-12-21T10:00:00+05:30",
            "caller_id": "ST001",
            "role": "teen",
            "student_id": "ST001",
            "session_id": "S001",
            "old_datetime": "2026-12-22T18:00:00+05:30",
            "new_datetime": "2026-12-28T15:00+05:30",
        },
    ],
)
def test_replay_rejects_invalid_event_records(tmp_path, record):
    journal = tmp_path / "actions_log.jsonl"
    journal.write_text(json.dumps(record) + "\n", encoding="utf-8")
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_replay_detects_file_change_during_loading(api, tmp_path, monkeypatch):
    api.ok("log_feedback", {"student_id": "ST001", "text": "saved"})
    apply_event = store.Store._apply_event

    def changing_event(instance, state, event):
        result = apply_event(instance, state, event)
        info = instance.journal_path.stat()
        os.utime(
            instance.journal_path, ns=(info.st_atime_ns, info.st_mtime_ns + 1000000000)
        )
        return result

    monkeypatch.setattr(store.Store, "_apply_event", changing_event)
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=api.path)


def test_journal_missing_during_operation_can_be_reset(api):
    api.ok("log_feedback", {"student_id": "ST001", "text": "saved"})
    api.path.unlink()
    assert_error(api.request("list_students", {}), "invalid_request", 500)
    assert not api.store.available
    api.reset()
    assert api.ok("list_students", {})["students"]


def test_lock_alias_detected_after_open(api, monkeypatch):
    original_signature = store.file_signature
    lock_inode = api.store.mutex_path.stat().st_ino
    calls = 0

    def changed(info):
        nonlocal calls
        signature = original_signature(info)
        if info.st_ino == lock_inode:
            calls += 1
            if calls == 2:
                return signature[:2] + (signature[2] + 1, signature[3])
        return signature

    with monkeypatch.context() as patch:
        patch.setattr(store, "file_signature", changed)
        assert_error(
            api.request(
                "log_feedback", {"student_id": "ST001", "text": "not committed"}
            ),
            "invalid_request",
            500,
        )
    assert api.events() == []
    assert (
        api.ok("log_feedback", {"student_id": "ST001", "text": "retry"})["feedback"][
            "feedback_id"
        ]
        == "FB-0001"
    )


def test_journal_change_just_before_write_fails_closed(api, monkeypatch):
    original_signature = store.file_signature
    inode = api.path.stat().st_ino
    calls = 0

    def changed(info):
        nonlocal calls
        signature = original_signature(info)
        if info.st_ino == inode:
            calls += 1
            if calls == 3:
                return signature[:2] + (signature[2] + 1, signature[3])
        return signature

    with monkeypatch.context() as patch:
        patch.setattr(store, "file_signature", changed)
        assert_error(
            api.request(
                "log_feedback", {"student_id": "ST001", "text": "not committed"}
            ),
            "invalid_request",
            500,
        )
    assert api.events() == [] and not api.store.available
    api.reset()


def test_short_journal_write_is_rolled_back(api, monkeypatch):
    original_open = Path.open

    class ShortWrite:
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            self.file.__enter__()
            return self

        def __exit__(self, *args):
            return self.file.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.file, name)

        def write(self, payload):
            return self.file.write(payload[: len(payload) // 2])

    def open_file(path, *args, **kwargs):
        file = original_open(path, *args, **kwargs)
        return (
            ShortWrite(file) if path == api.path and args and args[0] == "r+b" else file
        )

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", open_file)
        assert_error(
            api.request("log_feedback", {"student_id": "ST001", "text": "partial"}),
            "invalid_request",
            500,
        )
    assert api.path.read_bytes() == b"" and api.store.state.feedback_count == 0
    assert (
        api.ok("log_feedback", {"student_id": "ST001", "text": "retry"})["feedback"][
            "feedback_id"
        ]
        == "FB-0001"
    )


def test_post_write_signature_mismatch_stops_state_publication(
    api, tmp_path, monkeypatch
):
    original_signature = store.file_signature
    inode = api.path.stat().st_ino

    def changed(info):
        signature = original_signature(info)
        if info.st_ino == inode and info.st_size:
            return signature[:2] + (signature[2] + 1, signature[3])
        return signature

    with monkeypatch.context() as patch:
        patch.setattr(store, "file_signature", changed)
        assert_error(
            api.request(
                "log_feedback",
                {"student_id": "ST001", "text": "durable but unacknowledged"},
            ),
            "invalid_request",
            500,
        )
    assert not api.store.available and api.store.state.feedback_count == 0
    recovered = API(tmp_path, journal_path=api.path)
    assert recovered.store.state.feedback_count == 1


def test_failed_write_does_not_truncate_concurrent_external_bytes(api, monkeypatch):
    def failing_sync(descriptor):
        os.write(descriptor, b"external bytes\n")
        raise OSError("write interference")

    with monkeypatch.context() as patch:
        patch.setattr(store.os, "fsync", failing_sync)
        assert_error(
            api.request("log_feedback", {"student_id": "ST001", "text": "failed"}),
            "invalid_request",
            500,
        )
    assert not api.store.available and api.path.read_bytes().endswith(
        b"external bytes\n"
    )
    api.reset()


def test_failure_opening_journal_does_not_publish_state(api, monkeypatch):
    original_open = Path.open

    def open_file(path, *args, **kwargs):
        if path == api.path and args and args[0] == "r+b":
            raise PermissionError("journal unavailable")
        return original_open(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", open_file)
        assert_error(
            api.request("log_feedback", {"student_id": "ST001", "text": "failed"}),
            "invalid_request",
            500,
        )
    assert api.store.state.feedback_count == 0 and api.path.read_bytes() == b""
    api.reset()


def test_reset_failure_after_replacement_marks_state_unavailable(api, monkeypatch):
    api.ok("log_feedback", {"student_id": "ST001", "text": "saved"})
    original_signature = store.file_signature
    old_inode = api.path.stat().st_ino
    lock_inode = api.store.mutex_path.stat().st_ino

    def broken(info):
        if info.st_ino not in {old_inode, lock_inode}:
            raise OSError("stat after replacement failed")
        return original_signature(info)

    with monkeypatch.context() as patch:
        patch.setattr(store, "file_signature", broken)
        assert_error(api.client.post("/reset"), "invalid_request", 500)
    assert not api.store.available and api.path.read_bytes() == b""
    api.reset()
    assert api.store.state.feedback_count == 0


def test_posix_lock_dispatch_with_mocked_os_api(monkeypatch):
    calls = []
    handle = SimpleNamespace(
        seek=lambda offset: calls.append(("seek", offset)),
        fileno=lambda: 7,
    )
    fcntl = SimpleNamespace(
        LOCK_EX=2,
        LOCK_NB=4,
        flock=lambda descriptor, flags: calls.append(("flock", descriptor, flags)),
    )
    monkeypatch.setattr(store, "os", SimpleNamespace(name="posix"))
    monkeypatch.setitem(sys.modules, "fcntl", fcntl)
    store.acquire_mutex(handle)
    assert calls == [("seek", 0), ("flock", 7, 6)]
