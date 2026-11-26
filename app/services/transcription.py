from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Dict, Any
import os
import torch
import numpy as np
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Prefer faster-whisper if available for speed
try:
    from faster_whisper import WhisperModel
    USE_FASTER = True
except ImportError:
    USE_FASTER = False
    try:
        import whisper
    except ImportError:
        whisper = None

# Import diarization module
from .diarization import diarize_audio, SpeakerSegment, assign_speakers

@dataclass
class Segment:
    start: float
    end: float
    text: str
    confidence: float = 0.0
    language: str = "unknown"
    speaker: Optional[str] = None
    words: List[Dict[str, Any]] = field(default_factory=list)

class TranscriptionService:
    def __init__(self, model_size: str = "base", device: str = "auto"):
        # Allow overrides from environment
        env_model = os.getenv('WHISPER_MODEL_SIZE')
        env_device = os.getenv('WHISPER_DEVICE')
        self.model_size = env_model or model_size
        # Determine device with safe defaults
        requested_device = (env_device or device or "auto").lower()
        ct2_force_cpu = str(os.getenv('CT2_FORCE_CPU', '0')).lower() in ('1', 'true', 'yes')
        if ct2_force_cpu:
            self.device = "cpu"
            # Ensure ctranslate2 respects CPU
            os.environ['CT2_FORCE_CPU'] = '1'
        else:
            if requested_device == "cuda":
                self.device = "cuda" if torch.cuda.is_available() else "cpu"
            elif requested_device == "cpu":
                self.device = "cpu"
            else:  # auto
                # Prefer CPU unless CUDA is clearly available to avoid cuDNN DLL issues
                self.device = "cuda" if torch.cuda.is_available() and not ct2_force_cpu else "cpu"
                if self.device == "cpu":
                    os.environ['CT2_FORCE_CPU'] = '1'
        # Configurable VAD
        self.vad_filter = str(os.getenv('VAD_FILTER', '1')).lower() in ('1', 'true', 'yes')
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Load the appropriate Whisper model"""
        if USE_FASTER:
            # Use faster-whisper for better performance
            self.model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type="float16" if self.device == "cuda" else "float32"
            )
        elif whisper:
            # Use OpenAI's whisper
            self.model = whisper.load_model(self.model_size)
        else:
            raise ImportError("Neither faster-whisper nor whisper is available. Please install one of them.")
    
    def transcribe(self, audio_path: str, language: str = "auto", diarize: bool = True) -> List[Segment]:
        """
        Transcribe audio file and return segments with timing and speaker information
        
        Args:
            audio_path: Path to the audio file
            language: Language code or 'auto' for auto-detection
            diarize: Whether to perform speaker diarization
            
        Returns:
            List of Segment objects with transcription and speaker information
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        # Get transcription segments
        if USE_FASTER:
            segments = self._transcribe_faster_whisper(audio_path, language)
        elif whisper:
            segments = self._transcribe_openai_whisper(audio_path, language)
        else:
            raise RuntimeError("No Whisper implementation available")
        
        # Perform speaker diarization if requested and available
        if diarize:
            try:
                # Convert segments to dict format for speaker assignment
                segment_dicts = [{
                    'start': seg.start,
                    'end': seg.end,
                    'text': seg.text,
                    'confidence': getattr(seg, 'confidence', 0.0)
                } for seg in segments]
                
                # Assign speakers to segments
                segment_dicts = assign_speakers(segment_dicts, audio_path)
                
                # Update segments with speaker information
                for seg, seg_dict in zip(segments, segment_dicts):
                    seg.speaker = seg_dict.get('speaker')
                    
                logger.info(f"Assigned speakers to {len(segments)} segments")
                
            except Exception as e:
                logger.error(f"Speaker diarization failed: {e}")
        
        return segments
    
    def _transcribe_faster_whisper(self, audio_path: str, language: str) -> List[Segment]:
        """Transcribe using faster-whisper"""
        # Enable word-level timestamps for better alignment
        segments, info = self.model.transcribe(
            audio_path,
            language=language if language != "auto" else None,
            beam_size=5,
            vad_filter=self.vad_filter,
            word_timestamps=True
        )
        
        result = []
        for segment in segments:
            # Convert word timestamps to list of dicts
            words = []
            if hasattr(segment, 'words') and segment.words:
                for word in segment.words:
                    words.append({
                        'word': word.word,
                        'start': word.start,
                        'end': word.end,
                        'confidence': word.probability
                    })
            
            # Create segment with word timestamps
            seg = Segment(
                start=segment.start,
                end=segment.end,
                text=segment.text.strip(),
                confidence=segment.avg_logprob,
                language=info.language,
                words=words
            )
            result.append(seg)
        
        return result
    
    def _transcribe_openai_whisper(self, audio_path: str, language: str) -> List[Segment]:
        """Transcribe using OpenAI's whisper"""
        result = self.model.transcribe(
            audio_path,
            language=language if language != "auto" else None,
            fp16=torch.cuda.is_available(),
            word_timestamps=True
        )
        
        segments = []
        for segment in result['segments']:
            # Convert word timestamps to list of dicts
            words = []
            if 'words' in segment:
                for word in segment['words']:
                    words.append({
                        'word': word['word'],
                        'start': word['start'],
                        'end': word['end'],
                        'confidence': word.get('probability')
                    })
            
            # Create segment with word timestamps
            seg = Segment(
                start=segment['start'],
                end=segment['end'],
                text=segment['text'].strip(),
                confidence=segment.get('avg_logprob'),
                language=result.get('language', 'unknown'),
                words=words
            )
            segments.append(seg)
        
        return segments
        return result_segments, full_text
    
    def get_available_languages(self) -> List[str]:
        """Get list of supported languages"""
        return [
            "en", "zh", "de", "es", "ru", "ko", "fr", "ja", "pt", "tr", 
            "pl", "ca", "nl", "ar", "sv", "it", "id", "hi", "fi", "vi",
            "he", "uk", "el", "ms", "cs", "ro", "da", "hu", "ta", "no",
            "th", "ur", "hr", "bg", "lt", "la", "mi", "ml", "cy", "sk",
            "te", "fa", "lv", "bn", "sr", "az", "sl", "kn", "et", "mk",
            "br", "eu", "is", "hy", "ne", "mn", "bs", "kk", "sq", "sw",
            "gl", "mr", "pa", "si", "km", "sn", "yo", "so", "af", "oc",
            "ka", "be", "tg", "sd", "gu", "am", "yi", "lo", "uz", "fo",
            "ht", "ps", "tk", "nn", "mt", "sa", "lb", "my", "bo", "tl",
            "mg", "as", "tt", "haw", "ln", "ha", "ba", "jw", "su"
        ]
    
    def detect_language(self, audio_path: str) -> str:
        """Detect the language of audio content"""
        if USE_FASTER:
            segments, info = self.model.transcribe(audio_path, task="transcribe")
            return info.language
        else:
            # Use OpenAI whisper for language detection
            result = self.model.transcribe(audio_path, task="transcribe")
            return result["language"]

# Global transcription service instance
transcription_service = TranscriptionService()

def transcribe_file(path: str, language: str = "auto") -> Tuple[List[Segment], str]:
    """Backward compatibility function"""
    # Use the service's transcribe method and compose full text
    segments = transcription_service.transcribe(path, language=language, diarize=True)
    full_text = " ".join([seg.text for seg in segments]).strip()
    return segments, full_text

def get_available_languages() -> List[str]:
    """Get list of supported languages"""
    return transcription_service.get_available_languages()

def detect_language(audio_path: str) -> str:
    """Detect the language of audio content"""
    return transcription_service.detect_language(audio_path)
