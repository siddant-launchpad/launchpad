class NotYet(Exception):
    """Nothing is wrong, ask again later."""

    def __init__(self, message, seconds=5):
        super().__init__(message)
        self.seconds = seconds


class Permanent(Exception):
    """Trying again can't help."""
