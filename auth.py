from dataclasses import dataclass

from errors import ToolError, require_text

ROLES = ("teen", "parent", "coach")


def canonical_id(value):
    value = value.strip()
    return value.upper() if value.isascii() else value


@dataclass(frozen=True)
class Principal:
    caller_id: str
    role: str
    student_ids: frozenset[str]


def resolve_principal(store, caller_id, role):
    caller_id = canonical_id(require_text(caller_id, "caller_id"))
    if role not in ROLES:
        raise ToolError("invalid_request", "Use role teen, parent or coach.")
    student_ids = store.scopes[role].get(caller_id)
    if student_ids is None:
        raise ToolError(
            "forbidden",
            "The caller identity and role do not match an authorized account.",
        )
    return Principal(caller_id, role, student_ids)


def require_student_access(store, principal, student_id):
    student_id = canonical_id(require_text(student_id, "student_id"))
    student = store.students.get(student_id)
    if student is None:
        raise ToolError("not_found", "The requested student does not exist.")
    if student_id not in principal.student_ids:
        raise ToolError("forbidden", "The requested student is outside your access.")
    return student


def student_from_args(store, principal, args):
    if "student_id" not in args and len(principal.student_ids) > 1:
        raise ToolError(
            "needs_clarification",
            "Use list_students and provide the student_id you mean.",
        )
    return require_student_access(store, principal, args.get("student_id"))
