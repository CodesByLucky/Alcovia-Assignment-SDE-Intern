class ToolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class JournalError(Exception):
    pass


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ToolError("invalid_request", f"Provide a nonempty {field} string.")
    return value
