"""
Media processing utilities for handling audio and video files.
"""
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

import ffmpeg
from pydub import AudioSegment

from ..core.config import settings


def get_media_info(file_path: str) -> Dict[str, Any]:
    """
    Get detailed information about a media file using ffprobe.
    
    Args:
        file_path: Path to the media file
        
    Returns:
        Dictionary containing media information
    """
    try:
        probe = ffmpeg.probe(file_path)
        video_info = next(s for s in probe['streams'] if s['codec_type'] == 'video')
        audio_info = next(s for s in probe['streams'] if s['codec_type'] == 'audio')
        
        return {
            'format': probe['format']['format_name'],
            'duration': float(probe['format']['duration']),
            'size': int(probe['format']['size']),
            'bit_rate': int(probe['format'].get('bit_rate', 0)),
            'video': {
                'codec': video_info['codec_name'],
                'width': int(video_info['width']),
                'height': int(video_info['height']),
                'fps': eval(video_info['r_frame_rate']),
                'bit_rate': int(video_info.get('bit_rate', 0)),
                'pix_fmt': video_info.get('pix_fmt', 'unknown')
            },
            'audio': {
                'codec': audio_info['codec_name'],
                'sample_rate': int(audio_info['sample_rate']),
                'channels': int(audio_info['channels']),
                'bit_rate': int(audio_info.get('bit_rate', 0)),
                'channel_layout': audio_info.get('channel_layout', 'unknown')
            }
        }
    except Exception as e:
        raise ValueError(f"Could not get media info: {str(e)}")


def convert_media(
    input_path: str,
    output_path: str,
    output_format: str = None,
    audio_codec: str = 'aac',
    video_codec: str = 'libx264',
    audio_bitrate: str = '192k',
    video_bitrate: str = '4000k',
    resolution: Tuple[int, int] = None,
    fps: int = None
) -> str:
    """
    Convert a media file to a different format or codec.
    
    Args:
        input_path: Path to input media file
        output_path: Path for output file
        output_format: Output format (mp4, mp3, wav, etc.)
        audio_codec: Audio codec to use
        video_codec: Video codec to use
        audio_bitrate: Audio bitrate
        video_bitrate: Video bitrate
        resolution: Tuple of (width, height) for video
        fps: Frames per second for video
        
    Returns:
        Path to the converted file
    """
    try:
        input_stream = ffmpeg.input(input_path)
        
        # Determine output format from filename if not specified
        if not output_format:
            output_format = Path(output_path).suffix[1:].lower()
        
        # Configure audio stream
        audio = input_stream.audio
        audio = audio.audio_bitrate(audio_bitrate)
        
        # Configure video stream if it exists
        video = None
        if 'video' in [s['codec_type'] for s in ffmpeg.probe(input_path)['streams']]:
            video = input_stream.video
            if resolution:
                video = video.filter('scale', *resolution)
            if fps:
                video = video.filter('fps', fps=fps, round='up')
        
        # Combine streams and run conversion
        if video is not None:
            stream = ffmpeg.output(
                video, audio, output_path,
                vcodec=video_codec,
                acodec=audio_codec,
                video_bitrate=video_bitrate,
                **{'b:a': audio_bitrate}
            )
        else:
            stream = ffmpeg.output(
                audio, output_path,
                acodec=audio_codec,
                **{'b:a': audio_bitrate}
            )
        
        ffmpeg.run(stream, overwrite_output=True, quiet=True)
        return output_path
        
    except ffmpeg.Error as e:
        raise RuntimeError(f"FFmpeg error: {e.stderr.decode()}")


def extract_audio(
    input_path: str,
    output_path: str = None,
    format: str = 'wav',
    sample_rate: int = 22050,
    channels: int = 1
) -> str:
    """
    Extract audio from a media file.
    
    Args:
        input_path: Path to input media file
        output_path: Path for output audio file
        format: Output format (wav, mp3, etc.)
        sample_rate: Output sample rate in Hz
        channels: Number of audio channels
        
    Returns:
        Path to the extracted audio file
    """
    if not output_path:
        output_path = Path(input_path).with_suffix(f'.{format}')
    
    try:
        (
            ffmpeg
            .input(input_path)
            .output(str(output_path), ac=channels, ar=sample_rate, acodec='pcm_s16le' if format == 'wav' else None)
            .run(overwrite_output=True, quiet=True)
        )
        return str(output_path)
    except ffmpeg.Error as e:
        raise RuntimeError(f"Failed to extract audio: {e.stderr.decode()}")


def mix_audio_tracks(
    audio_paths: list,
    output_path: str,
    volumes: list = None,
    format: str = 'wav'
) -> str:
    """
    Mix multiple audio tracks into a single file.
    
    Args:
        audio_paths: List of paths to audio files
        output_path: Path for the mixed output file
        volumes: Optional list of volume adjustments in dB (0.0 = no change)
        format: Output format (wav, mp3, etc.)
        
    Returns:
        Path to the mixed audio file
    """
    if not audio_paths:
        raise ValueError("At least one audio file is required")
    
    if volumes is None:
        volumes = [0.0] * len(audio_paths)
    elif len(volumes) != len(audio_paths):
        raise ValueError("Length of volumes must match number of audio files")
    
    try:
        # Load all audio files
        audios = [AudioSegment.from_file(path) for path in audio_paths]
        
        # Apply volume adjustments
        for i, audio in enumerate(audios):
            if volumes[i] != 0.0:
                audios[i] = audio.apply_gain(volumes[i])
        
        # Find the longest audio
        max_duration = max(len(audio) for audio in audios)
        
        # Mix all audio tracks
        mixed = audios[0]
        for audio in audios[1:]:
            # Pad shorter audio files with silence
            if len(audio) < max_duration:
                silence = AudioSegment.silent(duration=max_duration - len(audio), frame_rate=audio.frame_rate)
                audio = audio + silence
            mixed = mixed.overlay(audio)
        
        # Export the mixed audio
        mixed.export(output_path, format=format)
        return output_path
        
    except Exception as e:
        raise RuntimeError(f"Failed to mix audio tracks: {str(e)}")


def extract_frames(
    video_path: str,
    output_dir: str,
    fps: float = 1.0,
    size: Tuple[int, int] = None,
    format: str = 'jpg',
    quality: int = 2
) -> list:
    """
    Extract frames from a video file.
    
    Args:
        video_path: Path to input video file
        output_dir: Directory to save extracted frames
        fps: Frames per second to extract
        size: Optional (width, height) to resize frames
        format: Output image format (jpg, png, etc.)
        quality: JPEG quality (1-31, lower is better)
        
    Returns:
        List of paths to extracted frames
    """
    os.makedirs(output_dir, exist_ok=True)
    output_pattern = os.path.join(output_dir, f'frame_%04d.{format}')
    
    try:
        input_stream = ffmpeg.input(video_path)
        
        if size:
            input_stream = input_stream.filter('scale', size[0], size[1])
        
        stream = input_stream.output(
            output_pattern,
            r=fps,
            qscale:v=quality,
            **{'qmin': 1, 'qmax': 31} if format == 'jpg' else {}
        )
        
        ffmpeg.run(stream, overwrite_output=True, quiet=True)
        
        # Return list of extracted frames
        return sorted([
            os.path.join(output_dir, f) 
            for f in os.listdir(output_dir) 
            if f.startswith('frame_') and f.endswith(f'.{format}')
        ])
        
    except ffmpeg.Error as e:
        raise RuntimeError(f"Failed to extract frames: {e.stderr.decode()}")


def create_video_from_frames(
    frame_pattern: str,
    output_path: str,
    fps: float = 30.0,
    audio_path: str = None,
    audio_offset: float = 0.0
) -> str:
    """
    Create a video from image frames.
    
    Args:
        frame_pattern: Pattern for input frames (e.g., 'frames/frame_%04d.jpg')
        output_path: Path for the output video file
        fps: Frames per second
        audio_path: Optional audio file to include
        audio_offset: Audio offset in seconds
        
    Returns:
        Path to the created video file
    """
    try:
        input_stream = ffmpeg.input(frame_pattern, framerate=fps)
        
        if audio_path and os.path.exists(audio_path):
            audio = ffmpeg.input(audio_path).audio
            if audio_offset != 0.0:
                audio = audio.filter('adelay', f'{int(audio_offset * 1000)}|{int(audio_offset * 1000)}')
            
            stream = ffmpeg.output(
                input_stream.video, audio, output_path,
                vcodec='libx264',
                pix_fmt='yuv420p',
                acodec='aac',
                strict='experimental',
                **{'b:a': '192k'}
            )
        else:
            stream = ffmpeg.output(
                input_stream, output_path,
                vcodec='libx264',
                pix_fmt='yuv420p'
            )
        
        ffmpeg.run(stream, overwrite_output=True, quiet=True)
        return output_path
        
    except ffmpeg.Error as e:
        raise RuntimeError(f"Failed to create video: {e.stderr.decode()}")
