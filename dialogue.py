"""Internal validation failures, not conversation messages."""


class DialogueError(RuntimeError):
    """A model draft violated local policy; no changes should be published."""


class RetryTurn(RuntimeError):
    """A local state change invalidated an in-flight completion."""
