"""
Media processing routes for handling audio and video uploads.
"""
import os
import uuid
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, status, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse

from ..core.config import settings
from ..models.schemas import (
    AudioUploadRequest, 
    VideoUploadRequest, 
    MediaExportRequest,
    DubbingRequest
)
from ..services import (
    transcribe_file,
    translate_text,
    synthesize_segments,
    extract_audio_from_video,
    replace_audio_in_video
)
from ..utils.file_utils import (
    save_media_file,
    get_media_type,
    validate_media_file,
    get_output_path
)
from ..utils.audio_utils import load_audio, save_audio
from ..utils.cleanup_utils import cleanup_after_dubbing

router = APIRouter(prefix="/media", tags=["media"])

@router.post("/upload/audio", status_code=status.HTTP_201_CREATED)
async def upload_audio(
    file: UploadFile = File(...),
    language: str = "auto"
):
    """
    Upload an audio file for processing.
    
    Supported formats: MP3, WAV, OGG, FLAC, M4A
    """
    try:
        # Save the uploaded file
        media_info = save_media_file(file, media_type='audio')
        
        return {
            "status": "success",
            "file_id": os.path.splitext(media_info['filename'])[0],
            "media_type": "audio",
            "original_name": file.filename,
            "size": media_info['size'],
            "language": language
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error processing audio file: {str(e)}"
        )

@router.post("/upload/video", status_code=status.HTTP_201_CREATED)
async def upload_video(
    file: UploadFile = File(...),
    extract_audio: bool = True,
    keep_video: bool = True,
    language: str = "auto"
):
    """
    Upload a video file for processing.
    
    Supported formats: MP4, AVI, MOV, MKV, WEBM
    """
    try:
        # Save the uploaded file
        media_info = save_media_file(file, media_type='video')
        result = {
            "status": "success",
            "file_id": os.path.splitext(media_info['filename'])[0],
            "media_type": "video",
            "original_name": file.filename,
            "size": media_info['size'],
            "language": language
        }
        
        # Extract audio if requested
        if extract_audio:
            audio_path = extract_audio_from_video(media_info['file_path'])
            result["audio_file"] = os.path.basename(audio_path)
            
            # Transcribe the audio
            transcription = transcribe_file(audio_path, language=language)
            result["transcription"] = {
                "text": transcription["text"],
                "language": transcription.get("language", language),
                "segments": transcription.get("segments", [])
            }
        
        # Remove original video if not needed
        if not keep_video:
            os.remove(media_info['file_path'])
            result["video_removed"] = True
        
        return result
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error processing video file: {str(e)}"
        )

@router.post("/dub")
async def dub_media(
    background_tasks: BackgroundTasks,
    request: DubbingRequest,
    audio_file: UploadFile = File(...),
    video_file: Optional[UploadFile] = File(None)
):
    """
    Dub media file (audio or video) to another language.
    
    Args:
        background_tasks: FastAPI background tasks
        request: Dubbing request parameters (includes keep_original flag)
        audio_file: Audio file to dub
        video_file: Optional video file (for video dubbing)
    """
    try:
        # Handle audio file
        audio_info = save_media_file(audio_file, 'audio')

        # Handle video file if provided
        video_info = None
        if video_file:
            video_info = save_media_file(video_file, 'video')

        # Generate a unique job ID
        job_id = str(uuid.uuid4())

        # Start background task
        background_tasks.add_task(
            process_dubbing_job,
            job_id=job_id,
            audio_path=audio_info['file_path'],
            video_path=video_info['file_path'] if video_info else None,
            src_lang=request.src_lang,
            tgt_lang=request.tgt_lang,
            voice_id=request.voice_id,
            preserve_timing=request.preserve_timing,
            keep_original=request.keep_original
        )

        return {
            "status": "processing",
            "job_id": job_id,
            "audio_file": audio_info['filename'],
            "video_file": video_info['filename'] if video_info else None,
            "keep_original": request.keep_original
        }

    except Exception as e:
        # Clean up any uploaded files if there was an error
        try:
            if 'audio_info' in locals() and os.path.exists(audio_info['file_path']):
                os.remove(audio_info['file_path'])
            if 'video_info' in locals() and video_info and os.path.exists(video_info['file_path']):
                os.remove(video_info['file_path'])
        except Exception as cleanup_error:
            logger.error(f"Error cleaning up after failed dubbing request: {cleanup_error}")
        
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error processing dubbing request: {str(e)}"
        )

async def process_dubbing_job(
    job_id: str,
    audio_path: str,
    src_lang: str,
    tgt_lang: str,
    voice_id: Optional[str] = None,
    video_path: Optional[str] = None,
    preserve_timing: bool = True,
    keep_original: bool = False
):
    """
    Background task to process dubbing job.
    
    Args:
        job_id: Unique job ID
        audio_path: Path to the input audio file
        src_lang: Source language code
        tgt_lang: Target language code
        voice_id: ID of the voice to use for TTS
        video_path: Optional path to the input video file
        preserve_timing: Whether to preserve the original timing
        keep_original: Whether to keep the original files after processing
    """
    output_audio = None
    output_video = None
    
    try:
        # Ensure output directory exists
        os.makedirs(os.path.dirname(get_output_path("")), exist_ok=True)
        
        # 1. Transcribe audio
        transcription = transcribe_file(audio_path, language=src_lang)

        # 2. Translate text
        translated_text = translate_text(
            transcription["text"],
            src_lang=src_lang,
            tgt_lang=tgt_lang
        )

        # 3. Generate speech
        output_audio = get_output_path(f"dubbed_{job_id}.wav")
        segments = [{
            "start": 0,
            "end": transcription.get("duration", 0),
            "text": translated_text
        }]

        tts_result = synthesize_segments(
            segments=segments,
            voice_id=voice_id,
            language=tgt_lang,
            outfile=output_audio
        )

        result = {
            "status": "completed",
            "job_id": job_id,
            "audio_file": os.path.basename(output_audio),
            "duration": tts_result.get("duration", 0),
            "transcription": {
                "original": transcription["text"],
                "translated": translated_text,
                "language": tgt_lang
            }
        }

        # 4. Process video if provided
        if video_path and os.path.exists(video_path):
            output_video = get_output_path(f"dubbed_{job_id}.mp4")
            replace_audio_in_video(video_path, output_audio, output_video)
            result["video_file"] = os.path.basename(output_video)
            
            # Add video info to result
            try:
                import cv2
                cap = cv2.VideoCapture(output_video)
                if cap.isOpened():
                    result["video_info"] = {
                        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                        "fps": cap.get(cv2.CAP_PROP_FPS),
                        "duration": cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
                    }
                    cap.release()
            except Exception as e:
                logger.warning(f"Could not get video info: {e}")

        return result

    except Exception as e:
        # Clean up any partial output files on error
        for file_path in [output_audio, output_video]:
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception as cleanup_error:
                    logger.error(f"Error cleaning up file {file_path}: {cleanup_error}")
        
        logger.error(f"Dubbing job {job_id} failed: {str(e)}", exc_info=True)
        return {
            "status": "failed",
            "job_id": job_id,
            "error": str(e)
        }
    finally:
        # Clean up temporary files, keeping only the final outputs
        if not keep_original:
            try:
                output_files = []
                if output_audio and os.path.exists(output_audio):
                    output_files.append(output_audio)
                if output_video and os.path.exists(output_video):
                    output_files.append(output_video)
                
                cleanup_after_dubbing(
                    original_file=audio_path,
                    output_file=output_video if output_video else (output_audio if output_audio else None),
                    keep_original=keep_original
                )
            except Exception as e:
                logger.error(f"Error during cleanup: {e}", exc_info=True)
