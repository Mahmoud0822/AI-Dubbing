"""
Pydantic models for request/response schemas.
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from fastapi import UploadFile

class Segment(BaseModel):
    """Audio segment with timing and text."""
    start: float = Field(..., description="Start time in seconds")
    end: float = Field(..., description="End time in seconds")
    text: str = Field(..., description="Text content of the segment")
    confidence: Optional[float] = Field(None, description="Confidence score (0-1)")
    language: Optional[str] = Field(None, description="Language code")

class TranslateRequest(BaseModel):
    """Request model for translation."""
    text: str = Field(..., description="Text to translate")
    src_lang: str = Field("auto", description="Source language code")
    tgt_lang: str = Field("en", description="Target language code")

class BatchTranslateRequest(BaseModel):
    """Request model for batch translation."""
    texts: List[str] = Field(..., description="List of texts to translate")
    src_lang: str = Field("auto", description="Source language code")
    tgt_lang: str = Field("en", description="Target language code")

class AlignRequest(BaseModel):
    """Request model for text alignment."""
    reference_segments: List[Segment] = Field(..., description="Reference segments")
    translated_texts: List[str] = Field(..., description="Translated texts to align")
    max_stretch: float = Field(1.2, description="Maximum time stretch factor")

class SRTRequest(BaseModel):
    """Request model for SRT generation."""
    segments: List[Segment] = Field(..., description="Segments to convert to SRT")
    output_format: str = Field("srt", description="Output format (srt, vtt, ass)")
    language: str = Field("en", description="Language code for formatting")
    include_speaker: bool = Field(False, description="Include speaker information")

class TTSRequest(BaseModel):
    """Request model for text-to-speech."""
    segments: List[Segment] = Field(..., description="Text segments to synthesize")
    voice_id: Optional[str] = Field(None, description="Voice ID to use")
    language: str = Field("en", description="Language code")
    speed: float = Field(1.0, description="Playback speed (0.5-2.0)")
    pitch: float = Field(0.0, description="Pitch adjustment (-12 to +12 semitones)")
    outfile: Optional[str] = Field(None, description="Output file path")

class VoiceCloneRequest(BaseModel):
    """Request model for voice cloning."""
    voice_name: str = Field(..., description="Name for the new voice")
    audio_file: UploadFile = Field(..., description="Audio sample for cloning")

class DubbingRequest(BaseModel):
    """Request model for audio dubbing."""
    src_lang: str = Field("auto", description="Source language code")
    tgt_lang: str = Field("en", description="Target language code")
    voice_id: Optional[str] = Field(None, description="Voice ID to use")
    preserve_timing: bool = Field(True, description="Preserve original timing")
    keep_original: bool = Field(False, description="Keep original files after processing")

class VideoDubbingRequest(DubbingRequest):
    """
    Request model for video dubbing.
    
    Inherits from DubbingRequest which includes:
    - src_lang: Source language code
    - tgt_lang: Target language code
    - voice_id: Voice ID to use
    - preserve_timing: Preserve original timing
    - keep_original: Keep original files after processing
    """
    add_subtitles: bool = Field(True, description="Add subtitles to video")
    preserve_original_audio: bool = Field(True, description="Keep original audio track in the output")

class DubTracksRequest(BaseModel):
    """Request model for dubbing multiple tracks."""
    project_file: str = Field(..., description="Path to project file")
    sequence_name: Optional[str] = Field(None, description="Sequence name")
    sequence_index: Optional[int] = Field(None, description="Sequence index")
    track_indices: Optional[List[int]] = Field(None, description="Track indices to dub")
    src_lang: str = Field("auto", description="Source language code")
    tgt_lang: str = Field("en", description="Target language code")
    honor_clip_timing: bool = Field(False, description="Honor clip timing")
    voice_map: Optional[Dict[int, str]] = Field(None, description="Voice ID map per track")
    export_srt: bool = Field(False, description="Export SRT file")
    srt_format: str = Field("srt", description="Subtitle format (srt, vtt, ass)")
    mix_background: bool = Field(False, description="Mix with background audio")
    duck_db: float = Field(12.0, description="Ducking threshold in dB")
    lip_sync: bool = Field(False, description="Enable lip-sync")

class MediaUploadRequest(BaseModel):
    """Base request model for media uploads."""
    file: UploadFile = Field(..., description="Media file to upload (MP3 or MP4)")
    language: str = Field("auto", description="Source language code")

class AudioUploadRequest(MediaUploadRequest):
    """Request model for audio file uploads."""
    pass

class VideoUploadRequest(MediaUploadRequest):
    """Request model for video file uploads."""
    extract_audio: bool = Field(True, description="Extract audio from video")
    keep_video: bool = Field(True, description="Keep the original video file")

class MediaExportRequest(BaseModel):
    """Request model for media export."""
    audio_file: str = Field(..., description="Path to audio file")
    video_file: Optional[str] = Field(None, description="Path to video file (if any)")
    subtitles: Optional[str] = Field(None, description="Path to subtitles file")
    original_language: Optional[str] = Field(None, description="Original language code")
    target_language: Optional[str] = Field(None, description="Target language code")
    output_format: str = Field("mp4", description="Output format (mp4, mp3, wav)")

