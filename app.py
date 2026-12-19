from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from auth import resolve_principal
from errors import JournalError, ToolError
from json_codec import loads
from store import Store
from tools import REGISTRY, SCHEMAS

ROOT = Path(__file__).resolve().parent


def failure(code, message, status=200):
    return jsonify(ok=False, error={"code": code, "message": message}), status


def read_envelope():
    try:
        envelope = loads(request.get_data())
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        raise ToolError(
            "invalid_request", "Provide a valid JSON request object."
        ) from None
    if not isinstance(envelope, dict) or not isinstance(envelope.get("args"), dict):
        raise ToolError(
            "invalid_request", "Provide caller_id, role and an args object."
        )
    if not isinstance(envelope.get("caller_id"), str) or not isinstance(
        envelope.get("role"), str
    ):
        raise ToolError("invalid_request", "Provide caller_id and role as strings.")
    return envelope


def create_app(data_dir=None, journal_path=None):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    store = Store(data_dir or ROOT / "data", journal_path or ROOT / "actions_log.jsonl")
    app.extensions["alcovia_store"] = store

    @app.get("/tools")
    def discovery():
        return jsonify(SCHEMAS)

    @app.post("/tools/<tool_name>")
    def call_tool(tool_name):
        envelope = read_envelope()
        with store.lock:
            store.ensure_available()
            principal = resolve_principal(
                store, envelope["caller_id"], envelope["role"]
            )
            handler = REGISTRY.get(tool_name)
            if handler is None:
                raise ToolError("not_found", "The requested tool does not exist.")
            data = handler(store, principal, envelope["args"])
            return jsonify(ok=True, data=data)

    @app.post("/reset")
    def reset():
        request.get_data()
        store.reset()
        return jsonify(ok=True, data={})

    @app.errorhandler(ToolError)
    def handled_error(error):
        return failure(error.code, error.message)

    @app.errorhandler(JournalError)
    def storage_error(error):
        app.logger.error("Action journal operation failed")
        return failure(
            "invalid_request",
            "The service could not complete this operation. Please try again later.",
            500,
        )

    @app.errorhandler(HTTPException)
    def transport_error(error):
        if error.code == 413:
            return failure(
                "invalid_request", "The request exceeds the 1 MiB body limit.", 413
            )
        code = "not_found" if error.code == 404 else "invalid_request"
        response, status = failure(
            code, "The requested HTTP operation is unavailable.", error.code
        )
        if error.code == 405:
            allowed = error.get_response().headers.get("Allow")
            if allowed:
                response.headers["Allow"] = allowed
        return response, status

    @app.errorhandler(Exception)
    def unexpected_error(error):
        app.logger.error(
            "Unexpected tool processing failure (%s)", type(error).__name__
        )
        return failure(
            "invalid_request",
            "The service could not complete this operation. Please try again later.",
            500,
        )

    return app
