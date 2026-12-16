"""Interpret requests as filters; titles always come from the verified catalog."""

import json
import re
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from app.core.config import get_settings
from app.discovery.engine import Snapshot, tokens
from app.discovery.schemas import FinderIntent

_ALIASES = {
    "animated": "Animation", "animation": "Animation", "cartoon": "Animation",
    "science fiction": "Science Fiction", "sci-fi": "Science Fiction", "sci fi": "Science Fiction",
    "adventure": "Adventure", "comedy": "Comedy", "documentary": "Documentary",
    "documentaries": "Documentary", "drama": "Drama", "fantasy": "Fantasy",
    "romance": "Romance", "thriller": "Thriller", "horror": "Horror", "action": "Action",
}


def rule_intent(queries: list[str], data: Snapshot) -> FinderIntent:
    available = {genre.strip().casefold(): genre.strip() for movie in data.movies
                 for genre in ([item.name for item in movie.normalized_genres] or movie.genres.split(","))
                 if genre.strip()}
    aliases = {**_ALIASES, **available}
    # Match the common alternate names to the catalog's actual genre spelling.
    if "sci-fi" in available:
        for name in ("science fiction", "sci-fi", "sci fi"):
            aliases[name] = available["sci-fi"]
    languages = {name.casefold(): code for code, name in data.language_names.items()}
    languages.update({code.casefold(): code for code in data.language_names})
    intent = FinderIntent()
    for query in queries:
        text = query.casefold()
        found = []
        consumed = text
        for alias, canonical in sorted(aliases.items(), key=lambda item: len(item[0]), reverse=True):
            pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
            if re.search(pattern, consumed):
                if canonical not in found:
                    found.append(canonical)
                consumed = re.sub(pattern, " ", consumed)
        if found:
            intent.genres = found[:5]
        for name, code in sorted(languages.items(), key=lambda item: len(item[0]), reverse=True):
            pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
            if re.search(pattern, consumed):
                intent.language_code = code
                consumed = re.sub(pattern, " ", consumed)
                break
        runtime = re.search(r"(?:under|less than|shorter than|at most|up to)\s+(\d+)\s*(minutes?|mins?|hours?|hrs?)", text)
        if runtime:
            minutes = int(runtime.group(1)) * (60 if runtime.group(2).startswith("h") else 1)
            if 1 <= minutes <= 1440:
                intent.max_runtime_minutes = minutes
            consumed = consumed.replace(runtime.group(0), " ")
        elif re.search(r"\bshorter\b", text):
            intent.max_runtime_minutes = max(1, (intent.max_runtime_minutes or 60) // 2)
        if re.search(r"\b(?:family[ -]friendly|all[ -]ages|for (?:the )?family|kids)\b", text):
            intent.family_friendly = True
        if re.search(r"\b(?:unwatched|not (?:yet )?seen|haven.t (?:yet )?seen)\b", text):
            intent.exclude_watched = True
        words = sorted(word for word in tokens(consumed) if not word.isdigit())[:6]
        if words:
            intent.keywords = words
    return intent


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def ollama_intent(queries: list[str]) -> FinderIntent | None:
    settings = get_settings()
    if not settings.ollama_model:
        return None
    base = urlsplit(settings.ollama_url)
    if base.scheme not in {"http", "https"} or not base.hostname or base.username or base.password or base.query or base.fragment:
        return None
    body = json.dumps({
        "model": settings.ollama_model, "stream": False,
        "format": FinderIntent.model_json_schema(),
        "system": "Extract only movie search filters from the conversation. Do not suggest titles. "
                  "Use language codes, genre names, and short descriptive keywords. "
                  "Preserve prior filters unless the latest request changes them.",
        "prompt": json.dumps(queries, ensure_ascii=False), "options": {"temperature": 0, "num_predict": 300},
    }).encode()
    request = Request(settings.ollama_url.rstrip("/") + "/api/generate", data=body,
                      headers={"Content-Type": "application/json"}, method="POST")
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(request, timeout=12) as response:
            raw = response.read(65_537)
        if len(raw) > 65_536:
            return None
        result = json.loads(raw)
        return FinderIntent.model_validate_json(result["response"])
    except (OSError, URLError, ValueError, KeyError, TypeError):
        return None


def interpret(queries: list[str], data: Snapshot, *, use_model: bool) -> tuple[FinderIntent, str]:
    rules = rule_intent(queries, data)
    model = ollama_intent(queries) if use_model else None
    if model is None:
        return rules, "rules"
    # Explicit filters detected by rules always take precedence over model output.
    if model.language_code and model.language_code not in data.language_names:
        return rules, "rules"
    model.genres = rules.genres or model.genres
    model.language_code = rules.language_code or model.language_code
    model.max_runtime_minutes = rules.max_runtime_minutes or model.max_runtime_minutes
    model.family_friendly = rules.family_friendly or model.family_friendly
    model.exclude_watched = rules.exclude_watched or model.exclude_watched
    model.keywords = rules.keywords or model.keywords
    return model, "ollama"
