"""Google Gemini backend for structured (JSON-schema) calls. Used when no Claude key is configured.

google-genai SDK (pinned in requirements.txt): client.models.generate_content with response_json_schema.
"""
from __future__ import annotations

import json
import re
import logging
import os
import time

from ..config import get_settings

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 503}  # free tier hits 429 RESOURCE_EXHAUSTED often: back off and retry
BACKOFF_S = (5, 15, 30, 60)     # background jobs (reconstruction) can afford to wait
FAST_BACKOFF_S = (2, 6)         # someone is waiting for an explanation: fail fast with a clear message


def api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def call_json(system: str, prompt: str, schema: dict, *, max_tokens: int, what: str,
              unavailable: type[Exception], fast: bool = False) -> tuple[dict, str]:
    """fast=True tries the quick model first and switches straight to the main model if it is busy or
    missing, instead of sleeping through retries."""
    from google import genai
    from google.genai import errors, types

    settings = get_settings()
    key = api_key()
    if not key:
        raise unavailable("Gemini API key is not configured. Set GEMINI_API_KEY in .env.")
    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        system_instruction=system,
        max_output_tokens=min(max_tokens, settings.gemini_max_output_tokens),
        response_mime_type="application/json",
        response_json_schema=schema,
    )
    models = [settings.gemini_model]
    if fast and settings.gemini_fast_model and settings.gemini_fast_model != settings.gemini_model:
        models.insert(0, settings.gemini_fast_model)
    model = models.pop(0)
    attempt = 0
    while True:
        try:
            started = time.monotonic()
            resp = client.models.generate_content(model=model, contents=prompt, config=config)
            log.info("Gemini %s answered (%s) in %.1fs", model, what.lower(), time.monotonic() - started)
            break
        except errors.APIError as e:
            if models and e.code in RETRY_STATUS | {404}:
                log.warning("Gemini %s returned %s; switching to %s", model, e.code, models[0])
                model = models.pop(0)
                continue
            msg = str(getattr(e, "message", "") or e)
            detail = ((getattr(e, "details", None) or {}).get("error", {}) or {}).get("message") or msg
            if e.code in (400, 401, 403) and re.search(r"API key not valid|API_KEY_INVALID|invalid api key", detail, re.I):
                raise unavailable("Gemini rejected the API key (check GEMINI_API_KEY).") from e
            if e.code in (401, 403):  # valid key, but access refused (billing, region, project): show Google's reason
                raise unavailable(f"Gemini refused access: {detail[:400]}") from e
            if e.code == 404:
                raise unavailable(f"Gemini model '{model}' was not found; set GEMINI_MODEL.") from e
            backoff = FAST_BACKOFF_S if fast else BACKOFF_S
            if e.code in RETRY_STATUS and attempt < len(backoff):
                log.warning("Gemini %s, retrying in %ss", e.code, backoff[attempt])
                time.sleep(backoff[attempt])
                attempt += 1
                continue
            if e.code == 429:
                raise unavailable("The free Gemini plan is busy (too many requests this minute). Wait about a minute and try again; answers you already got are saved.") from e
            raise unavailable(f"Gemini API error {e.code}: {msg[:300]}") from e
        except Exception as e:  # network
            if type(e).__module__.startswith(("httpx", "httpcore")):
                raise unavailable("Could not reach the Gemini API.") from e
            raise

    if resp.prompt_feedback and resp.prompt_feedback.block_reason:
        raise unavailable(f"Gemini blocked the request ({resp.prompt_feedback.block_reason.name}).")
    cand = (resp.candidates or [None])[0]
    reason = cand.finish_reason.name if cand and cand.finish_reason else None
    if reason == "MAX_TOKENS":
        raise unavailable(f"{what} was too long and got cut off; try a smaller selection.")
    if reason not in (None, "STOP", "FINISH_REASON_UNSPECIFIED"):
        raise unavailable(f"Gemini stopped without an answer ({reason}).")
    text = resp.text or ""
    try:
        return json.loads(text), f"gemini/{resp.model_version or model}"
    except json.JSONDecodeError as e:
        raise unavailable("Gemini returned malformed JSON; try again.") from e
