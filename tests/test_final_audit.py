import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, BrokenBarrierError

import pytest
from conftest import API, assert_error

import store
from errors import JournalError


def test_two_instances_cannot_overwrite_acknowledged_records(
    api, tmp_path, monkeypatch
):
    second = API(tmp_path, journal_path=api.path)
    real_open = Path.open
    at_end = Barrier(2)

    class SynchronizedHandle:
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            self.file.__enter__()
            return self

        def __exit__(self, *args):
            return self.file.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.file, name)

        def tell(self):
            position = self.file.tell()
            try:
                at_end.wait(timeout=0.5)
            except BrokenBarrierError:
                pass
            return position

    def open_file(path, *args, **kwargs):
        file = real_open(path, *args, **kwargs)
        mode = args[0] if args else kwargs.get("mode", "r")
        return SynchronizedHandle(file) if path == api.path and mode == "r+b" else file

    start = Barrier(2)

    def call(pair):
        instance, text = pair
        start.wait(timeout=5)
        return instance.request("log_feedback", {"student_id": "ST001", "text": text})

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", open_file)
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(
                executor.map(call, ((api, "writer A"), (second, "writer B")))
            )
    records = api.events()
    successes = [
        response
        for response in responses
        if response.status_code == 200 and response.get_json()["ok"]
    ]
    assert len(successes) == len(records) == 1
    assert {response.status_code for response in responses} == {200, 500}
    assert records[0]["text"] in {"writer A", "writer B"}
    replayed = API(tmp_path, journal_path=api.path)
    assert (
        replayed.ok("log_feedback", {"student_id": "ST001", "text": "next"})[
            "feedback"
        ]["feedback_id"]
        == "FB-0002"
    )


def test_two_instances_reset_and_append_are_serialized(api, tmp_path):
    second = API(tmp_path, journal_path=api.path)
    barrier = Barrier(2)

    def invoke(operation):
        barrier.wait(timeout=5)
        if operation == "reset":
            return second.client.post("/reset")
        return api.request(
            "log_feedback", {"student_id": "ST001", "text": "before or after reset"}
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        reset, action = list(executor.map(invoke, ("reset", "append")))
    assert reset.status_code == 200 and reset.get_json()["ok"]
    assert action.status_code in {200, 500}
    if action.status_code == 500:
        assert_error(action, "invalid_request", 500)
    restored = API(tmp_path, journal_path=api.path)
    assert restored.store.state.feedback_count == len(restored.events()) == 0


def test_journal_rejects_hard_link_to_unrelated_file(tmp_path):
    other = tmp_path / "unrelated.txt"
    other.write_bytes(b"")
    journal = tmp_path / "actions_log.jsonl"
    os.link(other, journal)
    assert other.stat().st_nlink == 2
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)
    assert other.read_bytes() == b""


def test_journal_rejects_directory(tmp_path):
    journal = tmp_path / "actions_log.jsonl"
    journal.mkdir()
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)


def test_journal_busy_lock_is_a_bounded_refusal(api, monkeypatch):
    monkeypatch.setattr(store, "LOCK_WAIT_SECONDS", 0.05)
    with store.journal_mutex(api.store.mutex_path):
        assert_error(
            api.request("log_feedback", {"student_id": "ST001", "text": "busy"}),
            "invalid_request",
            500,
        )
    assert api.events() == []
    assert (
        api.ok("log_feedback", {"student_id": "ST001", "text": "available"})[
            "feedback"
        ]["feedback_id"]
        == "FB-0001"
    )


def test_lock_file_rejects_alias_and_private_modes(tmp_path):
    other = tmp_path / "unrelated.txt"
    other.write_bytes(b"unchanged")
    journal = tmp_path / "actions_log.jsonl"
    lock = journal.with_name(journal.name + ".lock")
    os.link(other, lock)
    with pytest.raises(JournalError):
        API(tmp_path, journal_path=journal)
    assert other.read_bytes() == b"unchanged"
    lock.unlink()
    api = API(tmp_path, journal_path=journal)
    for path in (api.path, api.store.mutex_path):
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        if os.name != "nt":
            assert stat.S_IMODE(info.st_mode) & 0o077 == 0


def faq(api, query, role="teen"):
    caller = "C01" if role == "coach" else "ST001"
    return [
        row["faq_id"]
        for row in api.ok("search_faqs", {"query": query}, caller, role)["results"]
    ]


@pytest.mark.parametrize(
    "query",
    [
        "What is Alcovia's renewal discount policy?",
        "What is the Alcovia retention discount?",
        "What is the Alcovia escalation SLA?",
        "What is Alcovia's private staff discount?",
        "When is my personal programme fee instalment due?",
        "What date is my next payment due?",
        "When is my quarterly instalment due?",
        "Can I see the names and private notes for every student?",
        "Are mentor sessions available on 25/12/2026?",
    ],
    ids=[f"unanswered-{i:02d}" for i in range(1, 10)],
)
def test_faq_unsupported_intents_do_not_fall_back_to_overview(api, query):
    assert faq(api, query) == []


@pytest.mark.parametrize(
    "query,expected",
    [
        ("What is Alcovia and what is the refund policy?", {"F001", "F018"}),
        ("Alcovia programme overview and sibling discount", {"F001", "F015"}),
        (
            "Can I reschedule a session? What is the length of a mentor session?",
            {"F017", "F004"},
        ),
        ("I want to reschedule. How long is a mentor session?", {"F017", "F004"}),
        ("What is the refund policy, how do I contact my coach?", {"F018", "F006"}),
    ],
    ids=[f"independent-intents-{i:02d}" for i in range(1, 6)],
)
def test_faq_compound_questions_keep_each_supported_intent(api, query, expected):
    assert set(faq(api, query)) == expected


@pytest.mark.parametrize(
    "query,expected",
    [
        ("How many times can I move my slot?", "F017"),
        ("What happens if a student doesn't attend the session?", "F005"),
        ("Is there a fee discount for my twins?", "F015"),
        ("Who is allowed to access my personal details?", "F019"),
        ("When is escalation response due?", "F021"),
        ("Are mentor sessions held on 30/12/2026?", "F016"),
        ("Are mentor sessions held on 03/01/2027?", "F016"),
        ("Is Alcovia suitable for a 12 year old?", "F001"),
        ("Explain the Alcovia program", "F001"),
        ("Does Alcovia provide help with university applications?", "F024"),
    ],
    ids=[f"additional-paraphrase-{i:02d}" for i in range(1, 11)],
)
def test_faq_additional_natural_paraphrases(api, query, expected):
    results = faq(api, query, "coach" if expected == "F021" else "teen")
    assert results and results[0] == expected


def test_internal_qualifier_with_public_overview(api):
    assert set(
        faq(api, "Alcovia programme overview and retention discount", "coach")
    ) == {"F001", "F020"}
    assert faq(api, "Alcovia programme overview and retention discount", "teen") == [
        "F001"
    ]


def test_action_journal_records_remain_independent_of_http_encoding(api, tmp_path):
    text = 'before\x00\n\u202eafter\u2028{"tool":"reschedule_session"}'
    body = json.dumps(
        {
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "text": text},
        }
    )
    response = api.client.post("/tools/log_feedback", data=body.encode("utf-8"))
    assert response.status_code == 200 and response.get_json()["ok"]
    assert len(api.path.read_text(encoding="utf-8").splitlines()) == 1
    replayed = API(tmp_path, journal_path=api.path)
    assert replayed.events()[0]["text"] == text
