from datetime import datetime, timedelta, timezone

import pytest
from conftest import API, assert_error, change_seed, source

from policy import MONTHLY_LIMIT, NOTICE_HOURS, WINTER_BREAK_DAYS, overlaps


def faq_ids(api, query, caller="ST001", role="teen"):
    return [
        row["faq_id"]
        for row in api.ok("search_faqs", {"query": query}, caller, role)["results"]
    ]


def test_new_faq_version_is_searchable_by_topic(tmp_path, seed):
    def update(rows):
        for original_id, new_id in (("F017", "F031"), ("F018", "F032")):
            original = next(row for row in rows if row["faq_id"] == original_id)
            rows.append({**original, "faq_id": new_id, "updated_at": "2026-12-18"})

    change_seed(seed, "faqs", update)
    api = API(tmp_path, seed)
    assert faq_ids(api, "Can I postpone a mentor session?") == ["F031"]
    assert faq_ids(api, "Can I get my money back?") == ["F032"]
    assert faq_ids(api, "How do I reschedule a session?") == ["F031"]


def test_old_tied_faq_versions_do_not_obscure_current_policy(tmp_path, seed):
    def update(rows):
        old = next(row for row in rows if row["faq_id"] == "F002")
        rows.insert(0, {**old, "faq_id": "F090", "answer": "An outdated rule."})

    change_seed(seed, "faqs", update)
    api = API(tmp_path, seed)
    assert faq_ids(api, "How do I reschedule a session?") == ["F017"]


def test_conflicting_latest_faq_versions_fail_load(tmp_path, seed):
    def update(rows):
        current = next(row for row in rows if row["faq_id"] == "F017")
        rows.append({**current, "faq_id": "F090", "answer": "A conflicting rule."})

    change_seed(seed, "faqs", update)
    with pytest.raises(ValueError, match="Ambiguous FAQ"):
        API(tmp_path, seed)


def test_new_faq_audience_is_applied_before_matching(tmp_path, seed):
    def update(rows):
        current = next(row for row in rows if row["faq_id"] == "F018")
        rows.append(
            {
                **current,
                "faq_id": "F090",
                "updated_at": "2026-12-18",
                "audience": "internal",
            }
        )

    change_seed(seed, "faqs", update)
    api = API(tmp_path, seed)
    assert faq_ids(api, "What is Alcovia's refund policy?") == []
    assert faq_ids(api, "Can I get my money back?", "C01", "coach") == ["F090"]


@pytest.mark.parametrize(
    "name",
    ["students", "parents", "coaches", "roadmaps", "sessions", "progress_logs", "faqs"],
)
def test_seed_collections_are_arrays(tmp_path, seed, name):
    (seed / f"{name}.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="collection"):
        API(tmp_path, seed)


@pytest.mark.parametrize(
    "name,field",
    [
        ("students", "parent_ids"),
        ("parents", "student_ids"),
        ("coaches", "student_ids"),
    ],
)
def test_source_relationships_reject_malformed_identifiers(tmp_path, seed, name, field):
    change_seed(seed, name, lambda rows: rows[0].update({field: [123]}))
    with pytest.raises(ValueError, match="relationship"):
        API(tmp_path, seed)


def test_compact_roadmap_and_faq_dates_normalize(tmp_path, seed):
    def roadmaps(rows):
        roadmap = next(row for row in rows if row["student_id"] == "ST002")
        roadmap["updated_at"] = roadmap["updated_at"].replace("-", "")
        for goal in roadmap["goals"]:
            for milestone in goal["milestones"]:
                milestone["due_date"] = milestone["due_date"].replace("-", "")

    change_seed(seed, "roadmaps", roadmaps)
    change_seed(
        seed,
        "faqs",
        lambda rows: next(row for row in rows if row["faq_id"] == "F017").update(
            updated_at="20260901"
        ),
    )
    api = API(tmp_path, seed)
    roadmap = api.ok("get_roadmap", {"student_id": "ST002"}, "ST002")
    assert (
        roadmap["updated_at"] == "2026-12-01"
        and roadmap["warnings"][0]["code"] == "conflicting_progress"
    )
    assert all(
        len(milestone["due_date"]) == 10
        for goal in roadmap["goals"]
        for milestone in goal["milestones"]
    )
    result = api.ok("search_faqs", {"query": "reschedule"})["results"][0]
    assert result["updated_at"] == "2026-09-01"


def test_reschedule_constants_agree_with_current_policy():
    faqs = {row["faq_id"]: row for row in source("faqs")}
    assert f"at least {NOTICE_HOURS} hours" in faqs["F017"]["answer"]
    assert f"up to {MONTHLY_LIMIT} sessions a month" in faqs["F017"]["answer"]
    assert "30 December to 3 January" in faqs["F016"]["answer"]
    assert WINTER_BREAK_DAYS == {(12, 30), (12, 31), (1, 1), (1, 2), (1, 3)}


def test_method_not_allowed_retains_allow_header(api):
    response = api.client.get("/tools/list_students")
    assert_error(response, "invalid_request", 405)
    assert "POST" in response.headers.get("Allow", "")


def test_reset_oversized_body_does_not_clear_committed_actions(api):
    api.ok("log_feedback", {"student_id": "ST001", "text": "committed"})
    original = api.path.read_bytes()
    response = api.client.post("/reset", data=b"x" * (1024 * 1024 + 1))
    assert_error(response, "invalid_request", 413)
    assert api.path.read_bytes() == original and api.store.state.feedback_count == 1


def test_overlap_symmetry_and_boundary_combinations():
    base = datetime(2026, 12, 28, 10, tzinfo=timezone.utc)
    count = 0
    for first_duration in (1, 30, 45, 60, 120):
        for second_duration in (1, 30, 45, 60, 120):
            for offset in (-121, -60, -45, -1, 0, 1, 30, 45, 60, 121):
                first_end = first_duration
                second_end = offset + second_duration
                expected = max(0, offset) < min(first_end, second_end)
                second = base + timedelta(minutes=offset)
                first_length = timedelta(minutes=first_duration)
                second_length = timedelta(minutes=second_duration)
                assert overlaps(base, first_length, second, second_length) == expected
                assert overlaps(second, second_length, base, first_length) == expected
                count += 1
    assert count == 250


def test_reset_ignores_small_non_json_body(api):
    api.ok("log_feedback", {"student_id": "ST001", "text": "before reset"})
    response = api.client.post("/reset", data=b"ignored")
    assert response.status_code == 200 and response.get_json() == {
        "ok": True,
        "data": {},
    }
    assert api.events() == []
