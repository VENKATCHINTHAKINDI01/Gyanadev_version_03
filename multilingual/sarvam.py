"""
multilingual/sarvam.py — Sarvam STT, TTS, and language detection.

FIX 2: TTS 400 error — correct Sarvam TTS v2 API format.
        The endpoint is /v1/text-to-speech (not /text-to-speech).
        Required fields: inputs[], target_language_code, speaker, model.
"""
from __future__ import annotations
import base64
import logging
import re
import requests
import aiohttp

logger = logging.getLogger(__name__)

# ── Sarvam API endpoints ───────────────────────────────────────────
SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"

# ── Language code mappings ─────────────────────────────────────────
ISO_TO_BCP47: dict[str, str] = {
    "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN", "kn": "kn-IN",
    "ml": "ml-IN", "mr": "mr-IN", "bn": "bn-IN", "gu": "gu-IN",
    "pa": "pa-IN", "or": "od-IN", "as": "as-IN", "ur": "ur-IN",
    "sa": "sa-IN", "en": "en-IN",
}
BCP47_TO_ISO: dict[str, str] = {v: k for k, v in ISO_TO_BCP47.items()}

# ── Default voices ─────────────────────────────────────────────────
# Source of truth is the LIVE API, not README.md. The README's table
# (meera/pavithra/maitreyi/diya/iniya/aarohi/ria) lists bulbul:v1-era speakers
# that Sarvam has since retired — every one of them now returns
# `400 Speaker '<name>' is not recognized`, which is why voice output failed
# outright. Verified against bulbul:v3 on 2026-08-28; each name below was
# confirmed to synthesise successfully.
#
# To re-check after a Sarvam update, POST to /text-to-speech with a bogus
# speaker: the 400 response enumerates the currently valid names.
VALID_SPEAKERS: frozenset[str] = frozenset({
    "aditya", "ritu", "ashutosh", "priya", "neha", "rahul", "pooja", "rohan",
    "simran", "kavya", "amit", "dev", "ishita", "shreya", "ratan", "varun",
    "manan", "sumit", "roopa", "kabir", "aayan", "shubh", "advait", "anand",
    "tanya", "tarun", "sunny", "mani", "gokul", "vijay", "shruti", "suhani",
    "mohit", "kavitha", "rehan", "soham", "rupali", "niharika",
})

# Gender per Sarvam's bulbul:v3 documentation. Used to offer the child a
# choice of Guruji's voice rather than assuming one.
# `varun` is deliberately excluded from the selectable list below: Sarvam
# documents it as a deep, dramatic villain/suspense voice — wrong for a
# children's teacher, even though the API accepts it.
MALE_SPEAKERS: tuple[str, ...] = (
    "shubh", "aditya", "rahul", "rohan", "amit", "dev", "ratan", "manan",
    "sumit", "kabir", "aayan", "ashutosh", "advait", "anand", "tarun",
    "sunny", "mani", "gokul", "vijay", "mohit", "rehan", "soham",
)
FEMALE_SPEAKERS: tuple[str, ...] = (
    "ritu", "priya", "neha", "pooja", "simran", "kavya", "ishita", "shreya",
    "roopa", "tanya", "shruti", "suhani", "kavitha", "rupali",
)
SPEAKER_GENDER: dict[str, str] = {
    **{s: "male" for s in MALE_SPEAKERS},
    **{s: "female" for s in FEMALE_SPEAKERS},
}

# A short curated set shown in the UI — the full 38 would overwhelm a child.
# Every entry is verified live against bulbul:v3.
SELECTABLE_VOICES: tuple[dict[str, str], ...] = (
    {"id": "anand",   "label": "Guruji (warm male)",    "gender": "male"},
    {"id": "aditya",  "label": "Aditya (bright male)",  "gender": "male"},
    {"id": "advait",  "label": "Advait (calm male)",    "gender": "male"},
    {"id": "gokul",   "label": "Gokul (playful male)",  "gender": "male"},
    {"id": "ritu",    "label": "Ritu (warm female)",    "gender": "female"},
    {"id": "kavitha", "label": "Kavitha (gentle female)","gender": "female"},
    {"id": "shruti",  "label": "Shruti (bright female)", "gender": "female"},
    {"id": "suhani",  "label": "Suhani (playful female)","gender": "female"},
)

# Guruji reads as a male teacher, so the default is male; a child can change it
# via PATCH /api/v1/student/preferences (preferred_voice).
FALLBACK_SPEAKER = "anand"

# One speaker handles every language (the language comes from
# target_language_code), so these vary only for a little regional colour.
DEFAULT_VOICES: dict[str, str] = {
    "hi": "anand",    "te": "anand",    "ta": "advait",
    "kn": "advait",   "ml": "advait",   "mr": "anand",
    "bn": "aditya",   "en": "anand",
    "gu": "aditya",   "pa": "aditya",   "or": "gokul",
    "as": "gokul",    "ur": "anand",    "sa": "anand",
}


def resolve_speaker(language: str, preferred: str | None = None) -> str:
    """Pick a speaker Sarvam will actually accept.

    A stale `preferred_voice` stored on an old student profile (e.g. the
    long-gone "meera"/"amelia") would otherwise 400 the whole request, so
    anything unrecognised falls back rather than failing the child's audio.
    """
    if preferred and preferred in VALID_SPEAKERS:
        return preferred
    return DEFAULT_VOICES.get(language, FALLBACK_SPEAKER)

TTS_SUPPORTED = set(ISO_TO_BCP47.keys())

# ── Audio mime detection ───────────────────────────────────────────

def _detect_audio_mime(data: bytes) -> str:
    if len(data) >= 4:
        if data[:4] == b"RIFF":
            return "audio/wav"
        if data[:4] == b"OggS":
            return "audio/ogg"
        if data[:4] == bytes([0x1A, 0x45, 0xDF, 0xA3]):
            return "audio/webm"
    return "audio/webm"  # browser default


# ── Script-based language detection ───────────────────────────────

class LanguageDetector:
    """Detect Indian language from Unicode script ranges."""

    SCRIPT_RANGES = [
        (0x0900, 0x097F, "hi"),   # Devanagari → Hindi/Marathi/Sanskrit
        (0x0C00, 0x0C7F, "te"),   # Telugu
        (0x0B80, 0x0BFF, "ta"),   # Tamil
        (0x0C80, 0x0CFF, "kn"),   # Kannada
        (0x0D00, 0x0D7F, "ml"),   # Malayalam
        (0x0980, 0x09FF, "bn"),   # Bengali
        (0x0A80, 0x0AFF, "gu"),   # Gujarati
        (0x0A00, 0x0A7F, "pa"),   # Punjabi (Gurmukhi)
        (0x0B00, 0x0B7F, "or"),   # Odia
        (0x0600, 0x06FF, "ur"),   # Arabic script → Urdu
    ]

    def detect(self, text: str, fallback: str = "en") -> str:
        result = self._detect_by_script(text)
        if result:
            return result
        try:
            from langdetect import detect
            return detect(text)
        except Exception:
            return fallback

    def _detect_by_script(self, text: str) -> str | None:
        counts: dict[str, int] = {}
        for ch in text:
            cp = ord(ch)
            for lo, hi, lang in self.SCRIPT_RANGES:
                if lo <= cp <= hi:
                    counts[lang] = counts.get(lang, 0) + 1
                    break
        if not counts:
            return None
        return max(counts, key=counts.get)


# ── Sarvam STT ────────────────────────────────────────────────────

class SarvamSTT:
    def __init__(self, api_key: str, model: str = "saaras:v3", mode: str = "transcribe"):
        self.api_key = api_key
        self.model   = model
        self.mode    = mode

    def transcribe(self, audio_bytes: bytes, language: str | None = None) -> tuple[str, str]:
        lang_code = ISO_TO_BCP47.get(language, "unknown") if language and language != "auto" else "unknown"
        mime  = _detect_audio_mime(audio_bytes)
        fname = "audio.webm" if "webm" in mime else ("audio.wav" if "wav" in mime else "audio.ogg")
        files = {"file": (fname, audio_bytes, mime)}
        data  = {"model": self.model, "language_code": lang_code, "mode": self.mode}
        r = requests.post(
            SARVAM_STT_URL,
            headers={"api-subscription-key": self.api_key},
            files=files, data=data, timeout=30,
        )
        r.raise_for_status()
        result   = r.json()
        text     = result.get("transcript", "")
        detected = BCP47_TO_ISO.get(result.get("language_code", "en-IN"), "en")
        return text, detected

    async def transcribe_async(self, audio_bytes: bytes, language: str | None = None) -> tuple[str, str]:
        lang_code = ISO_TO_BCP47.get(language, "unknown") if language and language != "auto" else "unknown"
        mime  = _detect_audio_mime(audio_bytes)
        fname = "audio.webm" if "webm" in mime else ("audio.wav" if "wav" in mime else "audio.ogg")
        form  = aiohttp.FormData()
        form.add_field("file", audio_bytes, filename=fname, content_type=mime)
        form.add_field("model", self.model)
        form.add_field("language_code", lang_code)
        form.add_field("mode", self.mode)
        async with aiohttp.ClientSession() as s:
            async with s.post(
                SARVAM_STT_URL,
                headers={"api-subscription-key": self.api_key},
                data=form,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                resp.raise_for_status()
                result = await resp.json()
        text     = result.get("transcript", "")
        detected = BCP47_TO_ISO.get(result.get("language_code", "en-IN"), "en")
        return text, detected


# ── Sarvam TTS ────────────────────────────────────────────────────

class SarvamTTS:
    """
    Sarvam Bulbul v2 TTS.

    Correct API format:
    POST https://api.sarvam.ai/text-to-speech
    Headers: api-subscription-key
    Body (JSON):
      {
        "inputs": ["text chunk"],
        "target_language_code": "hi-IN",
        "speaker": "ritu",
        "model": "bulbul:v3",
        "enable_preprocessing": true,
        "pace": 0.95
      }
    Returns: { "audios": ["<base64 wav>", ...] }
    """

    def __init__(
        self,
        api_key: str,
        model: str = "bulbul:v3",
        pace: float = 0.95,
        speaker: str | None = None,
    ):
        self.api_key = api_key
        self.model   = model
        self.pace    = pace
        # The student's chosen voice; validated per-call by resolve_speaker so a
        # stale or unknown name degrades instead of failing the request.
        self.speaker = speaker

    def speak(self, text: str, language: str = "en") -> bytes:
        """Synthesize text → WAV bytes."""
        lang_code = ISO_TO_BCP47.get(language, "en-IN")
        speaker   = resolve_speaker(language, getattr(self, "speaker", None))

        # Split long text into ≤500 char chunks
        chunks = self._chunk_text(text, max_chars=500)
        all_audio = b""

        for chunk in chunks:
            if not chunk.strip():
                continue
            payload = {
                "inputs":                [chunk],
                "target_language_code":  lang_code,
                "speaker":               speaker,
                "model":                 self.model,
                "enable_preprocessing":  True,
                "pace":                  self.pace,
            }
            r = requests.post(
                SARVAM_TTS_URL,
                headers={
                    "api-subscription-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=30,
            )
            if r.status_code != 200:
                logger.error(f"TTS error {r.status_code}: {r.text[:300]}")
                r.raise_for_status()
            result = r.json()
            audios = result.get("audios", [])
            if audios:
                all_audio += base64.b64decode(audios[0])

        return all_audio

    async def speak_async(self, text: str, language: str = "en") -> bytes:
        lang_code = ISO_TO_BCP47.get(language, "en-IN")
        speaker   = resolve_speaker(language, getattr(self, "speaker", None))
        chunks    = self._chunk_text(text, max_chars=500)
        all_audio = b""

        async with aiohttp.ClientSession() as s:
            for chunk in chunks:
                if not chunk.strip():
                    continue
                payload = {
                    "inputs":               [chunk],
                    "target_language_code": lang_code,
                    "speaker":              speaker,
                    "model":                self.model,
                    "enable_preprocessing": True,
                    "pace":                 self.pace,
                }
                async with s.post(
                    SARVAM_TTS_URL,
                    headers={
                        "api-subscription-key": self.api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        logger.error(f"TTS async error {resp.status}: {body[:300]}")
                        resp.raise_for_status()
                    result = await resp.json()
                    audios = result.get("audios", [])
                    if audios:
                        all_audio += base64.b64decode(audios[0])

        return all_audio

    @staticmethod
    def _chunk_text(text: str, max_chars: int = 500) -> list[str]:
        """Split text at sentence boundaries for TTS."""
        if len(text) <= max_chars:
            return [text]
        sentences = re.split(r"(?<=[.!?।॥])\s+", text)
        chunks, current = [], ""
        for s in sentences:
            if len(current) + len(s) + 1 <= max_chars:
                current = (current + " " + s).strip()
            else:
                if current:
                    chunks.append(current)
                current = s[:max_chars]
        if current:
            chunks.append(current)
        return chunks or [text[:max_chars]]


# ── Clean text for TTS ────────────────────────────────────────────

def clean_for_tts(text: str) -> str:
    """Strip markdown, citations, labels before sending to TTS."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"📖.*$", "", text, flags=re.MULTILINE)    # strip citation line
    text = re.sub(r"\[BG\.\d+\.\d+\]", "", text)             # strip inline refs
    text = re.sub(r"\[MB\.[^\]]+\]", "", text)
    text = re.sub(r"\[RY\.[^\]]+\]", "", text)
    text = re.sub(r"\[Passage \d+[^\]]*\]", "", text)
    text = re.sub(r"\*+", "", text)                           # bold/italic
    text = re.sub(r"`+", "", text)                            # code
    text = re.sub(r"#+\s*", "", text)                         # headers
    text = re.sub("[\U0001F300-\U0001FFFF]", "", text)        # emoji
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()