"""Errors raised by the backend's rules, which the API turns into HTTP responses."""


class NotFound(Exception):
    """Something asked for does not exist."""


class Conflict(Exception):
    """A request breaks one of the rules, such as paying a claim twice."""
