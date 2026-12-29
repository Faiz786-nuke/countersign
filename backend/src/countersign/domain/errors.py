"""Errors the rest of the application can raise without knowing about HTTP."""


class CountersignError(Exception):
    title = "Something went wrong"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFound(CountersignError):
    title = "Not found"


class Conflict(CountersignError):
    title = "Conflict"


class InvalidInput(CountersignError):
    title = "Invalid input"


class RuleError(InvalidInput):
    """A rule condition that cannot be used. ``column`` is 1-based."""

    title = "Invalid condition"

    def __init__(self, detail: str, column: int | None = None) -> None:
        super().__init__(detail)
        self.column = column
