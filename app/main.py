"""
Main FastAPI application for the AI Dubbing Platform.
"""
# Fix for OpenMP conflict - must be before other imports
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import logging
import sys
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, Request, status, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union
from pathlib import Path

# Import models
from app.models.schemas import TranslateRequest, BatchTranslateRequest, AlignRequest, SRTRequest, TTSRequest
import os
import sys
import logging
import json
import uuid
import time
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta
import asyncio
from concurrent.futures import ThreadPoolExecutor
import zipfile
import io
import mimetypes

# Import cleanup utilities
from app.utils.cleanup_utils import schedule_cleanup

# Import schemas
from app.models.schemas import DubTracksRequest, Segment

from .core.config import settings
from .api import api_router

# Configure logging before other imports
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('app.log')
    ]
)

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('app.log')
    ]
)

logger = logging.getLogger(__name__)

def create_application() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        description="AI-powered dubbing and voice synthesis platform",
        version=settings.APP_VERSION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    
    # Set up CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include API routes
    app.include_router(api_router, prefix="/api")
    
    # Mount static files
    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    
    # Register exception handlers
    register_exception_handlers(app)
    
    return app


def register_exception_handlers(app: FastAPI) -> None:
    """Register exception handlers for the application."""
    
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
    
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": exc.errors()},
        )
    
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )


# Create the FastAPI application
app = create_application()

# Global exception handler for unhandled exceptions
def handle_exception(exc_type, exc_value, exc_traceback):
    """Global exception handler for unhandled exceptions."""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))

sys.excepthook = handle_exception

# Resolve project paths relative to this file
BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"

# Log key runtime environment for diagnostics
logger.info(
    "Startup config: WHISPER_DEVICE=%s, VAD_FILTER=%s, CT2_FORCE_CPU=%s, CUDA_VISIBLE_DEVICES=%s",
    os.getenv("WHISPER_DEVICE"), os.getenv("VAD_FILTER"), os.getenv("CT2_FORCE_CPU"), os.getenv("CUDA_VISIBLE_DEVICES")
)

# Mount static files (serve app/static)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Redis job store (optional)
from functools import wraps
import json

# In-memory fallback stores
JOBS: Dict[str, Dict[str, Any]] = {}
RESULTS: Dict[str, Any] = {}
JOBS_LOCK = Lock()

# Try importing redis; if unavailable, use in-memory only
try:
    import redis  # type: ignore
    RedisConnectionError = redis.ConnectionError
    _redis_imported = True
except ImportError:
    _redis_imported = False
    logger.warning("Redis not available, using in-memory storage")

# Add exception handlers
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle global exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred"}
    )

# Health check endpoint
@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "service": "AI Dubbing API",
        "environment": "development" if settings.DEBUG else "production"
    }

@app.on_event("startup")
async def startup_event():
    """Run application startup tasks."""
    logger.info("Starting AI Dubbing Platform...")
    
    # Create necessary directories
    directories = [
        settings.UPLOAD_FOLDER,
        settings.OUTPUT_FOLDER,
        os.path.join(settings.UPLOAD_FOLDER, "audios"),
        os.path.join(settings.UPLOAD_FOLDER, "videos"),
        os.path.join(settings.UPLOAD_FOLDER, "projects"),
        os.path.join(settings.UPLOAD_FOLDER, "exports"),
        os.path.join(settings.UPLOAD_FOLDER, "temp"),
        os.path.join(settings.OUTPUT_FOLDER, "audios"),
        os.path.join(settings.OUTPUT_FOLDER, "videos"),
        os.path.join(settings.OUTPUT_FOLDER, "subtitles"),
        os.path.join(settings.OUTPUT_FOLDER, "temp")
    ]
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        logger.info(f"Ensured directory exists: {directory}")
    
    # Initialize cleanup scheduler
    try:
        from app.utils.cleanup_utils import schedule_cleanup
        schedule_cleanup()
        logger.info("Scheduled cleanup initialized")
    except Exception as e:
        logger.error(f"Failed to initialize cleanup scheduler: {e}")
    
    logger.info("AI Dubbing Platform startup complete")


@app.on_event("shutdown")
async def shutdown_event():
    """Run application shutdown tasks."""
    logger.info("Shutting down AI Dubbing Platform...")
    # Add any cleanup tasks here


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint that redirects to API documentation."""
    return {
        "message": "AI Dubbing Platform API",
        "version": settings.APP_VERSION,
        "docs": "/api/docs",
        "status": "running"
    }

# Data models - Imported from app.models.schemas
# All request/response models are now imported from app.models.schemas

# Utility functions
def ensure_upload_dir():
    """Ensure upload directory exists"""
    os.makedirs("uploads", exist_ok=True)
    os.makedirs("outputs", exist_ok=True)

def generate_unique_filename(original_name: str, extension: str = None) -> str:
    """Generate unique filename for uploads"""
    if not extension:
        extension = Path(original_name).suffix
    unique_id = str(uuid.uuid4())[:8]
    return f"uploads/{unique_id}{extension}"

# Root endpoint - serve the web interface
@app.get("/", response_class=HTMLResponse)
def read_root():
    index_path = STATIC_DIR / "index.html"
    with open(index_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

# File download endpoint (serve generated outputs securely)
@app.get("/download/{filepath:path}")
def download_file(filepath: str):
    try:
        base = Path(".").resolve()
        candidate = (base / filepath).resolve()
        logger.info(f"[Download] Request for '{filepath}' -> candidate='{candidate}'")

        # Allow only files under outputs/ or uploads/
        allowed_roots = [
            (base / "outputs").resolve(),
            (base / "uploads").resolve(),
        ]

        def is_allowed(p: Path) -> bool:
            return any(root == p or root in p.parents for root in allowed_roots)

        # If provided path is not allowed or doesn't exist, try outputs/<name>
        if not candidate.exists() or not is_allowed(candidate):
            fallback = (base / "outputs" / Path(filepath).name).resolve()
            logger.warning(f"[Download] Candidate invalid/missing. Trying fallback='{fallback}'")
            if fallback.exists() and is_allowed(fallback):
                candidate = fallback
            else:
                logger.error(f"[Download] File not found. candidate_exists={candidate.exists()} allowed={is_allowed(candidate)} fallback_exists={fallback.exists()} allowed_fb={is_allowed(fallback)}")
                raise HTTPException(status_code=404, detail="File not found")

        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="File not found")

        # Explicit media type mapping to ensure correct Content-Type
        import mimetypes
        mt, _ = mimetypes.guess_type(str(candidate))
        # Normalize WAV content type
        if (candidate.suffix.lower() == ".wav"):
            mt = "audio/wav"
        # Fallback
        if not mt:
            mt = "application/octet-stream"

        # Prefer inline for media so <audio> can play it
        headers = {"Content-Disposition": f"inline; filename=\"{candidate.name}\""}
        logger.info(f"[Download] Serving file='{candidate}' ct='{mt}' size={candidate.stat().st_size}")
        return FileResponse(str(candidate), media_type=mt, headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to download file: {str(e)}")

# Safer file download by filename only to avoid proxy/WAF path rewriting
@app.get("/api/download")
def api_download(name: str):
    """Serve a file by plain filename from outputs/ or uploads/ via query param.

    This avoids nested path segments in the URL that some proxies/WAFs rewrite.
    """
    try:
        base = Path(".").resolve()
        # Only allow filename, no directories
        safe_name = Path(name).name
        candidate = (base / "outputs" / safe_name).resolve()
        logger.info(f"[ApiDownload] name='{name}' -> candidate='{candidate}'")

        # Fallback to uploads if not found in outputs
        if not candidate.exists():
            alt = (base / "uploads" / safe_name).resolve()
            logger.warning(f"[ApiDownload] outputs miss. Trying uploads='{alt}'")
            if alt.exists():
                candidate = alt
            else:
                raise HTTPException(status_code=404, detail="File not found")

        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="File not found")

        import mimetypes
        mt, _ = mimetypes.guess_type(str(candidate))
        if (candidate.suffix.lower() == ".wav"):
            mt = "audio/wav"
        if not mt:
            mt = "application/octet-stream"

        headers = {"Content-Disposition": f"inline; filename=\"{candidate.name}\""}
        logger.info(f"[ApiDownload] Serving file='{candidate}' ct='{mt}' size={candidate.stat().st_size}")
        return FileResponse(str(candidate), media_type=mt, headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to download file: {str(e)}")

# API status endpoint
@app.get("/api/status")
def api_status():
    return {
        "message": "AI Dubbing Platform - ElevenLabs Alternative",
        "version": "2.0.0",
        "status": "active",
        "endpoints": {
            "transcription": "/transcribe",
            "translation": "/translate", 
            "voice_synthesis": "/synthesize",
            "voice_cloning": "/clone-voice",
            "video_dubbing": "/dub",
            "documentation": "/docs"
        }
    }

# TTS health endpoint
@app.get("/health/tts")
def tts_health():
    """Report availability of local TTS providers (XTTS, Piper) and voice cloning."""
    try:
        svc = tts_service
        # Piper per-language availability
        piper_info = {
            "exe": getattr(svc, "piper_exe", None),
            "default_model": getattr(svc, "piper_model", None),
            "prefer": bool(getattr(svc, "prefer_piper", False)),
            "available_default": bool(svc._piper_available() if hasattr(svc, "_piper_available") else False),
            "models": {}
        }
        # Check EN/AR if mapping exists
        try:
            model_map = getattr(svc, "piper_model_map", {}) or {}
            for lang in ["en", "ar"]:
                model_path = model_map.get(lang)
                exists = False
                if model_path:
                    try:
                        exists = Path(model_path).exists()
                    except Exception:
                        exists = False
                piper_info["models"][lang] = {
                    "model": model_path,
                    "exists": exists,
                    "usable": bool(svc._piper_available(model_path)) if model_path else False,
                }
        except Exception:
            pass

        return {
            "local_tts": {
                "xtts_available": bool(svc.tts_model is not None),
                "device": getattr(svc, "device", "cpu"),
            },
            "piper": piper_info,
            "voice_cloning": {
                "available": bool(svc.voice_encoder is not None),
            },
            "voices": [v.__dict__ for v in svc.get_voices()],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get TTS health: {str(e)}")

# Health and info endpoints
@app.post("/api/diarize", response_model=List[Dict[str, Any]])
async def diarize_speakers(
    audio_file: UploadFile = File(...),
    num_speakers: Optional[int] = None,
    min_speakers: Optional[int] = None,
    max_speakers: Optional[int] = None
):
    """
    Perform speaker diarization on an audio file.
    Returns a list of segments with speaker IDs and timestamps.
    """
    try:
        # Save uploaded file to temp location
        temp_dir = Path("temp")
        temp_dir.mkdir(exist_ok=True)
        
        # Generate unique filename
        file_ext = Path(audio_file.filename).suffix if audio_file.filename else ".wav"
        temp_audio_path = temp_dir / f"diarize_{uuid.uuid4()}{file_ext}"
        
        # Save uploaded file
        with open(temp_audio_path, "wb") as f:
            content = await audio_file.read()
            f.write(content)
        
        # Perform diarization
        diarization_segments = diarize_audio(str(temp_audio_path), num_speakers=num_speakers)
        
        # Convert to dict for JSON serialization
        result = [
            {
                "start": seg.start,
                "end": seg.end,
                "speaker": seg.speaker,
                "text": getattr(seg, 'text', '')
            }
            for seg in diarization_segments
        ]
        
        # Clean up
        try:
            temp_audio_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete temp file {temp_audio_path}: {e}")
        
        return result
        
    except Exception as e:
        logger.error(f"Speaker diarization failed: {e}")
        raise HTTPException(status_code=500, detail=f"Speaker diarization failed: {str(e)}")

# Transcription with diarization
@app.post("/api/transcribe-with-speakers", response_model=Dict[str, Any])
async def transcribe_with_speakers(
    audio_file: UploadFile = File(...),
    language: str = "auto",
    diarize: bool = True
):
    """
    Transcribe audio with speaker diarization.
    Returns both the transcription and speaker information.
    """
    try:
        # Save uploaded file to temp location
        temp_dir = Path("temp")
        temp_dir.mkdir(exist_ok=True)
        
        # Generate unique filename
        file_ext = Path(audio_file.filename).suffix if audio_file.filename else ".wav"
        temp_audio_path = temp_dir / f"transcribe_{uuid.uuid4()}{file_ext}"
        
        # Save uploaded file
        with open(temp_audio_path, "wb") as f:
            content = await audio_file.read()
            f.write(content)
        
        # Transcribe with speaker diarization
        segments = transcription_service.transcribe(
            str(temp_audio_path),
            language=language,
            diarize=diarize
        )
        
        # Convert segments to dict for JSON serialization
        result_segments = [
            {
                "start": seg.start,
                "end": seg.end,
                "text": seg.text,
                "speaker": seg.speaker,
                "confidence": seg.confidence,
                "language": seg.language,
                "words": [
                    {
                        "word": w.get('word', ''),
                        "start": w.get('start', 0),
                        "end": w.get('end', 0),
                        "confidence": w.get('confidence')
                    }
                    for w in getattr(seg, 'words', [])
                ]
            }
            for seg in segments
        ]
        
        # Get unique speakers
        speakers = list({seg.speaker for seg in segments if seg.speaker})
        
        # Clean up
        try:
            temp_audio_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete temp file {temp_audio_path}: {e}")
        
        return {
            "segments": result_segments,
            "speakers": speakers,
            "language": segments[0].language if segments else language,
            "duration": max([s.end for s in segments], default=0)
        }
        
    except Exception as e:
        logger.error(f"Transcription with diarization failed: {e}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

# Audio endpoints
@app.get("/health")
def health():
    return {"status": "ok", "services": ["transcription", "translation", "tts", "alignment", "srt"]}

@app.get("/info")
def info():
    return {
        "supported_languages": get_supported_languages(),
        "available_voices": [v.__dict__ for v in get_available_voices()],
        "transcription_models": ["whisper", "faster-whisper"],
        "translation_models": ["Helsinki-NLP/opus-mt"],
        "tts_models": ["XTTS-v2", "Coqui-TTS", "Tacotron2"],
        "video_formats": [".mp4", ".avi", ".mov", ".mkv", ".webm"],
        "voice_cloning": "Real-time voice cloning with Resemblyzer"
    }

# Transcription endpoints
@app.post("/stt")
async def stt(file: UploadFile = File(...), language: str = "auto"):
    """Direct audio uploads are disabled."""
    raise HTTPException(status_code=410, detail="Direct audio uploads are currently disabled.")

@app.get("/languages")
def get_languages():
    """Get supported languages for transcription"""
    return {"languages": get_available_languages()}

# Translation endpoints
@app.post("/translate")
def translate(req: TranslateRequest):
    """Translate single text"""
    try:
        translated = translate_text(req.text, src=req.src_lang, tgt=req.tgt_lang)
        return {
            "original": req.text,
            "translated": translated,
            "source_language": req.src_lang,
            "target_language": req.tgt_lang
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Translation failed: {str(e)}")

@app.post("/translate/batch")
def translate_batch_endpoint(req: BatchTranslateRequest):
    """Translate multiple texts efficiently"""
    try:
        translated = translate_batch(req.texts, src=req.src_lang, tgt=req.tgt_lang)
        return {
            "originals": req.texts,
            "translated": translated,
            "source_language": req.src_lang,
            "target_language": req.tgt_lang
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Batch translation failed: {str(e)}")

# Alignment endpoints
@app.post("/align")
def align(req: AlignRequest):
    """Align translated text with reference segments"""
    try:
        aligned = align_segments_by_reference(
            reference=req.reference_segments,
            translated_texts=req.translated_texts,
            max_stretch=req.max_stretch
        )
        
        # Validate alignment
        is_valid, issues = validate_alignment(aligned)
        
        return {
            "segments": [s.__dict__ for s in aligned],
            "validation": {
                "is_valid": is_valid,
                "issues": issues
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Alignment failed: {str(e)}")

# Subtitle generation endpoints
@app.post("/srt")
def srt(req: SRTRequest):
    """Generate subtitles in various formats"""
    try:
        srt_text = segments_to_srt(
            req.segments,
            output_format=req.output_format,
            language=req.language,
            include_speaker=req.include_speaker
        )
        
        return {
            "format": req.output_format,
            "language": req.language,
            "content": srt_text,
            "segment_count": len(req.segments)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Subtitle generation failed: {str(e)}")

@app.post("/srt/bilingual")
def bilingual_srt(req: SRTRequest, secondary_lang: str = "ar"):
    """Generate bilingual subtitles"""
    try:
        srt_text = generate_bilingual_srt(
            req.segments,
            primary_lang=req.language,
            secondary_lang=secondary_lang
        )
        
        return {
            "format": "bilingual_srt",
            "primary_language": req.language,
            "secondary_language": secondary_lang,
            "content": srt_text,
            "segment_count": len(req.segments)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bilingual subtitle generation failed: {str(e)}")

# TTS endpoints
@app.post("/tts")
def tts(req: TTSRequest):
    """Text-to-Speech synthesis. Returns JSON with the generated audio path for inline preview."""
    try:
        # Generate output filename if not provided
        if not req.outfile:
            req.outfile = f"outputs/tts_{uuid.uuid4().hex[:8]}.wav"

        path = synthesize_segments(
            req.segments,
            voice_id=req.voice_id,
            language=req.language,
            speed=req.speed,
            pitch=req.pitch,
            outfile=req.outfile
        )

        # Ensure file exists
        audio_path = Path(path)
        if not audio_path.exists() or not audio_path.is_file():
            raise HTTPException(status_code=500, detail="TTS output file not found")

        # Return JSON pointing to the generated file so frontend can play via /api/download
        return JSONResponse({"outfile": str(audio_path)})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS synthesis failed: {str(e)}")

@app.get("/voices")
def get_voices(language: Optional[str] = None):
    """Get available voices"""
    voices = get_available_voices(language)
    return {"voices": [v.__dict__ for v in voices]}

@app.post("/voices/clone")
async def clone_voice_endpoint(voice_name: str, audio_file: UploadFile = File(...)):
    """Clone a voice from audio sample"""
    try:
        ensure_upload_dir()
        
        # Save audio file
        upload_path = generate_unique_filename(audio_file.filename)
        import time
        t0 = time.time()
        total = 0
        CHUNK = 1024 * 1024
        with open(upload_path, "wb") as f:
            while True:
                chunk = await audio_file.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                total += len(chunk)
                if (total // (32 * 1024 * 1024)) != ((total - len(chunk)) // (32 * 1024 * 1024)):
                    logger.info(f"[CloneVoice] ... uploaded {total/1e6:.1f} MB so far")
        logger.info(f"[CloneVoice] Saved {total/1e6:.2f} MB in {time.time()-t0:.2f}s -> {upload_path}")
        
        # Clone voice
        voice_id = clone_voice(upload_path, voice_name)
        
        return {
            "voice_id": voice_id,
            "voice_name": voice_name,
            "status": "cloned",
            "audio_sample": upload_path
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Voice cloning failed: {str(e)}")

# Audio dubbing workflow endpoint
@app.post("/dub/audio")
async def audio_dubbing(audio_file: UploadFile = File(...), 
                       src_lang: str = "auto", tgt_lang: str = "en",
                       voice_id: Optional[str] = None, preserve_timing: bool = True):
    """Direct audio uploads are disabled."""
    raise HTTPException(status_code=410, detail="Direct audio uploads are currently disabled.")

# Video processing endpoints
@app.post("/video/info")
async def video_info(video_file: UploadFile = File(...)):
    """Direct video uploads are currently disabled."""
    raise HTTPException(status_code=410, detail="Direct video uploads are currently disabled.")

@app.post("/video/extract-audio")
async def extract_video_audio(video_file: UploadFile = File(...)):
    """Direct video uploads are currently disabled."""
    raise HTTPException(status_code=410, detail="Direct video uploads are currently disabled.")

@app.post("/dub/video")
async def video_dubbing(video_file: UploadFile = File(...),
                       src_lang: str = "auto", tgt_lang: str = "en",
                       voice_id: Optional[str] = None, preserve_timing: bool = True,
                       add_subtitles: bool = True, preserve_original_audio: bool = True):
    """Direct video uploads are disabled."""
    raise HTTPException(status_code=410, detail="Deprecated: direct video uploads disabled. Use /upload/premiere (.prproj)")

@app.post("/dub/video/async")
async def video_dubbing_async(video_file: UploadFile = File(...),
                       src_lang: str = "auto", tgt_lang: str = "en",
                       voice_id: Optional[str] = None, preserve_timing: bool = True,
                       add_subtitles: bool = True, preserve_original_audio: bool = True):
    """Direct video uploads are disabled."""
    raise HTTPException(status_code=410, detail="Deprecated: direct video uploads disabled. Use /upload/premiere (.prproj)")

@app.get("/api/jobs/{job_id}")
async def get_job_status_endpoint(job_id: str):
    """Get the status of a background job by ID."""
    job = get_job_status(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

# Aliases used by the frontend polling logic
@app.get("/progress/{job_id}")
def progress(job_id: str):
    """Return job status for polling (alias to /api/jobs/{job_id})."""
    job = get_job_status(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.get("/result/{job_id}")
def result(job_id: str):
    """Return final result JSON when job is completed."""
    job = get_job_status(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Result not ready")
    res = job.get("result")
    # result may be stored as a JSON string or a dict
    if isinstance(res, str):
        try:
            return json.loads(res)
        except json.JSONDecodeError:
            # If it's plain text, wrap it
            return {"result": res}
    return res

# File download endpoints


# Background processing
@app.post("/process/background")
async def background_processing(audio_file: UploadFile = File(...)):
    """
    Start background processing for large files.
    
    Args:
        audio_file: The audio file to process in the background.
        
    Returns:
        dict: A dictionary containing the processing status and job ID.
    """
    # This would implement background job processing
    # For now, return immediate response
    return {"status": "processing", "job_id": str(uuid.uuid4())}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)