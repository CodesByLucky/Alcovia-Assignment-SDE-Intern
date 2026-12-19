# Alcovia Assignment SDE Intern

Eight HTTP tools for teens, parents and coaches, using the supplied synthetic data and the clock in `data/meta.json`.

Live API · [alcovia-api-production.up.railway.app](https://alcovia-api-production.up.railway.app/) · [Tool definitions](https://alcovia-api-production.up.railway.app/tools)

## Run and test

Python 3.11+. From the repository root, install dependencies once and start the service:

```sh
python -m pip install -r requirements.txt
python -m flask --app app run --host 127.0.0.1 --port 8000
```

`GET /tools` describes all eight tools; `POST /tools/<name>` accepts `{"caller_id":"P001","role":"parent","args":{}}` for a tool such as `list_students`. `POST /reset` restores the seed and clears the action log.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The 373-test suite covers the eight samples, 197 planned cases, exhaustive checks of 2,245 unauthorized student-tool calls and all 2,244 session/actor pairs, and 173 additional audit cases.

## Design and decisions

- **Privacy.** Authenticated caller identity comes from the app. The service verifies roles and reciprocal student relationships and projects only sample fields. Contacts and private notes are omitted for all roles; internal FAQs are coach-only. Reset is a local evaluation control.
- **Data.** Deduplicate S057, correct S006 from attendance evidence, compare UTC instants, normalize IDs/names and parse slash dates day-first. Upcoming excludes S009; unfiltered includes cancellations. Past means start at or before now. ST002 and S068 have conditional `data.warnings` for contradictory records. Missing roadmaps return `not_found`; absent progress is an empty list.
- **Policies.** The newest FAQ version wins, so F017/F018 supersede older rules. Retrieval ranks supported question topics within the caller's visible corpus. Moves require 12 hours' notice for both starts and allow three successful events per student per action calendar month (IST). Reject intervals during 30 December–3 January or overlapping student/known mentor bookings; permit adjacency. Authorized roles can move eligible active-student sessions, including moving S068 out of the break. Paused students retain read/support access.
- **Contract.** Handled outcomes use HTTP 200. Unknown targets yield `not_found`, inaccessible targets `forbidden`. Missing student ID for multiple students requires clarification; optional nulls are invalid and extra args ignored. Offset-less datetimes use IST; date-only needs clarification. Preserve seed time strings and serialize moved times as ISO with Z/offset. Discovery uses `{name,description,input_schema}`. Body limit is 1 MiB, nesting 64 levels, FAQ query 4,096 characters.
- **State.** Each success appends one JSONL event; support records are local. Thread and OS-backed locks serialize journal writes/reset. Replay validates recorded transitions at their event times. Stale owners, corrupt history and aliased files fail closed. Reset clears the journal and counters. Failed business actions leave state unchanged; storage errors return HTTP 500.

## Use the deployed API

Open the live link to see the service information, or `/tools` to see all eight tool definitions. Requests and responses use JSON. In PowerShell, paste this example to list the children linked to parent P001:

```powershell
Invoke-RestMethod -Method Post `
  -Uri "https://alcovia-api-production.up.railway.app/tools/list_students" `
  -ContentType "application/json" `
  -Body '{"caller_id":"P001","role":"parent","args":{}}' |
  ConvertTo-Json -Depth 10
```

Expect `ok: true` with student `ST001` (Ishaan Verma). In Postman, choose POST, use the same URL, and paste the body as raw JSON. For another tool, change the URL suffix and body using the examples in `data/sample_calls.json`. A `forbidden` result means the caller cannot access the requested student or perform the action. Successful moves are visible in later `list_sessions` calls. POST `/reset` with no body restores the shared synthetic demo data and clears its action history.

## Hosting

Railway runs `python serve.py` through the Dockerfile with one replica and a persistent volume at `/data`. `RAILWAY_VOLUME_MOUNT_PATH` selects the journal directory and `PORT` selects the port. Waitress serves the API. The live demo runs on Railway trial credits.
