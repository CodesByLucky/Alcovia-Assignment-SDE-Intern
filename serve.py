import os
from pathlib import Path

from flask import jsonify
from waitress import serve

from app import create_app

volume = Path(os.environ["RAILWAY_VOLUME_MOUNT_PATH"])
app = create_app(journal_path=volume / "actions_log.jsonl")


@app.get("/")
def home():
    return jsonify(service="Alcovia assistant tools", dataset="Synthetic evaluation data", tools="/tools", action_endpoint="POST /tools/<name>", reset="POST /reset")


if __name__ == "__main__":
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), threads=4, max_request_body_size=2 * 1024 * 1024)
