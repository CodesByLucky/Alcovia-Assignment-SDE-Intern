from datetime import datetime

import pytest
from conftest import API, change_seed, source

PAST = {
    "ST001": "S015 S014 S013",
    "ST002": "S019 S006 S017 S018",
    "ST003": "S022 S021 S010 S023",
    "ST004": "S025 S026 S027",
    "ST005": "S030 S029 S031",
    "ST006": "S035 S034 S033",
    "ST007": "S037 S038 S039",
    "ST008": "S041 S042 S043 S012",
    "ST009": "S045 S046 S011 S047",
    "ST010": "S049 S050 S051 S008",
    "ST011": "S054 S055 S053",
    "ST012": "S058 S059 S057",
    "ST013": "S062 S061 S063",
    "ST014": "S064 S066 S065",
    "ST015": "",
}
UPCOMING = {
    "ST001": "S001 S016",
    "ST002": "S020",
    "ST003": "S024",
    "ST004": "S028",
    "ST005": "S032 S002",
    "ST006": "S003 S004 S036",
    "ST007": "S007 S040",
    "ST008": "S044",
    "ST009": "S048",
    "ST010": "S052",
    "ST011": "S056",
    "ST012": "S060",
    "ST013": "",
    "ST014": "S067 S005",
    "ST015": "S068",
}
PROGRESS = {
    "ST001": "L001 L003 L002 L004",
    "ST002": "L008 L007 L005 L006 L057",
    "ST003": "L010 L009 L011 L012",
    "ST004": "L014 L016 L015 L013",
    "ST005": "L017 L019 L018 L020",
    "ST006": "L021 L024 L022 L023",
    "ST007": "L026 L025 L027 L028",
    "ST008": "L032 L029 L030 L031",
    "ST009": "L036 L033 L035 L034",
    "ST010": "L038 L037 L039 L040",
    "ST011": "L044 L042 L041 L043",
    "ST012": "L045 L046 L047 L048",
    "ST013": "L052 L050 L049 L051",
    "ST014": "L054 L053 L056 L055",
    "ST015": "",
}


def sessions(api, student_id, status=None):
    args = {"student_id": student_id}
    if status is not None:
        args["status"] = status
    return api.ok("list_sessions", args, student_id)["sessions"]


def session_ids(api, student_id, status=None):
    return [row["session_id"] for row in sessions(api, student_id, status)]


def progress(api, student_id, **args):
    return api.ok("get_progress", {"student_id": student_id, **args}, student_id)[
        "entries"
    ]


def log_ids(api, student_id, **args):
    return [row["log_id"] for row in progress(api, student_id, **args)]


def test_C01_duplicate_session(api):
    assert session_ids(api, "ST012", "past") == ["S058", "S059", "S057"]


def test_C02_stale_scheduled_past_excluded(api):
    assert session_ids(api, "ST002", "upcoming") == ["S020"]


def test_C03_confirmed_completed(api):
    assert session_ids(api, "ST002", "past") == PAST["ST002"].split()
    row = api.session("ST002", "S006")
    assert (
        row["status"] == "completed" and row["summary"] == "Worked on talk structure."
    )


def test_C04_utc_upcoming(api):
    result = sessions(api, "ST007", "upcoming")
    assert [row["session_id"] for row in result] == ["S007", "S040"]
    assert result[0]["start"] == "2026-12-21T06:00:00Z"


def test_C05_utc_past(api):
    assert session_ids(api, "ST010", "past") == PAST["ST010"].split()
    assert api.session("ST010", "S008")["start"] == "2026-12-20T12:30:00Z"


def test_C06_future_cancelled(api):
    assert session_ids(api, "ST004", "past") == PAST["ST004"].split()
    assert session_ids(api, "ST004", "upcoming") == ["S028"]
    assert session_ids(api, "ST004") == ["S025", "S026", "S027", "S009", "S028"]
    assert api.session("ST004", "S009")["status"] == "cancelled"


def test_C07_summary_null(api):
    assert api.session("ST009", "S011")["summary"] is None


def test_C08_paused_history(api):
    assert api.ok("list_students", {}, "ST013")["students"][0]["status"] == "paused"
    assert session_ids(api, "ST013", "past") == PAST["ST013"].split()
    assert session_ids(api, "ST013", "upcoming") == []


def test_C09_missing_roadmap(api):
    api.error("not_found", "get_roadmap", {"student_id": "ST015"}, "ST015")


def test_C10_missing_progress_and_break_warning(api):
    assert progress(api, "ST015") == []
    result = api.ok(
        "list_sessions", {"student_id": "ST015", "status": "upcoming"}, "P015", "parent"
    )
    assert [s["session_id"] for s in result["sessions"]] == ["S068"]
    assert (
        result["warnings"][0]["session_id"] == "S068"
        and result["warnings"][0]["code"] == "winter_break_conflict"
    )
    assert session_ids(api, "ST015", "past") == []


def test_C11_roadmap_conflicting_evidence(api):
    data = api.ok("get_roadmap", {"student_id": "ST002"}, "ST002")
    milestone = next(
        m
        for g in data["goals"]
        for m in g["milestones"]
        if m["milestone_id"] == "ST002-G1-M2"
    )
    assert milestone["status"] == "done"
    assert data["warnings"][0]["milestone_id"] == milestone["milestone_id"]
    assert (
        "pending" in data["warnings"][0]["message"]
        and "2026-12-18" in data["warnings"][0]["message"]
    )


def test_C12_overdue_statuses_preserved(api):
    for student_id, milestone_id in [
        ("ST004", "ST004-G1-M2"),
        ("ST005", "ST005-G2-M2"),
        ("ST009", "ST009-G2-M2"),
        ("ST010", "ST010-G2-M2"),
        ("ST012", "ST012-G2-M2"),
    ]:
        road = api.ok("get_roadmap", {"student_id": student_id}, student_id)
        milestone = next(
            m
            for g in road["goals"]
            for m in g["milestones"]
            if m["milestone_id"] == milestone_id
        )
        assert (
            milestone["status"] == "in_progress"
            and milestone["due_date"] < "2026-12-21"
        )


def test_C13_normalized_progress_id(api):
    result = progress(api, "ST003")
    assert [row["log_id"] for row in result] == PROGRESS["ST003"].split()
    assert result[0]["student_id"] == "ST003"


@pytest.mark.parametrize(
    "student_id,day,log_id",
    [
        ("ST002", "2026-12-17", "L006"),
        ("ST006", "2026-12-07", "L023"),
        ("ST011", "2026-11-09", "L042"),
    ],
    ids=["C14", "C15", "C16"],
)
def test_C14_to_C16_slash_dates(api, student_id, day, log_id):
    entries = progress(api, student_id, **{"from": day, "to": day})
    assert [(row["log_id"], row["date"]) for row in entries] == [(log_id, day)]


def test_C17_lower_bound_only(api):
    assert log_ids(api, "ST002", **{"from": "2026-12-17"}) == ["L006", "L057"]


def test_C18_upper_bound_only(api):
    assert log_ids(api, "ST002", to="2026-11-22") == ["L008", "L007"]


def test_C19_no_logs_in_range(api):
    assert progress(api, "ST002", **{"from": "2027-01-01", "to": "2027-02-01"}) == []


def test_C20_reversed_range(api):
    api.error(
        "invalid_request",
        "get_progress",
        {"student_id": "ST001", "from": "2026-12-21", "to": "2026-12-20"},
    )


def test_C21_invalid_dates(api):
    for value in ("2026-02-30", "2026-12-17T00:00:00Z", "17/12/2026", "", None, 42):
        api.error(
            "invalid_request", "get_progress", {"student_id": "ST001", "from": value}
        )


def test_C22_invalid_session_status(api):
    for value in ("scheduled", "future", {}, [], None, "", 1):
        api.error(
            "invalid_request", "list_sessions", {"student_id": "ST001", "status": value}
        )


def test_C23_complete_session_oracle(api):
    raw = {s["session_id"]: s for s in source("sessions")}
    for student_id, past_ids in PAST.items():
        assert session_ids(api, student_id, "past") == past_ids.split()
        assert session_ids(api, student_id, "upcoming") == UPCOMING[student_id].split()
        expected = sorted(
            (row for row in raw.values() if row["student_id"] == student_id),
            key=lambda row: (datetime.fromisoformat(row["start"]), row["session_id"]),
        )
        assert session_ids(api, student_id) == [row["session_id"] for row in expected]
    assert sum(len(session_ids(api, student_id)) for student_id in PAST) == 68


def test_C24_complete_progress_oracle(api):
    for student_id, log_list in PROGRESS.items():
        assert log_ids(api, student_id) == log_list.split()
    assert sum(len(progress(api, student_id)) for student_id in PROGRESS) == 57


def test_C25_cancelled_and_now_boundaries(tmp_path, seed):
    def edit(rows):
        example = next(r for r in rows if r["session_id"] == "S001")
        rows.append(
            {
                **example,
                "session_id": "S901",
                "start": "2026-12-20T10:00:00+05:30",
                "status": "cancelled",
            }
        )
        rows.append(
            {**example, "session_id": "S902", "start": "2026-12-21T10:00:00+05:30"}
        )

    change_seed(seed, "sessions", edit)
    api = API(tmp_path, seed)
    assert {"S901", "S902"} <= set(session_ids(api, "ST001", "past"))
    assert {"S901", "S902"}.isdisjoint(session_ids(api, "ST001", "upcoming"))


def test_C26_stable_ties(tmp_path, seed):
    def sessions_edit(rows):
        example = next(r for r in rows if r["session_id"] == "S001")
        rows.append({**example, "session_id": "S900"})

    def progress_edit(rows):
        example = next(r for r in rows if r["log_id"] == "L001")
        rows.append({**example, "log_id": "L900"})

    change_seed(seed, "sessions", sessions_edit)
    change_seed(seed, "progress_logs", progress_edit)
    api = API(tmp_path, seed)
    assert session_ids(api, "ST001", "upcoming")[:2] == ["S001", "S900"]
    assert log_ids(api, "ST001")[:2] == ["L001", "L900"]


def test_C27_conflicting_seed_data(tmp_path, seed):
    change_seed(
        seed,
        "sessions",
        lambda rows: rows.append({**rows[0], "start": "2026-12-28T17:30:00+05:30"}),
    )
    with pytest.raises(ValueError, match="Duplicate"):
        API(tmp_path, seed)
    change_seed(seed, "sessions", lambda rows: rows.pop())
    change_seed(seed, "parents", lambda rows: rows[0]["student_ids"].append("ST015"))
    with pytest.raises(ValueError, match="relationship"):
        API(tmp_path, seed)


def test_C28_compact_or_week_dates_refused(api):
    for value in ("20261217", "2026-W51-4", "2026-12-17T00:00"):
        api.error(
            "invalid_request", "get_progress", {"student_id": "ST001", "from": value}
        )


def test_C29_unconfirmed_past_status(tmp_path, seed):
    def edit(rows):
        example = next(r for r in rows if r["session_id"] == "S001")
        rows.append(
            {**example, "session_id": "S900", "start": "2026-12-20T10:00:00+05:30"}
        )

    change_seed(seed, "sessions", edit)
    api = API(tmp_path, seed)
    result = api.ok("list_sessions", {"student_id": "ST001", "status": "past"})
    assert result["sessions"][-1]["status"] == "scheduled"
    assert result["warnings"][0]["code"] == "unconfirmed_past_status"
    api.error(
        "forbidden",
        "reschedule_session",
        {"session_id": "S900", "new_datetime": "2026-12-28T15:00"},
    )


def test_C30_warning_scope(api):
    assert "warnings" not in api.ok(
        "list_sessions", {"student_id": "ST015", "status": "past"}, "ST015"
    )
    assert "warnings" not in api.ok("list_sessions", {"student_id": "ST001"})
    body = api.error("forbidden", "list_sessions", {"student_id": "ST015"})
    assert "S068" not in str(body)
