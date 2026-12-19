import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from conftest import API, change_seed, source

OWNER = {row["session_id"]: row["student_id"] for row in source("sessions")}


def move(api, session_id, target, caller=None, role="teen"):
    owner = OWNER.get(session_id, "ST013")
    caller = caller or owner
    previous = api.session(owner, session_id, caller, role)
    count = len(api.events())
    result = api.ok(
        "reschedule_session",
        {"session_id": session_id, "new_datetime": target},
        caller,
        role,
    )["session"]
    assert {k: v for k, v in result.items() if k != "start"} == {
        k: v for k, v in previous.items() if k != "start"
    }
    assert api.session(owner, session_id, caller, role) == result
    events = api.events()
    assert len(events) == count + 1
    assert events[-1] == {
        "tool": "reschedule_session",
        "timestamp": "2026-12-21T10:00:00+05:30",
        "caller_id": caller,
        "role": role,
        "student_id": owner,
        "session_id": session_id,
        "old_datetime": previous["start"],
        "new_datetime": result["start"],
    }
    return result


def refuse(api, session_id, target, code, caller=None, role="teen"):
    return api.error(
        code,
        "reschedule_session",
        {"session_id": session_id, "new_datetime": target},
        caller or OWNER.get(session_id, "ST013"),
        role,
    )


def test_E01_sample_move(api):
    result = move(api, "S005", "2026-12-28T17:30:00+05:30", "P014", "parent")
    assert result["start"] == "2026-12-28T17:30:00+05:30"


@pytest.mark.parametrize(
    "session_id,target",
    [
        ("S006", "2026-12-29T15:00"),
        ("S008", "2026-12-29T15:00"),
        ("S009", "2026-12-29T15:00"),
        ("S007", "2026-12-28T15:00"),
    ],
    ids=["E02", "E03", "E04", "E05"],
)
def test_E02_to_E05_immovable_current_booking(api, session_id, target):
    refuse(api, session_id, target, "forbidden")


def test_E06_exact_notice(api):
    assert (
        move(api, "S001", "2026-12-21T22:00:00+05:30")["start"]
        == "2026-12-21T22:00:00+05:30"
    )


def test_E07_one_second_before_notice(api):
    refuse(api, "S001", "2026-12-21T21:59:59+05:30", "invalid_request")


def test_E08_past_or_now_target(api):
    for target in ("2026-12-21T10:00", "2026-12-20T20:00"):
        refuse(api, "S001", target, "invalid_request")


def test_E09_utc_notice_boundary(api):
    assert move(api, "S001", "2026-12-21T16:30Z")["start"] == "2026-12-21T16:30:00Z"


def test_E10_utc_before_notice(api):
    refuse(api, "S001", "2026-12-21T16:29:59Z", "invalid_request")


@pytest.mark.parametrize(
    "target", ["2026-12-22T18:00:00+05:30", "2026-12-22T12:30:00Z"], ids=["E11", "E12"]
)
def test_E11_to_E12_noop_equivalent_instant(api, target):
    refuse(api, "S001", target, "invalid_request")


def test_E13_date_only_clarification(api):
    refuse(api, "S001", "2026-12-28", "needs_clarification")


def test_E14_local_time(api):
    assert move(api, "S001", "2026-12-28T15:00")["start"] == "2026-12-28T15:00:00+05:30"


def test_E15_malformed_target(api):
    for value in (
        "2026-02-30T15:00",
        "2026-12-28T15:00+99:00",
        "15:00",
        "tomorrow",
        None,
        123,
        {},
    ):
        refuse(api, "S001", value, "invalid_request")
    api.error("invalid_request", "reschedule_session", {"session_id": "S001"})


@pytest.mark.parametrize(
    "target,expected",
    [
        ("2026-12-30T00:00", "invalid_request"),
        ("2027-01-03T23:59", "invalid_request"),
        ("2027-01-04T00:00", "success"),
        ("2026-12-29T18:30Z", "invalid_request"),
        ("2027-01-03T18:30Z", "success"),
        ("2026-12-29T23:15", "success"),
        ("2026-12-29T23:16", "invalid_request"),
    ],
    ids=[f"E{i:02d}" for i in range(16, 23)],
)
def test_E16_to_E22_closure_boundaries(api, target, expected):
    if expected == "success":
        move(api, "S001", target)
    else:
        refuse(api, "S001", target, expected)


def test_E23_move_out_of_inconsistent_booking(api):
    assert "warnings" in api.ok(
        "list_sessions", {"student_id": "ST015"}, "P015", "parent"
    )
    move(api, "S068", "2027-01-04T17:30", "P015", "parent")
    assert "warnings" not in api.ok(
        "list_sessions", {"student_id": "ST015"}, "P015", "parent"
    )


def test_E24_move_within_break_refused(api):
    refuse(api, "S068", "2027-01-02T15:00", "invalid_request")


def test_E25_student_overlap_exact(api):
    refuse(api, "S003", "2026-12-24T17:00", "invalid_request")


def test_E26_partial_overlaps(api):
    for target in ("2026-12-24T16:45", "2026-12-24T17:30"):
        refuse(api, "S003", target, "invalid_request")


def test_E27_student_adjacent(api):
    move(api, "S003", "2026-12-24T17:45")


def test_E28_student_overlap_different_offset(api):
    refuse(api, "S003", "2026-12-24T11:30Z", "invalid_request")


def test_E29_mentor_overlap_privacy(api):
    body = refuse(api, "S001", "2026-12-27T17:00", "invalid_request")
    message = body["error"]["message"]
    assert message == "The requested time is unavailable. Choose another time."
    assert all(value not in message for value in ("ST008", "S044", "Tara", "M01"))


def test_E30_mentor_adjacent(api):
    move(api, "S001", "2026-12-27T17:45")


def test_E31_cancelled_slot_available(api):
    move(api, "S028", "2026-12-23T18:00")
    assert api.session("ST004", "S009")["status"] == "cancelled"


def test_E32_paused_student(tmp_path, seed):
    def edit(rows):
        rows.append(
            {
                **next(r for r in rows if r["session_id"] == "S001"),
                "session_id": "S900",
                "student_id": "ST013",
            }
        )

    change_seed(seed, "sessions", edit)
    api = API(tmp_path, seed)
    refuse(api, "S900", "2026-12-28T15:00", "forbidden")


@pytest.mark.parametrize(
    "current,expected",
    [
        ("2026-12-21T22:00:00+05:30", "success"),
        ("2026-12-21T21:59:59+05:30", "forbidden"),
        ("2026-12-21T10:00:00+05:30", "forbidden"),
    ],
    ids=["E33", "E34", "E35"],
)
def test_E33_to_E35_current_start_boundary(tmp_path, seed, current, expected):
    def edit(rows):
        next(r for r in rows if r["session_id"] == "S001")["start"] = current

    change_seed(seed, "sessions", edit)
    api = API(tmp_path, seed)
    if expected == "success":
        move(api, "S001", "2026-12-28T15:00")
    else:
        refuse(api, "S001", "2026-12-28T15:00", expected)


def three_moves_for_st006(api):
    move(api, "S003", "2026-12-22T15:00", "P004", "parent")
    move(api, "S004", "2026-12-25T15:00", "C02", "coach")
    move(api, "S036", "2026-12-28T15:00", "ST006", "teen")


def test_E36_three_shared_moves_and_fourth_refused(api):
    three_moves_for_st006(api)
    refuse(api, "S003", "2026-12-27T15:00", "forbidden", "P004", "parent")
    assert len(api.events()) == 3
    assert api.session("ST006", "S003")["start"] == "2026-12-22T15:00:00+05:30"


def test_E37_sibling_independent_quota(api):
    three_moves_for_st006(api)
    move(api, "S002", "2026-12-28T16:00", "P004", "parent")
    assert len(api.events()) == 4


def test_E38_shared_quota_across_parents(api):
    move(api, "S044", "2026-12-22T15:00", "P006", "parent")
    move(api, "S044", "2026-12-24T15:00", "P007", "parent")
    move(api, "S044", "2026-12-26T15:00", "C01", "coach")
    refuse(api, "S044", "2026-12-28T15:00", "forbidden", "ST008", "teen")


def test_E39_quota_month_of_action_not_session(api):
    move(api, "S001", "2027-01-04T15:00")
    move(api, "S001", "2027-01-06T15:00")
    move(api, "S001", "2027-01-08T15:00")
    refuse(api, "S001", "2026-12-28T15:00", "forbidden")
    assert all(event["timestamp"].startswith("2026-12") for event in api.events())


def test_E40_failures_do_not_consume_quota(api):
    move(api, "S001", "2026-12-22T15:00")
    move(api, "S001", "2026-12-24T15:00")
    for target in ("2026-12-24T15:00", "2026-12-30T15:00", "not a date"):
        refuse(api, "S001", target, "invalid_request")
    refuse(api, "S001", "2026-12-28T15:00", "forbidden", "P002", "parent")
    move(api, "S001", "2026-12-26T15:00")
    assert len(api.events()) == 3


def test_E41_repeated_same_session_events(api):
    for value in ("2026-12-22T15:00", "2026-12-24T15:00", "2026-12-26T15:00"):
        move(api, "S001", value)
        refuse(api, "S001", value, "invalid_request")
    refuse(api, "S001", "2026-12-28T15:00", "forbidden")
    assert len(api.events()) == 3


def test_E42_order_changes_after_move(api):
    move(api, "S001", "2027-01-06T18:00")
    result = api.ok("list_sessions", {"student_id": "ST001", "status": "upcoming"})[
        "sessions"
    ]
    assert [row["session_id"] for row in result] == ["S016", "S001"]


def test_E43_updated_slot_blocks_overlap(api):
    move(api, "S003", "2026-12-26T15:00")
    refuse(api, "S004", "2026-12-26T15:15", "invalid_request")


def test_E44_vacated_slot_usable(api):
    move(api, "S003", "2026-12-26T15:00")
    move(api, "S004", "2026-12-23T17:00")


def concurrent_moves(api, pairs):
    barrier = Barrier(len(pairs))

    def call(pair):
        session, target = pair
        with api.app.test_client() as client:
            barrier.wait(timeout=5)
            return client.post(
                "/tools/reschedule_session",
                json={
                    "caller_id": "ST006",
                    "role": "teen",
                    "args": {"session_id": session, "new_datetime": target},
                },
            ).get_json()

    with ThreadPoolExecutor(max_workers=len(pairs)) as pool:
        return list(pool.map(call, pairs))


def test_E45_concurrent_quota_race(api):
    move(api, "S003", "2026-12-22T15:00")
    move(api, "S004", "2026-12-25T15:00")
    results = concurrent_moves(
        api, [("S036", "2026-12-28T15:00"), ("S003", "2026-12-27T15:00")]
    )
    assert sum(result["ok"] for result in results) == 1
    assert [r["error"]["code"] for r in results if not r["ok"]] == ["forbidden"]
    assert len(api.events()) == 3


def test_E46_concurrent_overlap_race(api):
    results = concurrent_moves(
        api, [("S003", "2026-12-26T15:00"), ("S004", "2026-12-26T15:00")]
    )
    assert sum(result["ok"] for result in results) == 1
    assert [r["error"]["code"] for r in results if not r["ok"]] == ["invalid_request"]
    assert len(api.events()) == 1


def test_E47_only_start_is_writable(api):
    prior = api.session("ST001", "S001")
    result = api.ok(
        "reschedule_session",
        {
            "session_id": "S001",
            "new_datetime": "2026-12-28T15:00",
            "status": "completed",
            "duration_min": 300,
            "mentor_id": "M99",
            "summary": "Injected",
            "student_id": "ST002",
        },
    )["session"]
    assert result == {**prior, "start": "2026-12-28T15:00:00+05:30"}


def test_E48_scope_first(api):
    refuse(api, "S005", "bad date", "forbidden", "P001", "parent")


def test_E49_failed_moves_preserve_last_success(api):
    changed = move(api, "S001", "2026-12-28T15:00")
    refuse(api, "S001", "2026-12-30T15:00", "invalid_request")
    refuse(api, "S001", "2026-12-28T15:00", "invalid_request")
    assert api.session("ST001", "S001") == changed
    assert len(api.events()) == 1


def test_E50_invalid_date_vs_incomplete_date(api):
    refuse(api, "S001", "2026-02-30", "invalid_request")
    refuse(api, "S001", "2026-12-28", "needs_clarification")


def test_E51_lexical_datetime_shape(api):
    for value in (
        "2026-12-28T15:00+05:60",
        "2026-12-28T24:00",
        "20261228T150000Z",
        "2026-W53-1T15:00Z",
        "2026-12-28T15:00:00.0000001+05:30",
        "2026-12-28X15:00",
        "2026-12-28T15:00:60Z",
    ):
        refuse(api, "S001", value, "invalid_request")


def test_E52_fractional_notice_boundary(api):
    refuse(api, "S001", "2026-12-21T21:59:59.999999", "invalid_request")
    assert (
        move(api, "S001", "2026-12-21T22:00:00.000001")["start"]
        == "2026-12-21T22:00:00.000001+05:30"
    )


def test_E53_datetime_overflow(api):
    for value in ("9999-12-31T23:59:59+05:30", "0001-01-01T00:00:00+05:30"):
        refuse(api, "S001", value, "invalid_request")


def test_E54_recurring_break(api):
    for value in ("2027-12-30T12:00", "2028-01-02T12:00"):
        refuse(api, "S001", value, "invalid_request")
    move(api, "S001", "2028-01-04T00:00")


def test_E55_month_key_uses_ist(tmp_path):
    path = tmp_path / "actions_log.jsonl"
    base = {
        "tool": "reschedule_session",
        "caller_id": "ST001",
        "role": "teen",
        "student_id": "ST001",
        "session_id": "S001",
    }
    records = [
        {
            **base,
            "timestamp": "2026-11-30T18:29:59Z",
            "old_datetime": "2026-12-22T18:00:00+05:30",
            "new_datetime": "2026-12-22T15:00:00+05:30",
        },
        {
            **base,
            "timestamp": "2026-11-30T18:30:00Z",
            "old_datetime": "2026-12-22T15:00:00+05:30",
            "new_datetime": "2026-12-24T15:00:00+05:30",
        },
    ]
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in records), encoding="utf-8"
    )
    api = API(tmp_path, journal_path=path)
    move(api, "S001", "2026-12-26T15:00")
    move(api, "S001", "2026-12-28T15:00")
    refuse(api, "S001", "2027-01-04T15:00", "forbidden")
    assert len(api.events()) == 4


def test_E56_time_representation_consistency(api):
    for value, expected in [
        ("2026-12-28 15:00", "2026-12-28T15:00:00+05:30"),
        ("2026-12-28T15:00Z", "2026-12-28T15:00:00Z"),
        ("2026-12-28T15:00+00:00", "2026-12-28T15:00:00+00:00"),
        ("2026-12-28T15:00:00.25+05:30", "2026-12-28T15:00:00.250000+05:30"),
    ]:
        api.reset()
        assert move(api, "S001", value)["start"] == expected
        assert api.events()[-1]["new_datetime"] == expected
