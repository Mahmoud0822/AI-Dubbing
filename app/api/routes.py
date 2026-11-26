"""
API routes for the AI Dubbing application.
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, status
from fastapi.responses import FileResponse, JSONResponse
from typing import List, Optional, Dict, Any, Union
import os
import uuid
import logging
from pathlib import Path

# Import media routes
from .media_routes import router as media_router

from ..core.config import settings
from ..models.schemas import (
    Segment, TranslateRequest, BatchTranslateRequest, AlignRequest,
    SRTRequest, TTSRequest, VoiceCloneRequest, DubbingRequest,
    VideoDubbingRequest, DubTracksRequest
)
from ..services import (
    transcribe_file, get_available_languages, detect_language,
    translate_text, translate_batch, get_supported_languages,
    align_segments_by_reference, segments_to_srt, generate_bilingual_srt,
    synthesize_segments, get_available_voices, clone_voice,
    extract_audio_from_video, get_video_info, process_video_for_dubbing,
    replace_audio_in_video, diarize_audio, mix_with_ducking
)
from ..utils.file_utils import (
    generate_unique_filename, save_upload_file, ensure_directory,
    get_output_path, cleanup_old_files
)
from ..utils.audio_utils import load_audio, save_audio, normalize_audio

router = APIRouter()
logger = logging.getLogger(__name__)

# Include media routes
router.include_router(media_router, prefix="", tags=["Media Processing"])

# Clean up old files on startup
cleanup_old_files(settings.UPLOAD_FOLDER)
cleanup_old_files(settings.OUTPUT_FOLDER)

@router.get("/health/tts")
async def tts_health():
    """Check TTS service health and available voices."""
    try:
        voices = get_available_voices()
        return {
            "status": "ok",
            "tts_available": True,
            "voice_count": len(voices),
            "voices": voices
        }
    except Exception as e:
        logger.error(f"TTS health check failed: {e}")
        return {
            "status": "error",
            "tts_available": False,
            "error": str(e)
        }

@router.post("/transcribe")
async def transcribe(
    audio_file: UploadFile = File(...),
    language: str = "auto"
):
    """Transcribe audio file to text."""
    try:
        # Save uploaded file
        file_path = await save_upload_file(audio_file)
        
        # Transcribe
        result = transcribe_file(file_path, language=language)
        
        return {
            "status": "success",
            "text": result["text"],
            "segments": result.get("segments", []),
            "language": result.get("language", language)
        }
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/translate")
async def translate_endpoint(request: TranslateRequest):
    """Translate text from source to target language."""
    try:
        translated = translate_text(
            request.text,
            src_lang=request.src_lang,
            tgt_lang=request.tgt_lang
        )
        return {"translation": translated}
    except Exception as e:
        logger.error(f"Translation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tts")
async def tts_endpoint(request: TTSRequest):
    """Convert text to speech."""
    try:
        output_file = request.outfile or get_output_path(f"tts_{uuid.uuid4().hex}.wav")
        
        # Synthesize speech
        result = synthesize_segments(
            segments=request.segments,
            voice_id=request.voice_id,
            language=request.language,
            speed=request.speed,
            pitch=request.pitch,
            outfile=output_file
        )
        
        return {
            "status": "success",
            "audio_file": os.path.basename(output_file),
            "duration": result.get("duration", 0)
        }
    except Exception as e:
        logger.error(f"TTS synthesis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/dub/audio")
async def dub_audio(
    audio_file: UploadFile = File(...),
    src_lang: str = "auto",
    tgt_lang: str = "en",
    voice_id: Optional[str] = None,
    background_tasks: BackgroundTasks = None
):
    """Dub audio from one language to another."""
    try:
        # Save uploaded file
        file_path = await save_upload_file(audio_file)
        output_file = get_output_path(f"dubbed_{uuid.uuid4().hex}.wav")
        
        # Run in background if requested
        if background_tasks:
            background_tasks.add_task(
                _process_dubbing,
                file_path,
                output_file,
                src_lang,
                tgt_lang,
                voice_id
            )
            return {"status": "processing", "job_id": str(uuid.uuid4())}
        
        # Process synchronously
        return await _process_dubbing(
            file_path, output_file, src_lang, tgt_lang, voice_id
        )
    except Exception as e:
        logger.error(f"Dubbing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def _process_dubbing(
    input_file: str,
    output_file: str,
    src_lang: str,
    tgt_lang: str,
    voice_id: Optional[str] = None
):
    """Process dubbing pipeline."""
    try:
        # 1. Transcribe
        transcription = transcribe_file(input_file, language=src_lang)
        
        # 2. Translate
        translated_text = translate_text(
            transcription["text"],
            src_lang=src_lang,
            tgt_lang=tgt_lang
        )
        
        # 3. Synthesize
        segments = [{"text": translated_text, "start": 0, "end": transcription.get("duration", 0)}]
        result = synthesize_segments(
            segments=segments,
            voice_id=voice_id,
            language=tgt_lang,
            outfile=output_file
        )
        
        return {
            "status": "success",
            "transcription": transcription,
            "translation": translated_text,
            "audio_file": os.path.basename(output_file),
            "duration": result.get("duration", 0)
        }
    except Exception as e:
        logger.error(f"Dubbing process failed: {e}")
        raise

# Add more endpoints as needed...
