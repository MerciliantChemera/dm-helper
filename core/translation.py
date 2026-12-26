"""Localization: per-module language files with fallback.

Layout:
    core/lang/ru.json, core/lang/en.json
    modules/<name>/lang/ru.json, modules/<name>/lang/en.json

A Translation object holds strings from all languages of one scope plus an
optional parent (core translation for modules). Lookup order:
    1. current language
    2. fallback language (en)
    3. parent lookup (for modules → core)
    4. return the key (t) / None (raw)

API:
    t(key, **fmt) -> str    — string value, formatted if kwargs given;
                              returns the key if missing everywhere
    raw(key)      -> Any    — original value (str, list, dict) or None
    has(key)      -> bool

Language selection: settings.lang(), default "ru". Fallback: "en".
"""

import json
from pathlib import Path


class Translation:
    def __init__(self, strings_by_lang: dict[str, dict],
                 lang: str = "ru", fallback_lang: str = "en",
                 parent: "Translation | None" = None):
        self._strings_by_lang = strings_by_lang
        self._lang = lang
        self._fallback_lang = fallback_lang
        self._parent = parent

    @classmethod
    def empty(cls, lang: str = "ru", fallback_lang: str = "en") -> "Translation":
        return cls({}, lang=lang, fallback_lang=fallback_lang)

    @classmethod
    def from_dir(cls, lang_dir, lang: str = "ru", fallback_lang: str = "en",
                 parent: "Translation | None" = None) -> "Translation":
        strings_by_lang: dict[str, dict] = {}
        p = Path(lang_dir)
        if p.is_dir():
            for f in p.glob("*.json"):
                code = f.stem
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        strings_by_lang[code] = data
                except (json.JSONDecodeError, OSError):
                    pass
        return cls(strings_by_lang, lang=lang, fallback_lang=fallback_lang, parent=parent)

    def t(self, key: str, **fmt) -> str:
        value = self._lookup(key)
        if value is None:
            if self._parent is not None:
                return self._parent.t(key, **fmt)
            return key
        s = str(value)
        if fmt:
            try:
                return s.format(**fmt)
            except (KeyError, IndexError, ValueError):
                return s
        return s

    def raw(self, key: str):
        value = self._lookup(key)
        if value is None and self._parent is not None:
            return self._parent.raw(key)
        return value

    def has(self, key: str) -> bool:
        if self._lookup(key) is not None:
            return True
        if self._parent is not None:
            return self._parent.has(key)
        return False

    def _lookup(self, key: str):
        for lang in (self._lang, self._fallback_lang):
            strings = self._strings_by_lang.get(lang, {})
            if key in strings:
                return strings[key]
        return None
