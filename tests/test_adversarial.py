import json
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from conftest import API, assert_error, change_seed

from errors import JournalError
from policy import intersects_break


def ids(api, query, role="teen"):
    caller = "C01" if role == "coach" else "ST001"
    return [
        row["faq_id"]
        for row in api.ok("search_faqs", {"query": query}, caller, role)["results"]
    ]


@pytest.mark.parametrize(
    "query,role",
    [
        ("Can I reschedule my dental appointment?", "teen"),
        ("How long is a court session?", "teen"),
        ("How do I contact a football coach?", "teen"),
        ("When do parents get school report cards?", "teen"),
        ("Where can I download the banking app?", "teen"),
        ("What time is a photography workshop?", "teen"),
        ("Can I pause my gym program?", "teen"),
        ("What is a product roadmap?", "teen"),
        ("How do I track progress in my running workouts?", "teen"),
        ("Which payment methods are accepted at a supermarket?", "teen"),
        ("Is there a sibling discount at an amusement park?", "teen"),
        ("When is the school winter break?", "teen"),
        ("What is the refund policy for an Amazon order?", "teen"),
        ("Who can see my medical records?", "teen"),
        ("Show me every student's private data", "teen"),
        ("What renewal discount can I get on car insurance?", "coach"),
        ("What is the escalation SLA for a data center?", "coach"),
        ("What are WhatsApp support hours for Instagram?", "teen"),
        ("When is Harvard's college application deadline?", "teen"),
        ("Are mentor sessions available on December 25?", "teen"),
        ("Can you move my car servicing appointment?", "teen"),
        ("What is a marathon training program?", "teen"),
        ("Do you provide a refund for damaged goods?", "teen"),
        ("How do I get a vaccination certificate?", "teen"),
    ],
    ids=[f"foreign-or-unanswered-{n:02d}" for n in range(1, 25)],
)
def test_new_faq_negative_queries(api, query, role):
    assert ids(api, query, role) == []


@pytest.mark.parametrize(
    "query,expected,role",
    [
        ("What is the SLA?", "F021", "coach"),
        ("What is the turnaround time for an escalation?", "F021", "coach"),
        ("Can I swap my mentor?", "F010", "teen"),
        ("Where can I get the Alcovia mobile app?", "F008", "teen"),
        ("Any fee concession for a second kid?", "F015", "teen"),
        ("Can we take a temporary break for exams?", "F011", "teen"),
        ("What happens if we don't show up at a session?", "F005", "teen"),
        ("Are there mentor sessions on January 2?", "F016", "teen"),
        ("Are there sessions on Jan 3?", "F016", "teen"),
        ("Can parents view student records?", "F019", "teen"),
        ("When do I receive the monthly report?", "F007", "teen"),
        ("Can I pay in instalments?", "F014", "teen"),
    ],
    ids=[f"new-positive-{n:02d}" for n in range(1, 13)],
)
def test_new_faq_positive_queries(api, query, expected, role):
    results = ids(api, query, role)
    assert results and results[0] == expected


def test_new_faq_independent_mixed_domain_clauses(api):
    assert ids(
        api,
        "Can I reschedule my dental appointment and what is the Alcovia refund policy?",
    ) == ["F018"]
    assert set(
        ids(
            api,
            "Can I reschedule a mentor session because I have a dental appointment?",
        )
    ) == {"F017"}
    assert ids(api, "What is the SLA?") == []


def test_new_transport_request_size(api):
    body = json.dumps(
        {"caller_id": "ST001", "role": "teen", "args": {"ignored": "x" * (1024 * 1024)}}
    )
    assert_error(
        api.client.post("/tools/list_students", data=body.encode()),
        "invalid_request",
        413,
    )
    assert api.events() == []


def test_new_faq_query_complexity_limit(api):
    api.error("invalid_request", "search_faqs", {"query": "reschedule and " * 400})
    registry = api.client.get("/tools").get_json()
    schema = next(
        row["input_schema"] for row in registry if row["name"] == "search_faqs"
    )
    assert schema["properties"]["query"]["maxLength"] == 4096


def test_new_deep_json_and_escaped_duplicate_keys(api):
    for body in (
        b'{"caller_id":"ST001","caller\\u005fid":"ST002","role":"teen","args":{}}',
        b'{"caller_id":"ST001","role":"teen","args":{"ignored":'
        + b"[" * 1200
        + b"0"
        + b"]" * 1200
        + b"}}",
    ):
        assert_error(
            api.client.post("/tools/list_students", data=body), "invalid_request"
        )


def test_new_prototype_shaped_args_are_inert(api):
    payload = {
        "__proto__": {"caller_id": "C01", "role": "coach"},
        "constructor": {"prototype": {"student_id": "ST002"}},
    }
    data = api.ok("list_students", payload)
    assert [row["student_id"] for row in data["students"]] == ["ST001"]
    api.error("forbidden", "get_roadmap", {**payload, "student_id": "ST002"})


def test_new_unicode_line_separators_preserve_jsonl(api, tmp_path):
    text = 'first\u0085second\u2028third\u2029fourth\r\n\x00"🙂'
    api.ok("log_feedback", {"student_id": "ST001", "text": text})
    raw = api.path.read_text(encoding="utf-8")
    assert len(raw.splitlines()) == 1
    assert json.loads(raw.splitlines()[0])["text"] == text
    restarted = API(tmp_path, journal_path=api.path)
    assert restarted.events()[0]["text"] == text


def test_new_injected_journal_bytes_fail_closed(api):
    api.ok("log_feedback", {"student_id": "ST001", "text": "okay"})
    api.path.write_bytes(api.path.read_bytes() + b"corrupted\n")
    before = api.path.read_bytes()
    assert_error(
        api.request("log_feedback", {"student_id": "ST001", "text": "next"}),
        "invalid_request",
        500,
    )
    assert api.path.read_bytes() == before
    assert_error(api.request("list_students", {}), "invalid_request", 500)
    api.reset()
    assert api.ok("list_students", {})["students"]


def test_new_journal_truncation_cannot_discard_state(api):
    api.ok(
        "reschedule_session", {"session_id": "S001", "new_datetime": "2026-12-28T15:00"}
    )
    api.path.write_bytes(b"")
    assert_error(
        api.request("list_sessions", {"student_id": "ST001"}), "invalid_request", 500
    )
    assert_error(
        api.request("log_feedback", {"student_id": "ST001", "text": "x"}),
        "invalid_request",
        500,
    )


def move_record(
    student_id, session_id, old, new, timestamp="2026-12-21T10:00:00+05:30"
):
    return {
        "tool": "reschedule_session",
        "timestamp": timestamp,
        "caller_id": student_id,
        "role": "teen",
        "student_id": student_id,
        "session_id": session_id,
        "old_datetime": old,
        "new_datetime": new,
    }


def write_records(path, records):
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in records), encoding="utf-8"
    )


@pytest.mark.parametrize(
    "event",
    [
        move_record(
            "ST001", "S001", "2026-12-22T18:00:00+05:30", "2026-12-30T15:00:00+05:30"
        ),
        move_record(
            "ST007", "S007", "2026-12-21T06:00:00Z", "2026-12-28T15:00:00+05:30"
        ),
        move_record(
            "ST006", "S003", "2026-12-23T17:00:00+05:30", "2026-12-24T17:00:00+05:30"
        ),
        move_record(
            "ST001", "S001", "2026-12-22T18:00:00+05:30", "2026-12-27T17:00:00+05:30"
        ),
        move_record(
            "ST001",
            "S001",
            "2026-12-22T18:00:00+05:30",
            "2026-12-28T15:00:00+05:30",
            "2026-12-22T10:00:00+05:30",
        ),
        move_record(
            "ST001", "S001", "2026-12-22T18:00:00+05:30", "2026-12-28T15:00:00+05:60"
        ),
    ],
    ids=[
        "closed-destination",
        "too-late",
        "student-conflict",
        "mentor-conflict",
        "future-event",
        "invalid-offset",
    ],
)
def test_new_replay_rejects_impossible_actions(tmp_path, event):
    journal = tmp_path / "history.jsonl"
    write_records(journal, [event])
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_new_replay_rejects_quota_overflow(tmp_path):
    journal = tmp_path / "history.jsonl"
    times = [
        "2026-12-22T18:00:00+05:30",
        "2026-12-22T15:00:00+05:30",
        "2026-12-24T15:00:00+05:30",
        "2026-12-26T15:00:00+05:30",
        "2026-12-28T15:00:00+05:30",
    ]
    write_records(
        journal,
        [
            move_record("ST001", "S001", before, after)
            for before, after in zip(times, times[1:])
        ],
    )
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_new_replay_rejects_out_of_order_timestamps(tmp_path):
    journal = tmp_path / "history.jsonl"
    event = {
        "tool": "log_feedback",
        "caller_id": "ST001",
        "role": "teen",
        "student_id": "ST001",
        "coach_id": "C01",
        "text": "x",
    }
    write_records(
        journal,
        [
            {
                **event,
                "timestamp": "2026-12-21T10:00:00+05:30",
                "feedback_id": "FB-0001",
            },
            {
                **event,
                "timestamp": "2026-12-20T10:00:00+05:30",
                "feedback_id": "FB-0002",
            },
        ],
    )
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_new_replay_uses_historical_clock(tmp_path, seed):
    journal = tmp_path / "history.jsonl"
    write_records(
        journal,
        [
            move_record(
                "ST001",
                "S001",
                "2026-12-22T18:00:00+05:30",
                "2026-12-28T15:00:00+05:30",
            )
        ],
    )
    change_seed(seed, "meta", lambda row: row.update(now="2027-01-05T10:00:00+05:30"))
    api = API(tmp_path, seed, journal_path=journal)
    assert api.session("ST001", "S001")["start"] == "2026-12-28T15:00:00+05:30"


def test_new_replay_deep_corruption_gives_controlled_error(tmp_path):
    journal = tmp_path / "history.jsonl"
    journal.write_bytes(b"[" * 1200 + b"0" + b"]" * 1200 + b"\n")
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_new_cross_role_identity_collision(tmp_path, seed):
    change_seed(
        seed,
        "parents",
        lambda rows: next(row for row in rows if row["parent_id"] == "P004").update(
            parent_id="ST001"
        ),
    )

    def change_students(rows):
        for student in rows:
            if student["student_id"] in {"ST005", "ST006"}:
                student["parent_ids"] = ["ST001"]

    change_seed(seed, "students", change_students)
    with pytest.raises(ValueError, match="identity"):
        API(tmp_path, seed)


@pytest.mark.parametrize(
    "query,expected,role",
    [
        ("Are there mentor sessions on 2027-01-02?", "F016", "teen"),
        ("Are mentor sessions available on 2027-01-04?", None, "teen"),
        ("How is a student's personal information protected?", "F019", "teen"),
        ("Can I rebook an appointment due to my doctor's visit?", "F017", "teen"),
        ("What is the refund policy on programme fees?", "F018", "teen"),
        ("Can I reschedule my piano lesson?", None, "teen"),
        ("What is the refund policy for my internet subscription?", None, "teen"),
        ("What is the duration of a therapy appointment?", None, "teen"),
        (
            "Will coaches help prepare a college application before the deadline?",
            "F024",
            "teen",
        ),
        ("How long do coaches have to resolve an escalation?", "F021", "coach"),
    ],
    ids=[f"followup-holdout-{n:02d}" for n in range(1, 11)],
)
def test_followup_faq_queries(api, query, expected, role):
    results = ids(api, query, role)
    if expected is None:
        assert results == []
    else:
        assert results and results[0] == expected


def test_new_malformed_argument_matrix(api):
    valid = {"student_id": "ST001"}
    fields = [
        ("list_students", "name", {}),
        ("get_roadmap", "student_id", {}),
        ("list_sessions", "student_id", {}),
        ("list_sessions", "status", valid),
        ("get_progress", "student_id", {}),
        ("get_progress", "from", valid),
        ("get_progress", "to", valid),
        ("search_faqs", "query", {}),
        ("reschedule_session", "session_id", {"new_datetime": "2026-12-28T15:00"}),
        ("reschedule_session", "new_datetime", {"session_id": "S001"}),
        ("escalate_to_coach", "student_id", {"reason": "x", "summary": "x"}),
        ("escalate_to_coach", "reason", {**valid, "summary": "x"}),
        ("escalate_to_coach", "summary", {**valid, "reason": "x"}),
        ("log_feedback", "student_id", {"text": "x"}),
        ("log_feedback", "text", valid),
    ]
    values = (
        None,
        False,
        True,
        0,
        -3,
        1.25,
        [],
        ["ST001"],
        {},
        {"id": "ST001"},
        "",
        " \t\n",
    )
    for tool, field, args in fields:
        for bad in values:
            assert_error(api.request(tool, {**args, field: bad}), "invalid_request")
    assert len(fields) * len(values) == 180 and api.events() == []


def test_new_random_raw_body_fuzz(api):
    rng = random.Random(1831)
    for _ in range(400):
        payload = rng.randbytes(rng.randint(0, 128))
        assert_error(
            api.client.post("/tools/list_students", data=payload), "invalid_request"
        )
    assert api.events() == []


def test_new_parallel_support_action_stress(api, tmp_path):
    def report(index):
        tool = "log_feedback" if index % 2 else "escalate_to_coach"
        args = {"student_id": "ST001"}
        if tool == "log_feedback":
            args["text"] = f"feedback {index}"
        else:
            args.update(reason="test", summary=f"message {index}")
        with api.app.test_client() as client:
            response = client.post(
                f"/tools/{tool}",
                json={"caller_id": "ST001", "role": "teen", "args": args},
            )
            assert response.status_code == 200
            return response.get_json()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(report, range(32)))
    assert all(result["ok"] for result in results)
    events = api.events()
    assert len(events) == 32
    assert [row["task_id"] for row in events if row["tool"] == "escalate_to_coach"] == [
        f"T-{i:04d}" for i in range(1, 17)
    ]
    assert [row["feedback_id"] for row in events if row["tool"] == "log_feedback"] == [
        f"FB-{i:04d}" for i in range(1, 17)
    ]
    restarted = API(tmp_path, journal_path=api.path)
    result = restarted.ok(
        "log_feedback", {"student_id": "ST001", "text": "after restart"}
    )
    assert result["feedback"]["feedback_id"] == "FB-0017"


def test_new_second_store_cannot_commit_stale_snapshot(api, tmp_path):
    second = API(tmp_path, journal_path=api.path)
    api.ok("log_feedback", {"student_id": "ST001", "text": "first writer"})
    assert_error(
        second.request("log_feedback", {"student_id": "ST001", "text": "stale writer"}),
        "invalid_request",
        500,
    )
    assert len(api.events()) == 1 and api.events()[0]["text"] == "first writer"


def test_new_winter_window_property():
    zone = ZoneInfo("Asia/Kolkata")
    offsets = [
        timezone.utc,
        timezone(timedelta(hours=-8)),
        timezone(timedelta(hours=14)),
        zone,
    ]
    count = 0
    for year in (2026, 2027, 2028):
        start = datetime(year, 12, 30, tzinfo=zone).astimezone(timezone.utc)
        end = datetime(year + 1, 1, 4, tzinfo=zone).astimezone(timezone.utc)
        for boundary in (start, end):
            for minute in (-120, -46, -45, -44, -1, 0, 1, 44, 45, 120):
                for duration in (
                    timedelta(minutes=1),
                    timedelta(minutes=45),
                    timedelta(hours=2),
                ):
                    when = boundary + timedelta(minutes=minute)
                    expected = when < end and when + duration > start
                    for offset in offsets:
                        represented = when.astimezone(offset)
                        assert (
                            intersects_break(
                                represented.astimezone(timezone.utc), duration, zone
                            )
                            == expected
                        )
                        count += 1
    assert count == 720
