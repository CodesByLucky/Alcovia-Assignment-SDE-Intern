import json
import shutil
from pathlib import Path

import pytest

from app import create_app

DATA = Path(__file__).resolve().parents[1] / "data"


def source(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def identity_scopes():
    scopes = {(s["student_id"], "teen"): {s["student_id"]} for s in source("students")}
    scopes.update(
        {(p["parent_id"], "parent"): set(p["student_ids"]) for p in source("parents")}
    )
    scopes.update(
        {(c["coach_id"], "coach"): set(c["student_ids"]) for c in source("coaches")}
    )
    return scopes


class API:
    def __init__(self, tmp_path, data_dir=DATA, journal_path=None):
        self.path = journal_path or tmp_path / "actions_log.jsonl"
        self.data_dir = data_dir
        self.app = create_app(data_dir=data_dir, journal_path=self.path)
        self.client = self.app.test_client()
        self.store = self.app.extensions["alcovia_store"]

    def request(self, tool, args, caller="ST001", role="teen"):
        return self.client.post(
            f"/tools/{tool}", json={"caller_id": caller, "role": role, "args": args}
        )

    def ok(self, tool, args, caller="ST001", role="teen"):
        response = self.request(tool, args, caller, role)
        body = response.get_json()
        assert response.status_code == 200, body
        assert set(body) == {"ok", "data"} and body["ok"] is True, body
        assert isinstance(body["data"], dict)
        return body["data"]

    def error(self, code, tool, args, caller="ST001", role="teen", status=200):
        before, state = self.path.read_bytes(), self.store.state
        response = self.request(tool, args, caller, role)
        body = assert_error(response, code, status)
        assert self.path.read_bytes() == before
        assert self.store.state == state
        return body

    def reset(self):
        response = self.client.post("/reset")
        assert response.status_code == 200 and response.get_json() == {
            "ok": True,
            "data": {},
        }
        assert self.path.read_bytes() == b""

    def events(self):
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
        ]

    def session(self, student_id, session_id, caller=None, role="teen"):
        return next(
            s
            for s in self.ok(
                "list_sessions", {"student_id": student_id}, caller or student_id, role
            )["sessions"]
            if s["session_id"] == session_id
        )


def assert_error(response, code, status=200):
    body = response.get_json()
    assert response.status_code == status, body
    assert set(body) == {"ok", "error"} and body["ok"] is False, body
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code, body
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    return body


@pytest.fixture
def api(tmp_path):
    return API(tmp_path)


@pytest.fixture
def seed(tmp_path):
    directory = tmp_path / "data"
    shutil.copytree(DATA, directory)
    return directory


def change_seed(directory, name, edit):
    path = directory / f"{name}.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    edit(value)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
