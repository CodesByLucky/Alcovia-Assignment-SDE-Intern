import re
from datetime import date, datetime, timedelta, timezone

from errors import ToolError, require_text

NOTICE_HOURS = 12
MONTHLY_LIMIT = 3
NOTICE = timedelta(hours=NOTICE_HOURS)
WINTER_BREAK_DAYS = {(12, 30), (12, 31), (1, 1), (1, 2), (1, 3)}
CALENDAR_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DATE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?"
)


def parse_date(value, field):
    value = require_text(value, field).strip()
    try:
        if not CALENDAR_DATE.fullmatch(value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError(
            "invalid_request", f"Use a valid YYYY-MM-DD date for {field}."
        ) from None


def utc_instant(value):
    if not isinstance(value, str) or not DATE_TIME.fullmatch(value):
        raise ValueError("Invalid timestamp syntax")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must have a timezone")
    return parsed.astimezone(timezone.utc)


def new_start(value, zone, duration):
    value = require_text(value, "new_datetime").strip()
    try:
        if CALENDAR_DATE.fullmatch(value):
            date.fromisoformat(value)
            raise ToolError(
                "needs_clarification", "Provide the desired time as well as the date."
            )
        if not DATE_TIME.fullmatch(value):
            raise ValueError
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone)
        instant = parsed.astimezone(timezone.utc)
        instant.astimezone(zone)
        (instant + duration).astimezone(zone)
        serialized = parsed.isoformat()
        if value.endswith("Z"):
            serialized = serialized.removesuffix("+00:00") + "Z"
        return instant, serialized
    except (ValueError, OverflowError):
        raise ToolError(
            "invalid_request",
            "Use a valid ISO date-time with a representable session end.",
        ) from None


def month_key(timestamp, zone):
    local = timestamp.astimezone(zone)
    return local.year, local.month


def intersects_break(start, duration, zone):
    first = start.astimezone(zone).date().toordinal()
    last_included = start + duration - timedelta(microseconds=1)
    last = last_included.astimezone(zone).date().toordinal()
    for ordinal in range(first, last + 1):
        day = date.fromordinal(ordinal)
        if (day.month, day.day) in WINTER_BREAK_DAYS:
            return True
    return False


def overlaps(start, duration, other_start, other_duration):
    return start < other_start + other_duration and other_start < start + duration


def validate_reschedule(state, student, session, value, now, zone):
    old_start = utc_instant(session["start"])
    if (
        student["status"] != "active"
        or session["status"] != "scheduled"
        or old_start <= now
    ):
        raise ToolError(
            "forbidden",
            "Only future scheduled sessions for active students can be moved.",
        )

    duration = timedelta(minutes=session["duration_min"])
    target, serialized = new_start(value, zone, duration)
    if old_start - now < NOTICE:
        raise ToolError(
            "forbidden",
            f"At least {NOTICE_HOURS} hours' notice is required for this session.",
        )
    if target - now < NOTICE:
        raise ToolError(
            "invalid_request",
            f"Choose a new time at least {NOTICE_HOURS} hours from now.",
        )
    if target == old_start:
        raise ToolError(
            "invalid_request", "Choose a time different from the current session start."
        )

    key = (student["student_id"], month_key(now, zone))
    if state.reschedule_counts.get(key, 0) >= MONTHLY_LIMIT:
        raise ToolError(
            "forbidden",
            f"The student has used all {MONTHLY_LIMIT} reschedules this calendar month.",
        )
    if intersects_break(target, duration, zone):
        raise ToolError(
            "invalid_request",
            "Choose a time outside the 30 December–3 January winter break.",
        )

    for other in state.sessions.values():
        if (
            other["session_id"] == session["session_id"]
            or other["status"] != "scheduled"
        ):
            continue
        if (
            other["student_id"] != student["student_id"]
            and other["mentor_id"] != session["mentor_id"]
        ):
            continue
        if overlaps(
            target,
            duration,
            utc_instant(other["start"]),
            timedelta(minutes=other["duration_min"]),
        ):
            raise ToolError(
                "invalid_request",
                "The requested time is unavailable. Choose another time.",
            )
    return serialized
