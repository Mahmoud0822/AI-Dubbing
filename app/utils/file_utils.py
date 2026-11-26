"""
File utility functions for the AI Dubbing application.
"""
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional, Union, Set
from fastapi import UploadFile

# Import settings
from ..core import settings

# Initialize settings
UPLOAD_FOLDER: str = settings.UPLOAD_FOLDER
OUTPUT_FOLDER: str = settings.OUTPUT_FOLDER
ALLOWED_EXTENSIONS: Set[str] = settings.ALLOWED_EXTENSIONS


def get_extension(filename: str) -> str:
    """Get the file extension from a filename."""
    return Path(filename).suffix.lower()


def is_allowed_file(filename: str) -> bool:
    """Check if the file has an allowed extension."""
    return get_extension(filename).lstrip('.') in ALLOWED_EXTENSIONS


def generate_unique_filename(original_name: str, prefix: str = "") -> str:
    """Generate a unique filename with the same extension as the original."""
    ext = get_extension(original_name)
    unique_id = str(uuid.uuid4().hex)
    return f"{prefix}{unique_id}{ext}"


async def save_upload_file(upload_file: UploadFile, destination: Optional[str] = None) -> str:
    """Save an uploaded file to the specified destination."""
    if destination is None:
        destination = UPLOAD_FOLDER
    
    filename = generate_unique_filename(upload_file.filename)
    file_path = os.path.join(destination, filename)
    
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)
    
    return file_path


def ensure_directory(path: Union[str, Path]) -> None:
    """Ensure that a directory exists."""
    path = Path(path)
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)


def cleanup_old_files(directory: str, max_age_days: int = 7) -> None:
    """Remove files older than max_age_days from the specified directory."""
    import time
    from datetime import datetime, timedelta
    
    now = time.time()
    cutoff = now - (max_age_days * 86400)  # days to seconds
    
    for filename in os.listdir(directory):
        file_path = os.path.join(directory, filename)
        try:
            if os.path.isfile(file_path) and os.path.getmtime(file_path) < cutoff:
                os.unlink(file_path)
        except Exception as e:
            print(f"Error deleting {file_path}: {e}")


def get_output_path(filename: str) -> str:
    """Get a path in the output directory."""
    return os.path.join(OUTPUT_FOLDER, filename)


def get_media_type(filename: str) -> str:
    """Get the media type based on file extension."""
    ext = os.path.splitext(filename)[1].lower()
    if ext in ['.mp3', '.wav', '.ogg', '.flac', '.m4a']:
        return 'audio'
    elif ext in ['.mp4', '.avi', '.mov', '.mkv', '.webm']:
        return 'video'
    return 'unknown'


def validate_media_file(file: UploadFile) -> bool:
    """Validate if the uploaded file is a supported media file."""
    allowed_audio = ['.mp3', '.wav', '.ogg', '.flac', '.m4a']
    allowed_video = ['.mp4', '.avi', '.mov', '.mkv', '.webm']
    
    file_ext = os.path.splitext(file.filename)[1].lower()
    return file_ext in (allowed_audio + allowed_video)


def save_media_file(upload_file: UploadFile, media_type: str = None) -> dict:
    """
    Save an uploaded media file with proper validation.
    
    Args:
        upload_file: The uploaded file
        media_type: Optional media type ('audio' or 'video'), auto-detected if None
        
    Returns:
        dict: {
            'file_path': str,
            'media_type': str,
            'filename': str,
            'size': int
        }
    """
    if not validate_media_file(upload_file):
        raise ValueError("Unsupported file format")
    
    if media_type is None:
        media_type = get_media_type(upload_file.filename)
    
    # Create appropriate subdirectory
    media_dir = os.path.join(UPLOAD_FOLDER, media_type + 's')  # 'audios' or 'videos'
    os.makedirs(media_dir, exist_ok=True)
    
    # Generate unique filename
    file_ext = os.path.splitext(upload_file.filename)[1].lower()
    filename = f"{uuid.uuid4().hex}{file_ext}"
    file_path = os.path.join(media_dir, filename)
    
    # Save the file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)
    
    # Get file size
    file_size = os.path.getsize(file_path)
    
    return {
        'file_path': file_path,
        'media_type': media_type,
        'filename': filename,
        'size': file_size
    }
