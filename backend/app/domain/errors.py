class RuleViolation(ValueError):
    """A request breaks a game rule. `code` is stable and machine-readable; `field` is the path
    of the offending request field when there is one (e.g. `("attributes", "strength")`)."""

    def __init__(self, code: str, message: str, field: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.field = field
