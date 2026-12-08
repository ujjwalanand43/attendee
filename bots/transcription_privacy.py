"""Deployment policy for recordings leaving Attendee."""
import os
from urllib.parse import urlsplit

_PROVIDER_NAMES = {
    "DEEPGRAM": "deepgram",
    "CLOSED_CAPTION_FROM_PLATFORM": "platform_captions",
    "GLADIA": "gladia",
    "OPENAI": "openai",
    "ASSEMBLY_AI": "assembly_ai",
    "SARVAM": "sarvam",
    "ELEVENLABS": "elevenlabs",
    "KYUTAI": "kyutai",
    "CUSTOM_ASYNC": "custom_async",
    "CUSTOM_ASYNC_V2": "custom_async_v2",
}
_SAAS_PROVIDERS = {"deepgram", "platform_captions"}
_KNOWN_PROVIDERS = set(_PROVIDER_NAMES.values()) | {"attendee", "gemini", "muse", "groq", "soniox"}
DEEPGRAM_PRIVACY_OPTIONS = {"mip_opt_out": "true", "redact_usage": "true"}


def transcription_policy():
    mode = os.getenv("AI_PROVIDER_POLICY_MODE", "saas")
    raw = os.getenv("AI_APPROVED_PROVIDERS")
    approved = {name.strip().lower() for name in raw.split(",")} if raw is not None else (_SAAS_PROVIDERS if mode == "saas" else set())
    if mode not in {"saas", "restricted"} or not approved or not approved <= _KNOWN_PROVIDERS:
        return {"version": 1, "mode": mode, "approved": []}
    return {"version": 1, "mode": mode, "approved": sorted(approved & set(_PROVIDER_NAMES.values()))}


def provider_approved(provider):
    from .models import TranscriptionProviders

    try:
        return _PROVIDER_NAMES[TranscriptionProviders(provider).name] in transcription_policy()["approved"]
    except (KeyError, ValueError):
        return False


def approved_deepgram_callback(callback):
    if not callback:
        return True
    # The callback is not redacted in Deepgram usage records. Allow only an
    # operator-configured static HTTPS URL, without tokens or per-meeting data.
    try:
        url = urlsplit(callback)
        return (
            callback == os.getenv("DEEPGRAM_TRANSCRIPT_CALLBACK_URL")
            and url.scheme == "https"
            and bool(url.hostname)
            and not (url.username or url.password or url.query or url.fragment)
            and "?" not in callback
            and "#" not in callback
        )
    except ValueError:
        return False
