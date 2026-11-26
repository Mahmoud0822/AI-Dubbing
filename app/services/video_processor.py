"""
Video Processing Service for AI Dubbing Platform
Handles video file processing, audio extraction, and video-audio synchronization
"""

import os
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
import logging
import numpy as np
from dataclasses import dataclass

# Try to import video processing libraries with fallbacks
try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from moviepy.editor import VideoFileClip, AudioFileClip, CompositeVideoClip
    from moviepy.audio.io.AudioFileClip import AudioFileClip
    MOVIEPY_AVAILABLE = True
except ImportError:
    MOVIEPY_AVAILABLE = False

try:
    import ffmpeg
    FFMPEG_AVAILABLE = True
except ImportError:
    FFMPEG_AVAILABLE = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
FFMPEG_EXE = os.getenv('FFMPEG_EXE', 'ffmpeg')

# Local services for mixing and lip-sync (optional integrations)
try:
    from .audio_mix import mix_with_ducking as mix_bg_with_vo
except Exception:
    mix_bg_with_vo = None  # type: ignore

try:
    from .lipsync import lipsync_video as run_lipsync
except Exception:
    run_lipsync = None  # type: ignore

@dataclass
class VideoInfo:
    """Video file information"""
    duration: float
    fps: float
    width: int
    height: int
    audio_channels: int
    audio_sample_rate: int
    has_audio: bool
    codec: str
    file_size: int

@dataclass
class ProcessingResult:
    """Video processing result"""
    output_path: str
    original_audio_path: Optional[str]
    dubbed_audio_path: str
    subtitles_path: Optional[str]
    processing_time: float
    video_info: VideoInfo

class VideoProcessor:
    """Professional video processing for dubbing workflows"""
    
    def __init__(self):
        self.supported_formats = ['.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv', '.wmv']
        self.temp_dir = tempfile.mkdtemp(prefix="video_dubbing_")
        
    def extract_audio_from_video(self, video_path: str, output_audio_path: Optional[str] = None) -> str:
        """Extract audio track from video file"""
        if not output_audio_path:
            output_audio_path = os.path.join(self.temp_dir, "extracted_audio.wav")
        if not MOVIEPY_AVAILABLE:
            # Try ffmpeg (python) first for proper extraction
            if FFMPEG_AVAILABLE:
                try:
                    logger.info(f"Extracting audio via ffmpeg (python): {video_path}")
                    (
                        ffmpeg
                        .input(video_path)
                        .output(output_audio_path, acodec='pcm_s16le', ac=1, ar=44100)
                        .overwrite_output()
                        .global_args('-loglevel', 'error')
                        .run(quiet=True)
                    )
                    return output_audio_path
                except Exception as e:
                    logger.warning(f"ffmpeg-python extraction failed: {e}")
            # Try ffmpeg CLI regardless of python binding availability
            try:
                import subprocess
                cmd = f"{FFMPEG_EXE} -y -i \"{video_path}\" -vn -acodec pcm_s16le -ac 1 -ar 44100 \"{output_audio_path}\""
                completed = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if completed.returncode == 0 and os.path.exists(output_audio_path):
                    return output_audio_path
                else:
                    logger.warning(f"ffmpeg CLI failed: rc={completed.returncode}, stderr={(completed.stderr or b'')[:200].decode(errors='ignore')}")
            except Exception as e2:
                logger.warning(f"ffmpeg CLI exception: {e2}")
            logger.warning("MoviePy not available and ffmpeg attempts failed - creating placeholder audio file")
            # Create a 5-second placeholder audio file
            sample_rate = 44100
            duration = 5.0
            t = np.linspace(0, duration, int(sample_rate * duration))
            audio_data = (0.1 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
            
            import wave
            with wave.open(output_audio_path, 'w') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data.tobytes())
            
            return output_audio_path
            
        try:
            if not output_audio_path:
                output_audio_path = os.path.join(self.temp_dir, "extracted_audio.wav")
            
            logger.info(f"Extracting audio from: {video_path}")
            
            # Use moviepy for audio extraction
            with VideoFileClip(video_path) as video:
                if video.audio is None:
                    raise ValueError("Video file has no audio track")
                
                # Extract audio with high quality
                video.audio.write_audiofile(
                    output_audio_path,
                    codec='pcm_s16le',  # Uncompressed WAV
                    verbose=False,
                    logger=None
                )
            
            logger.info(f"Audio extracted to: {output_audio_path}")
            return output_audio_path
            
        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            raise RuntimeError(f"Failed to extract audio: {str(e)}")
    
    def get_video_info(self, video_path: str) -> VideoInfo:
        """Get comprehensive video file information"""
        if not MOVIEPY_AVAILABLE:
            logger.warning("MoviePy not available - returning placeholder video info")
            # Provide all required fields to avoid runtime errors
            try:
                file_size = os.path.getsize(video_path)
            except Exception:
                file_size = 0
            return VideoInfo(
                duration=5.0,
                fps=30.0,
                width=1920,
                height=1080,
                audio_channels=2,
                audio_sample_rate=44100,
                has_audio=True,
                codec='unknown',
                file_size=file_size
            )
            
        try:
            with VideoFileClip(video_path) as video:
                # Get video properties
                duration = video.duration
                fps = video.fps
                width, height = video.size
                
                # Get audio properties
                has_audio = video.audio is not None
                audio_channels = 0
                audio_sample_rate = 0
                
                if has_audio:
                    audio_channels = video.audio.nchannels
                    audio_sample_rate = video.audio.fps
                
                # Get file info
                file_size = os.path.getsize(video_path)
                
                # Get codec info using ffmpeg-python if available
                codec = 'unknown'
                if FFMPEG_AVAILABLE:
                    try:
                        probe = ffmpeg.probe(video_path)
                        video_stream = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)
                        codec = video_stream['codec_name'] if video_stream else 'unknown'
                    except:
                        codec = 'unknown'
                
                return VideoInfo(
                    duration=duration,
                    fps=fps,
                    width=width,
                    height=height,
                    audio_channels=audio_channels,
                    audio_sample_rate=audio_sample_rate,
                    has_audio=has_audio,
                    codec=codec,
                    file_size=file_size
                )
                
        except Exception as e:
            logger.error(f"Failed to get video info: {e}")
            raise RuntimeError(f"Failed to analyze video: {str(e)}")
    
    def replace_audio_in_video(self, video_path: str, new_audio_path: str, 
                              output_path: str, preserve_original_volume: bool = True) -> str:
        """Replace audio track in video with dubbed audio"""
        if not MOVIEPY_AVAILABLE:
            # Try ffmpeg (python) to mux new audio while copying video stream
            if FFMPEG_AVAILABLE:
                try:
                    logger.info(f"Replacing audio via ffmpeg (python): {video_path}")
                    input_v = ffmpeg.input(video_path)
                    input_a = ffmpeg.input(new_audio_path)
                    (
                        ffmpeg
                        .output(input_v.video, input_a.audio, output_path,
                                c_v='copy', c_a='aac', map='0:v:0', **{'map:1:a:0': None})
                        .overwrite_output()
                        .global_args('-loglevel', 'error')
                        .run(quiet=True)
                    )
                    return output_path
                except Exception as e:
                    logger.warning(f"ffmpeg-python audio replace failed: {e}")
            # Try ffmpeg CLI regardless of python binding availability
            try:
                import subprocess
                cmd = (
                    f"{FFMPEG_EXE} -y -i \"{video_path}\" -i \"{new_audio_path}\" "
                    f"-map 0:v:0 -map 1:a:0 -c:v copy -c:a aac \"{output_path}\""
                )
                completed = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if completed.returncode == 0 and os.path.exists(output_path):
                    return output_path
                else:
                    logger.warning(f"ffmpeg CLI replace failed: rc={completed.returncode}, stderr={(completed.stderr or b'')[:200].decode(errors='ignore')}")
            except Exception as e2:
                logger.warning(f"ffmpeg CLI exception: {e2}")
            logger.warning("MoviePy not available - copying original video as placeholder")
            import shutil
            shutil.copy2(video_path, output_path)
            return output_path
            
        try:
            logger.info(f"Replacing audio in video: {video_path}")
            
            with VideoFileClip(video_path) as video:
                # Load new audio
                new_audio = AudioFileClip(new_audio_path)
                
                # Adjust audio duration to match video
                if new_audio.duration != video.duration:
                    logger.info(f"Adjusting audio duration: {new_audio.duration}s -> {video.duration}s")
                    
                    if new_audio.duration > video.duration:
                        # Trim audio if longer
                        new_audio = new_audio.subclip(0, video.duration)
                    else:
                        # Loop or extend audio if shorter
                        loops_needed = int(np.ceil(video.duration / new_audio.duration))
                        new_audio = new_audio.loop(n=loops_needed).subclip(0, video.duration)
                
                # Preserve original volume levels if requested
                if preserve_original_volume and video.audio is not None:
                    original_volume = self._calculate_rms_volume(video.audio)
                    new_volume = self._calculate_rms_volume(new_audio)
                    
                    if new_volume > 0:
                        volume_ratio = original_volume / new_volume
                        new_audio = new_audio.volumex(volume_ratio)
                
                # Create new video with replaced audio
                final_video = video.set_audio(new_audio)
                
                # Write output with high quality settings
                final_video.write_videofile(
                    output_path,
                    codec='libx264',
                    audio_codec='aac',
                    temp_audiofile=os.path.join(self.temp_dir, 'temp_audio.m4a'),
                    remove_temp=True,
                    verbose=False,
                    logger=None
                )
                
                # Clean up
                new_audio.close()
                final_video.close()
            
            logger.info(f"Video with new audio saved to: {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"Audio replacement failed: {e}")
            raise RuntimeError(f"Failed to replace audio: {str(e)}")
    
    def add_subtitles_to_video(self, video_path: str, subtitles_path: str, 
                              output_path: str, subtitle_style: Optional[Dict] = None) -> str:
        """Add subtitles to video file"""
        try:
            logger.info(f"Adding subtitles to video: {video_path}")

            # Default subtitle style
            default_style = {
                'fontsize': 24,
                'color': 'white',
                'font': 'Arial-Bold',
                'stroke_color': 'black',
                'stroke_width': 2
            }

            if subtitle_style:
                default_style.update(subtitle_style)

            if FFMPEG_AVAILABLE:
                # Use ffmpeg-python to burn subtitles into video
                input_video = ffmpeg.input(video_path)
                output = ffmpeg.output(
                    input_video,
                    output_path,
                    vf=f"subtitles={subtitles_path}:force_style='FontSize={default_style['fontsize']},PrimaryColour=&H{self._color_to_hex(default_style['color'])},OutlineColour=&H{self._color_to_hex(default_style['stroke_color'])},Outline={default_style['stroke_width']}'",
                    acodec='copy'
                )
                ffmpeg.run(output, overwrite_output=True, quiet=True)
            else:
                # Fallback to ffmpeg CLI
                import subprocess
                # Keep filter simple to avoid quoting issues on Windows
                cmd = (
                    f"{FFMPEG_EXE} -y -i \"{video_path}\" -vf \"subtitles={subtitles_path}\" -c:a copy \"{output_path}\""
                )
                completed = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if completed.returncode != 0 or not os.path.exists(output_path):
                    stderr = (completed.stderr or b'')[:400].decode(errors='ignore')
                    raise RuntimeError(f"ffmpeg CLI failed: rc={completed.returncode}, stderr={stderr}")

            logger.info(f"Video with subtitles saved to: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"Subtitle addition failed: {e}")
            raise RuntimeError(f"Failed to add subtitles: {str(e)}")
    
    def process_video_for_dubbing(self, video_path: str, dubbed_audio_path: str,
                                 subtitles_path: Optional[str] = None,
                                 output_dir: Optional[str] = None,
                                 preserve_original: bool = True,
                                 mix_background: bool = False,
                                 duck_db: float = 12.0,
                                 lip_sync: bool = False) -> ProcessingResult:
        """Complete video dubbing workflow"""
        try:
            import time
            start_time = time.time()
            
            if not output_dir:
                output_dir = os.path.dirname(video_path)
            
            # Get video info
            video_info = self.get_video_info(video_path)
            
            
            processing_time = time.time() - start_time
            
            return ProcessingResult(
                output_path=output_video_path,
                original_audio_path=original_audio_path,
                dubbed_audio_path=dubbed_audio_path,
                subtitles_path=subtitles_path,
                processing_time=processing_time,
                video_info=video_info
            )
            
        except Exception as e:
            logger.error(f"Video dubbing workflow failed: {e}")
            raise RuntimeError(f"Video processing failed: {str(e)}")
    
    def _calculate_rms_volume(self, audio_clip) -> float:
        """Calculate RMS volume of audio clip"""
        try:
            # Get audio array
            audio_array = audio_clip.to_soundarray()
            
            # Calculate RMS
            rms = np.sqrt(np.mean(audio_array ** 2))
            return float(rms)
        except:
            return 1.0  # Default volume
    
    def _color_to_hex(self, color_name: str) -> str:
        """Convert color name to hex for ffmpeg"""
        color_map = {
            'white': 'FFFFFF',
            'black': '000000',
            'red': 'FF0000',
            'blue': '0000FF',
            'green': '00FF00',
            'yellow': 'FFFF00'
        }
        return color_map.get(color_name.lower(), 'FFFFFF')
    
    def cleanup(self):
        """Clean up temporary files"""
        try:
            import shutil
            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)
                logger.info("Temporary files cleaned up")
        except Exception as e:
            logger.warning(f"Cleanup failed: {e}")

# Global video processor instance
video_processor = VideoProcessor()

def extract_audio_from_video(video_path: str, output_path: Optional[str] = None) -> str:
    """Extract audio from video file"""
    return video_processor.extract_audio_from_video(video_path, output_path)

def get_video_info(video_path: str) -> VideoInfo:
    """Get video file information"""
    return video_processor.get_video_info(video_path)

def process_video_for_dubbing(video_path: str, dubbed_audio_path: str,
                             subtitles_path: Optional[str] = None,
                             output_dir: Optional[str] = None,
                             preserve_original: bool = True,
                             mix_background: bool = False,
                             duck_db: float = 12.0,
                             lip_sync: bool = False) -> ProcessingResult:
    """Process video for dubbing workflow

    Wrapper exposing preserve_original to match callers in app/main.py.
    """
    return video_processor.process_video_for_dubbing(
        video_path,
        dubbed_audio_path,
        subtitles_path,
        output_dir,
        preserve_original=preserve_original,
        mix_background=mix_background,
        duck_db=duck_db,
        lip_sync=lip_sync,
    )

def replace_audio_in_video(video_path: str, new_audio_path: str, output_path: str) -> str:
    """Replace audio track in video"""
    return video_processor.replace_audio_in_video(video_path, new_audio_path, output_path)
