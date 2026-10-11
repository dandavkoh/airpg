class RuleViolation(ValueError):
    """A request breaks a game rule. `code` is stable and machine-readable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
