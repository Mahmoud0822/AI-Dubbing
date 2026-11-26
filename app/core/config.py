"""
Application configuration settings.
"""
import os
from pathlib import Path
from typing import Set
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Settings:
    """Application settings."""
    
    def __init__(self):
        # Base directory
        self.BASE_DIR = Path(__file__).resolve().parent.parent.parent
        
        # Application settings
        self.APP_NAME = "AI Dubbing Platform"
        self.APP_VERSION = "2.0.0"
        self.DEBUG = os.getenv("DEBUG", "false").lower() == "true"
        
        # File storage
        self.UPLOAD_FOLDER = os.path.join(self.BASE_DIR, "uploads")
        self.OUTPUT_FOLDER = os.path.join(self.BASE_DIR, "outputs")
        self.ALLOWED_EXTENSIONS = {"wav", "mp3", "mp4", "m4a", "flac", "ogg", "aac", "prproj"}
        
        # Create necessary directories
        os.makedirs(self.UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(self.OUTPUT_FOLDER, exist_ok=True)
        
        # TTS Settings
        self.USE_WINDOWS_TTS = os.getenv("USE_WINDOWS_TTS", "0").lower() in ("1", "true", "yes")
        self.PREFER_PIPER = os.getenv("PREFER_PIPER", "1").lower() in ("1", "true", "yes")
        self.PIPER_EXE = os.getenv(
            "PIPER_EXE", 
            str(self.BASE_DIR / "piper" / ("piper.exe" if os.name == "nt" else "piper"))
        )
        
        # Redis settings
        self.REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self.REDIS_ENABLED = os.getenv("REDIS_ENABLED", "false").lower() == "true"
        
        # Audio settings
        self.SAMPLE_RATE = 22050
        self.CHANNELS = 1
        
        # API settings
        self.API_PREFIX = "/api"
        self.DEFAULT_PAGE_SIZE = 20

# Create a single instance of settings to be imported by other modules
settings = Settings()
