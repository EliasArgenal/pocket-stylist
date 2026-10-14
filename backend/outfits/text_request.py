"""
Turns a free-text outfit request ("dinner with my in-laws tomorrow at 7pm")
into a structured {occasion, datetime} using an OpenAI-compatible chat model.

Configured via settings / .env: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.
Everything here fails soft where it can: a missing occasion or time just means
"don't filter on that", and only a broken/missing LLM setup raises LLMError.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings

from closet.models import ClothingItem

logger = logging.getLogger(__name__)

VALID_OCCASIONS = {c for c, _ in ClothingItem.Occasion.choices}


class LLMError(Exception):
    """The language-model call isn't configured or failed."""


_SYSTEM_PROMPT = """You extract details from a person's request for an outfit.
Reply with ONLY a JSON object with exactly these keys:
  "occasion": one of "CASUAL", "FORMAL", "ATHLETIC", or null if you can't tell.
    CASUAL = everyday/relaxed (hanging out, errands, movie, school).
    FORMAL = dressy (dinner with in-laws, interview, wedding, work event, date night, church).
    ATHLETIC = workout, gym, running, sports.
  "datetime": the local date and time the outfit is for as ISO 8601
    "YYYY-MM-DDTHH:MM" (no timezone), or null if no time is mentioned.
    If only a date is given, use 12:00. Resolve words like "tomorrow" or
    "Friday" using the current date and time provided below. A date with no
    year means its next upcoming occurrence.
  "location": the city the outfit is for, as a plain place name such as
    "New York" or "Paris", or null if no place is mentioned.
Do not add any other keys or any explanation."""


def _client():
    api_key = getattr(settings, "LLM_API_KEY", "")
    if not api_key:
        raise LLMError("LLM_API_KEY is not set in .env")
    try:
        from openai import OpenAI
    except ImportError as e:
        raise LLMError("The `openai` package isn't installed (pip install openai)") from e
    return OpenAI(base_url=getattr(settings, "LLM_BASE_URL", None) or None, api_key=api_key, timeout=20)


def parse_outfit_request(message: str, now: datetime | None = None) -> dict:
    """
    Returns {"occasion": str | None, "datetime": datetime | None,
    "location": str | None}.
    `datetime` is timezone-aware, in settings.TIME_ZONE. Raises LLMError if
    the model can't be reached.
    """
    tz = ZoneInfo(settings.TIME_ZONE)
    now = now or datetime.now(tz)

    try:
        resp = _client().chat.completions.create(
            model=getattr(settings, "LLM_MODEL", "gpt-4o-mini"),
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": f"{_SYSTEM_PROMPT}\n\nCurrent local date and time: "
                               f"{now.strftime('%A %Y-%m-%d %H:%M')} ({settings.TIME_ZONE}).",
                },
                {"role": "user", "content": message},
            ],
        )
        data = json.loads(resp.choices[0].message.content)
    except LLMError:
        raise
    except Exception as e:
        logger.exception("LLM request parsing failed")
        raise LLMError("The AI request failed") from e

    occasion = data.get("occasion")
    if occasion not in VALID_OCCASIONS:
        occasion = None

    when = None
    raw = data.get("datetime")
    if isinstance(raw, str):
        try:
            when = datetime.fromisoformat(raw)
            when = when.replace(tzinfo=tz) if when.tzinfo is None else when.astimezone(tz)
        except ValueError:
            when = None

    location = data.get("location")
    location = location.strip()[:100] if isinstance(location, str) and location.strip() else None

    return {"occasion": occasion, "datetime": when, "location": location}
