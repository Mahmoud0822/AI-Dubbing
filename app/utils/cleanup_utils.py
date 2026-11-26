"""
Cleanup utility functions for the AI Dubbing application.
"""
import os
import shutil
from pathlib import Path
from typing import List, Dict, Optional, Set
import time
from datetime import datetime, timedelta

from ..core.config import settings


def cleanup_old_files(directory: str, max_age_days: int = 1, exclude_extensions: Optional[List[str]] = None) -> None:
    """
    Remove files older than max_age_days from the specified directory.
    
    Args:
        directory: Directory to clean up
        max_age_days: Maximum age of files to keep (in days)
        exclude_extensions: List of file extensions to exclude from deletion
    """
    if not os.path.exists(directory):
        return
        
    if exclude_extensions is None:
        exclude_extensions = []
    
    now = time.time()
    cutoff = now - (max_age_days * 86400)  # days to seconds
    
    for root, dirs, files in os.walk(directory, topdown=False):
        for name in files:
            # Skip files with excluded extensions
            if any(name.lower().endswith(ext.lower()) for ext in exclude_extensions):
                continue
                
            file_path = os.path.join(root, name)
            try:
                file_mtime = os.path.getmtime(file_path)
                if file_mtime < cutoff:
                    os.unlink(file_path)
                    print(f"Deleted old file: {file_path}")
            except Exception as e:
                print(f"Error deleting {file_path}: {e}")
        
        # Remove empty directories
        for name in dirs:
            dir_path = os.path.join(root, name)
            try:
                if not os.listdir(dir_path):  # Check if directory is empty
                    os.rmdir(dir_path)
                    print(f"Removed empty directory: {dir_path}")
            except Exception as e:
                print(f"Error removing directory {dir_path}: {e}")


def cleanup_temp_files(keep_recent: bool = True, max_age_minutes: int = 10) -> None:
    """
    Clean up temporary files from uploads and outputs directories.
    
    Args:
        keep_recent: If True, keep files modified in the last max_age_minutes
        max_age_minutes: Maximum age of files to keep (in minutes)
    """
    # Clean up uploads directory
    cleanup_old_files(
        settings.UPLOAD_FOLDER,
        max_age_days=0,  # Only clean files older than max_age_minutes
        exclude_extensions=['.mp3', '.wav', '.mp4', '.prproj']
    )
    
    # Clean up outputs directory
    cleanup_old_files(
        settings.OUTPUT_FOLDER,
        max_age_days=7,  # Keep output files for 7 days by default
        exclude_extensions=['.mp3', '.wav', '.mp4', '.srt', '.vtt', '.ass']
    )
    
    # Clean up any empty directories
    for directory in [settings.UPLOAD_FOLDER, settings.OUTPUT_FOLDER]:
        for root, dirs, files in os.walk(directory, topdown=False):
            for dir_name in dirs:
                dir_path = os.path.join(root, dir_name)
                try:
                    if not os.listdir(dir_path):  # Check if directory is empty
                        os.rmdir(dir_path)
                        print(f"Removed empty directory: {dir_path}")
                except Exception as e:
                    print(f"Error removing directory {dir_path}: {e}")
    
    # If keep_recent is True, only clean files older than max_age_minutes
    if keep_recent:
        now = time.time()
        cutoff = now - (max_age_minutes * 60)  # minutes to seconds
        
        for directory in [settings.UPLOAD_FOLDER, settings.OUTPUT_FOLDER]:
            for root, dirs, files in os.walk(directory):
                for file in files:
                    file_path = os.path.join(root, file)
                    try:
                        file_mtime = os.path.getmtime(file_path)
                        if file_mtime < cutoff:
                            os.remove(file_path)
                            print(f"Removed old file: {file_path}")
                    except Exception as e:
                        print(f"Error processing file {file_path}: {e}")


def organize_uploads() -> None:
    """
    Organize the uploads directory by moving files to appropriate subdirectories
    and cleaning up old files.
    """
    # Create necessary subdirectories if they don't exist
    subdirs = ["audios", "videos", "projects", "exports", "temp"]
    for subdir in subdirs:
        os.makedirs(os.path.join(settings.UPLOAD_FOLDER, subdir), exist_ok=True)
    
    # Move files to appropriate subdirectories based on extension
    for filename in os.listdir(settings.UPLOAD_FOLDER):
        file_path = os.path.join(settings.UPLOAD_FOLDER, filename)
        
        # Skip if it's a directory
        if os.path.isdir(file_path):
            continue
            
        # Get file extension
        _, ext = os.path.splitext(filename.lower())
        
        # Determine target directory based on file extension
        target_dir = None
        if ext in ['.mp3', '.wav', '.ogg', '.flac', '.m4a', '.aac']:
            target_dir = os.path.join(settings.UPLOAD_FOLDER, "audios")
        elif ext in ['.mp4', '.avi', '.mov', '.mkv', '.webm']:
            target_dir = os.path.join(settings.UPLOAD_FOLDER, "videos")
        elif ext in ['.prproj', '.aep', '.ppj']:
            target_dir = os.path.join(settings.UPLOAD_FOLDER, "projects")
        elif ext in ['.mp3', '.wav', '.srt', '.vtt', '.ass']:
            target_dir = os.path.join(settings.UPLOAD_FOLDER, "exports")
        else:
            target_dir = os.path.join(settings.UPLOAD_FOLDER, "temp")
        
        # Move the file to the target directory
        try:
            if not os.path.exists(target_dir):
                os.makedirs(target_dir, exist_ok=True)
                
            target_path = os.path.join(target_dir, filename)
            
            # If file already exists in target, append a number to the filename
            counter = 1
            while os.path.exists(target_path):
                name, ext = os.path.splitext(filename)
                target_path = os.path.join(target_dir, f"{name}_{counter}{ext}")
                counter += 1
                
            shutil.move(file_path, target_path)
            print(f"Moved {filename} to {target_dir}")
            
        except Exception as e:
            print(f"Error moving file {filename}: {e}")
    
    # Clean up any empty directories (except the main ones we created)
    for root, dirs, _ in os.walk(settings.UPLOAD_FOLDER, topdown=False):
        for dir_name in dirs:
            dir_path = os.path.join(root, dir_name)
            try:
                # Only remove directories that are empty and not in our main subdirs list
                if not os.listdir(dir_path) and dir_name not in subdirs:
                    os.rmdir(dir_path)
                    print(f"Removed empty directory: {dir_path}")
            except Exception as e:
                print(f"Error removing directory {dir_path}: {e}")


def cleanup_after_dubbing(original_file: str, output_file: str, keep_original: bool = True) -> None:
    """
    Clean up temporary files after dubbing process is complete.
    
    Args:
        original_file: Path to the original input file
        output_file: Path to the final output file
        keep_original: If True, keep the original file
    """
    # Get the directory of the output file
    output_dir = os.path.dirname(output_file) if output_file else None
    
    if not keep_original and os.path.exists(original_file):
        try:
            # Only remove if the file is in the uploads directory
            if original_file.startswith(settings.UPLOAD_FOLDER):
                os.remove(original_file)
                print(f"Removed original file: {original_file}")
        except Exception as e:
            print(f"Error removing original file {original_file}: {e}")
    
    # Clean up temporary files in the output directory
    if output_dir and os.path.exists(output_dir):
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                # Skip the final output file and subtitle files
                if (output_file and file == os.path.basename(output_file)) or file.endswith(('.srt', '.vtt', '.ass')):
                    continue
                    
                file_path = os.path.join(root, file)
                try:
                    # Only remove files in the output directory
                    if file_path.startswith(settings.OUTPUT_FOLDER):
                        os.remove(file_path)
                        print(f"Removed temporary file: {file_path}")
                except Exception as e:
                    print(f"Error removing temporary file {file_path}: {e}")
    
    print("Cleanup complete.")


def schedule_cleanup() -> None:
    """Schedule periodic cleanup of temporary files."""
    import threading
    
    def _run_cleanup():
        while True:
            try:
                # Ensure directories exist
                os.makedirs(settings.UPLOAD_FOLDER, exist_ok=True)
                os.makedirs(settings.OUTPUT_FOLDER, exist_ok=True)
                
                # Run cleanup every hour
                organize_uploads()
                cleanup_temp_files(keep_recent=True, max_age_minutes=60)
                time.sleep(3600)  # Sleep for 1 hour
            except Exception as e:
                print(f"Error in scheduled cleanup: {e}")
                time.sleep(300)  # Sleep for 5 minutes on error
    
    # Start the cleanup thread
    cleanup_thread = threading.Thread(target=_run_cleanup, daemon=True)
    cleanup_thread.start()
    print(f"Scheduled cleanup started. Monitoring {settings.UPLOAD_FOLDER} and {settings.OUTPUT_FOLDER}")


if __name__ == "__main__":
    # Run organization and cleanup when executed directly
    print(f"Organizing uploads directory: {settings.UPLOAD_FOLDER}")
    organize_uploads()
    print(f"Cleaning up temporary files in: {settings.OUTPUT_FOLDER}")
    cleanup_temp_files()
    print("Done.")
