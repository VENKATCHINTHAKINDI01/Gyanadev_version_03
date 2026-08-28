"""api/routes/audio.py — STT and TTS endpoints."""
from __future__ import annotations
import logging
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from auth.routes import get_current_student

router = APIRouter(prefix="/api/v1/audio", tags=["audio"])
logger = logging.getLogger(__name__)

@router.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    language: str = Form("auto"),
    student=Depends(get_current_student),
):
    from api.config import get_settings
    from multilingual.sarvam import SarvamSTT
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(400, "Empty audio file")
    settings = get_settings()
    stt = SarvamSTT(api_key=settings.sarvam_api_key, model=settings.sarvam_stt_model)
    try:
        lang_hint = None if language == "auto" else language
        text, detected = await stt.transcribe_async(audio_bytes, language=lang_hint)
        return {"text": text, "detected_language": detected}
    except Exception as e:
        logger.error(f"STT error: {e}")
        raise HTTPException(500, f"Transcription failed: {e}")

@router.post("/speak")
async def speak_text(
    text: str = Form(..., max_length=4000),
    language: str = Form("en"),
    student=Depends(get_current_student),
):
    from api.config import get_settings
    from multilingual.sarvam import SarvamTTS, clean_for_tts
    if not text.strip():
        raise HTTPException(400, "Empty text")
    settings = get_settings()
    tts = SarvamTTS(api_key=settings.sarvam_api_key,
                    model=settings.sarvam_tts_model,
                    pace=settings.sarvam_tts_pace,
                    speaker=student.get("preferred_voice"))
    try:
        clean = clean_for_tts(text)
        if not clean:
            raise HTTPException(400, "No speakable content")
        audio_bytes = await tts.speak_async(clean, language=language)
        return Response(content=audio_bytes, media_type="audio/wav")
    except Exception as e:
        logger.error(f"TTS error: {e}")
        raise HTTPException(500, f"TTS failed: {e}")


@router.get("/voices")
async def list_voices(student=Depends(get_current_student)) -> dict:
    """Voices a student can choose for Guruji.

    A curated subset of Sarvam's 38 bulbul:v3 speakers — the full list would
    overwhelm a child, and `varun` is excluded outright because Sarvam
    documents it as a dramatic villain/suspense voice.
    Set one via PATCH /api/v1/student/preferences {"preferred_voice": "<id>"}.
    """
    from multilingual.sarvam import SELECTABLE_VOICES, resolve_speaker
    current = resolve_speaker(
        student.get("preferred_language", "en"),
        student.get("preferred_voice"),
    )
    return {"voices": list(SELECTABLE_VOICES), "current": current}
