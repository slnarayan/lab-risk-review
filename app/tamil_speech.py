"""English-to-Tamil speech via Sarvam AI: translate the summary, then synthesize Tamil audio.

Requires the SARVAM_API_KEY environment variable. Only the summary text is sent
(no patient name or date of birth). Nothing is cached on disk.
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request

API_BASE = "https://api.sarvam.ai"
TRANSLATE_LIMIT = 900      # Sarvam mayura:v1 allows 1000 characters per request
TTS_LIMIT = 1500           # Sarvam text-to-speech allows 2500 characters per request
TTS_SPEAKER = "shubh"      # documented default speaker for bulbul:v3


class SarvamError(Exception):
    """Raised with a user-readable message when Sarvam cannot provide Tamil speech."""


def _api_key():
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamError("Tamil speech needs a Sarvam AI key. Set SARVAM_API_KEY and restart the app.")
    return key


def _sarvam_error_code(http_error):
    try:
        body = json.loads(http_error.read().decode("utf-8"))
        code = body.get("error", {}).get("code")
        return code if isinstance(code, str) and len(code) < 60 else None
    except Exception:
        return None


def _post(path, payload, timeout=60):
    req = urllib.request.Request(
        API_BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "api-subscription-key": _api_key()},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # Only the error code is read from the body; the message is not shown, since it may echo request text.
        code = _sarvam_error_code(e)
        suffix = f" (Sarvam code: {code})" if code else ""
        if e.code in (401, 403):
            raise SarvamError(
                f"Sarvam AI rejected the request ({e.code}){suffix}. Check that SARVAM_API_KEY is correct "
                "and active, that the app was restarted after setting it, and that the account has "
                "credits and access to the Translate and Text-to-Speech APIs."
            ) from e
        if e.code == 429:
            raise SarvamError(f"Sarvam AI rate limit reached (429){suffix}. Wait a minute and try again.") from e
        raise SarvamError(f"Sarvam AI returned an error ({e.code}){suffix}. Try again later.") from e
    except urllib.error.URLError as e:
        raise SarvamError("Could not reach Sarvam AI. Check the internet connection.") from e


def chunk_text(text, limit):
    """Split text into pieces of at most `limit` characters, breaking at sentences or spaces."""
    pieces = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if pieces and sentence and len(pieces[-1]) + 1 + len(sentence) <= limit:
            pieces[-1] = f"{pieces[-1]} {sentence}".strip()
        elif sentence:
            pieces.append(sentence)
    return [p for p in pieces if p]


def translate_to_tamil(text):
    parts = []
    for chunk in chunk_text(text, TRANSLATE_LIMIT):
        data = _post("/translate", {
            "input": chunk,
            "source_language_code": "en-IN",
            "target_language_code": "ta-IN",
            "model": "mayura:v1",
            "mode": "formal",
            "numerals_format": "international",
        })
        parts.append(data["translated_text"])
    return " ".join(parts)


def synthesize_tamil(tamil_text):
    """Return MP3 bytes. Chunks are concatenated, which browsers play as one stream."""
    audio = bytearray()
    for chunk in chunk_text(tamil_text, TTS_LIMIT):
        data = _post("/text-to-speech", {
            "text": chunk,
            "language_code": "ta-IN",
            "model": "bulbul:v3",
            "speaker": TTS_SPEAKER,
            "pace": 1.0,
            "speech_sample_rate": 24000,
            "output_audio_codec": "mp3",
        })
        for item in data["audios"]:
            audio += base64.b64decode(item)
    return bytes(audio)


def english_to_tamil_speech(english_text):
    """Return (tamil_text, mp3_bytes)."""
    tamil_text = translate_to_tamil(english_text)
    return tamil_text, synthesize_tamil(tamil_text)
