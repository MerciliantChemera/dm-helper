"""Engine exceptions.

DmError — base with a machine-readable code and optional hint.
The dispatcher catches DmError and converts it to Result.fail(code, msg, hint).

MissingService does NOT inherit DmError — it signals a bootstrap wiring bug,
not a user error, and should not be swallowed by the dispatcher.
"""


class DmError(Exception):
    """Base assistant error."""
    code = "error"
    hint: str | None = None

    def __init__(self, message: str = "", *, hint: str | None = None,
                 code: str | None = None):
        super().__init__(message)
        self.message = message
        if hint is not None:
            self.hint = hint
        if code is not None:
            self.code = code


class UnknownModule(DmError):
    code = "unknown_module"


class UnknownAction(DmError):
    code = "unknown_action"


class InvalidArgs(DmError):
    code = "invalid_args"


class NotFound(DmError):
    code = "not_found"


class StorageError(DmError):
    code = "storage_error"


class ExpressionError(DmError):
    code = "expression_error"


class SettingsError(DmError):
    code = "settings_error"


class MissingService(Exception):
    """A service requested via services.require() is not registered.

    This is a bootstrap (wiring) bug, not a user-facing error.
    Does not inherit DmError on purpose.
    """
