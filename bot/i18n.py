"""Load every user-facing string from external locale JSON files."""
import json
from functools import lru_cache
from pathlib import Path

from bot.storage import get_user_language

_LOCALE_DIR = Path(__file__).resolve().parent / "locales"
_LANGUAGE_FILES = {"fa": "farsi.json", "en": "english.json"}


@lru_cache(maxsize=2)
def _load(language):
    filename = _LANGUAGE_FILES.get(language, _LANGUAGE_FILES["fa"])
    path = _LOCALE_DIR / filename
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def t(user_id, key, **values):
    language = get_user_language(user_id)
    catalog = _load(language)
    fallback = _load("fa")
    template = catalog.get(key, fallback.get(key, key))
    return template.format(**values) if values else template


def language_code(user_id):
    return get_user_language(user_id)
