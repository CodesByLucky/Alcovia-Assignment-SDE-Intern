import json

MAX_DEPTH = 64


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON member")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("Non-JSON numeric constant")


def loads(raw):
    value = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_reject_constant
    )
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list)):
            if depth >= MAX_DEPTH:
                raise ValueError("JSON nesting limit exceeded")
            children = item.values() if isinstance(item, dict) else item
            pending.extend(
                (child, depth + 1)
                for child in children
                if isinstance(child, (dict, list))
            )
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return value


def line(value):
    return (
        json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")
