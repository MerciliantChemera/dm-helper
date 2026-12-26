"""Small utilities used across core and modules."""

import re


def slugify(s: str) -> str:
    """Safe file/id name from an arbitrary string.

    Lowercase, spaces → '_', strip non-word chars. Cyrillic is preserved.
    Example: 'Серый Волк' → 'серый_волк', 'Goblin Boss!' → 'goblin_boss'.
    """
    s = str(s).strip().lower()
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"[^\w\-]", "", s, flags=re.UNICODE)
    return s or "unnamed"
