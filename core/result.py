"""Result of a command — the contract between modules and UI.

Result:
  ok      — success or failure;
  kind    — result type ("battle_status", "dice_roll", "help_action", ...);
  text    — human-readable text for the console;
  payload — structured data for Android UI and tests;
  error   — dict {code, message, hint} when ok=False.

Factories: Result.text_only(), Result.data(), Result.fail(),
Result.from_error() for DmError instances.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Result:
    ok: bool = True
    kind: str = "text"
    text: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    error: dict | None = None

    @classmethod
    def text_only(cls, text: str, kind: str = "text") -> "Result":
        return cls(ok=True, kind=kind, text=text)

    @classmethod
    def data(cls, kind: str, payload: dict, text: str = "") -> "Result":
        return cls(ok=True, kind=kind, text=text, payload=payload)

    @classmethod
    def fail(cls, code: str, message: str, hint: str | None = None,
             kind: str = "error", text: str = "") -> "Result":
        return cls(
            ok=False, kind=kind,
            text=text or message,
            error={"code": code, "message": message, "hint": hint},
        )

    @classmethod
    def from_error(cls, e, kind: str = "error") -> "Result":
        """Wraps a DmError into Result.fail."""
        return cls.fail(
            code=getattr(e, "code", "error"),
            message=getattr(e, "message", str(e)) or str(e),
            hint=getattr(e, "hint", None),
            kind=kind,
        )

    def __str__(self) -> str:
        return self.text
