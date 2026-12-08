"""AI explanations and structured calls: Claude when ANTHROPIC_API_KEY is set, otherwise Gemini (GEMINI_API_KEY).
Output separates code-cited observations from inferences."""
from __future__ import annotations

import json
import logging
import os

import anthropic

from ..config import get_settings

log = logging.getLogger(__name__)

SYSTEM = """You are a senior reverse engineer helping a developer understand software they own \
or are authorised to inspect. The code you see was produced by a decompiler (JADX/Apktool for Android, ILSpy for .NET, Ghidra pseudo-C for native code) and is an \
APPROXIMATION of the original source: names may be obfuscated, control flow may be restructured, \
comments and formatting are lost. Never claim it is the exact original source.

Separate what you can see from what you guess:
- "observations": statements directly verifiable in the supplied text. Every observation must cite the \
line numbers it rests on (use [] only for project-level facts that were supplied to you as verified facts).
- "inferences": your interpretation of intent, purpose, likely original naming, or behaviour that depends \
on code you were not shown. Give each a confidence of low/medium/high.
Be concrete and useful to a programmer. Do not pad."""

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "lines": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["text", "lines"],
                "additionalProperties": False,
            },
        },
        "inferences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["text", "confidence"],
                "additionalProperties": False,
            },
        },
        "symbols": {
            "type": "array",
            "description": "Classes, methods and functions in the supplied code with one-line explanations",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {"type": "string"},
                    "line": {"type": "integer"},
                    "explanation": {"type": "string"},
                },
                "required": ["name", "kind", "line", "explanation"],
                "additionalProperties": False,
            },
        },
        "dependencies": {
            "type": "array",
            "description": "Other classes/files/libraries this code relies on",
            "items": {"type": "string"},
        },
    },
    "required": ["summary", "observations", "inferences", "symbols", "dependencies"],
    "additionalProperties": False,
}


class AIUnavailable(RuntimeError):
    pass


def number_lines(text: str, start: int = 1) -> str:
    return "\n".join(f"{i:>5} | {line}" for i, line in enumerate(text.splitlines(), start))


def explain(task: str, material: str) -> dict:
    settings = get_settings()
    if len(material) > settings.ai_max_input_chars:
        raise ValueError(
            f"Input is {len(material):,} characters; the limit is {settings.ai_max_input_chars:,}. "
            "Explain a smaller selection or a single file."
        )
    result, model = call_json(SYSTEM, f"{task}\n\n<material>\n{material}\n</material>", SCHEMA, fast=True)
    result["_model"] = model
    return result


def provider() -> str | None:
    """Which AI backend to use. auto: Claude if its key is set, else Gemini if its key is set, else none."""
    from . import gemini
    choice = get_settings().ai_provider.lower()
    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    if choice in ("claude", "gemini"):
        return choice
    return "claude" if has_claude else "gemini" if gemini.api_key() else None


def max_parallel() -> int:
    """Parallel AI calls for reconstruction: Gemini free-tier limits are tight, so one at a time."""
    s = get_settings()
    return s.gemini_parallel if provider() == "gemini" else s.recon_parallel


def call_json(system: str, prompt: str, schema: dict, *, max_tokens: int = 32000,
              effort: str = "medium", what: str = "Explanation", fast: bool = False) -> tuple[dict, str]:
    """One structured-output call to the configured AI. Returns (parsed JSON, model id). Raises AIUnavailable.
    fast=True means the user is waiting (explanations): use the quickest model / lowest effort."""
    p = provider()
    if p is None:
        raise AIUnavailable("No AI API key is configured. Set ANTHROPIC_API_KEY (Claude) or GEMINI_API_KEY "
                            "(Gemini) in .env and restart.")
    if p == "gemini":
        from . import gemini
        return gemini.call_json(system, prompt, schema, max_tokens=max_tokens, what=what, unavailable=AIUnavailable,
                                fast=fast)
    return _claude_json(system, prompt, schema, max_tokens=max_tokens, effort="low" if fast else effort, what=what)


def _claude_json(system: str, prompt: str, schema: dict, *, max_tokens: int, effort: str,
                 what: str) -> tuple[dict, str]:
    settings = get_settings()
    try:
        client = anthropic.Anthropic()
    except Exception as e:  # missing credentials
        raise AIUnavailable(
            "Claude API credentials not configured (set ANTHROPIC_API_KEY or run `ant auth login`)."
        ) from e
    try:
        with client.beta.messages.stream(
            model=settings.anthropic_model,
            max_tokens=max_tokens,
            system=system,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise AIUnavailable("Claude API rejected the credentials.") from e
    except anthropic.RateLimitError as e:
        raise AIUnavailable("Claude API rate limit reached; try again shortly.") from e
    except anthropic.APIStatusError as e:
        raise AIUnavailable(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AIUnavailable("Could not reach the Claude API.") from e
    except TypeError as e:  # SDK raises this when no credentials can be resolved
        if "authentication" not in str(e):
            raise
        raise AIUnavailable(
            "Claude API credentials are not configured. Set ANTHROPIC_API_KEY in .env."
        ) from e

    if msg.stop_reason == "refusal":
        raise AIUnavailable("The model declined this request.")
    if msg.stop_reason == "max_tokens":
        raise AIUnavailable(f"{what} was too long and got cut off; try a smaller selection.")
    text = "".join(b.text for b in msg.content if b.type == "text")
    return json.loads(text), msg.model
