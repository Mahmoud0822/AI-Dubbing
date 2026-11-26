"""
Audio processing utility functions for the AI Dubbing application.
"""
import os
import sys
import tempfile
import numpy as np
import soundfile as sf

# Mock pyaudioop if it's not available (Python 3.13 compatibility)
if 'pyaudioop' not in sys.modules:
    from unittest.mock import MagicMock
    sys.modules['pyaudioop'] = MagicMock()

from pydub import AudioSegment
from typing import Tuple, Optional, Union
from pathlib import Path


def load_audio(file_path: Union[str, Path], target_sr: int = 22050) -> Tuple[np.ndarray, int]:
    """
    Load an audio file and convert it to the target sample rate.
    
    Args:
        file_path: Path to the audio file
        target_sr: Target sample rate (default: 22050)
        
    Returns:
        Tuple of (audio_array, sample_rate)
    """
    try:
        # Try loading with soundfile first
        audio, sr = sf.read(file_path, dtype='float32')
        
        # Convert stereo to mono if needed
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)
            
        # Resample if needed
        if sr != target_sr:
            from librosa import resample
            audio = resample(audio, orig_sr=sr, target_sr=target_sr)
            sr = target_sr
            
        return audio, sr
    except Exception as e:
        # Fallback to pydub if soundfile fails
        audio = AudioSegment.from_file(file_path)
        audio = audio.set_frame_rate(target_sr).set_channels(1)
        return np.array(audio.get_array_of_samples(), dtype=np.float32) / 32768.0, target_sr


def save_audio(audio: np.ndarray, file_path: Union[str, Path], sr: int = 22050) -> None:
    """
    Save an audio array to a file.
    
    Args:
        audio: Audio array (mono, float32)
        file_path: Output file path
        sr: Sample rate (default: 22050)
    """
    # Ensure the output directory exists
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    # Convert to int16 for saving
    audio_int16 = (audio * 32767).astype(np.int16)
    
    # Save with soundfile
    sf.write(file_path, audio_int16, sr, format=Path(file_path).suffix[1:].lower())


def normalize_audio(audio: np.ndarray, target_dBFS: float = -20.0) -> np.ndarray:
    """
    Normalize audio to a target dBFS level.
    
    Args:
        audio: Input audio array
        target_dBFS: Target dBFS level (default: -20.0)
        
    Returns:
        Normalized audio array
    """
    # Calculate current dBFS
    rms = np.sqrt(np.mean(audio ** 2))
    if rms < 1e-6:  # Avoid division by zero
        return audio
    
    current_dBFS = 20 * np.log10(rms)
    gain_dB = target_dBFS - current_dBFS
    
    # Apply gain
    return audio * (10 ** (gain_dB / 20.0))


def split_audio_on_silence(
    audio: np.ndarray, 
    sr: int, 
    min_silence_len: float = 0.5, 
    silence_thresh: float = -40.0, 
    min_segment_len: float = 0.5
) -> list:
    """
    Split audio on silence.
    
    Args:
        audio: Input audio array
        sr: Sample rate
        min_silence_len: Minimum silence length in seconds
        silence_thresh: Silence threshold in dB
        min_segment_len: Minimum segment length in seconds
        
    Returns:
        List of (start_sample, end_sample) tuples
    """
    # Convert to dB
    rms = 20 * np.log10(np.maximum(1e-10, np.abs(audio)))
    
    # Find silent regions
    is_silent = rms < silence_thresh
    
    # Find transitions between silence and speech
    changes = np.diff(is_silent.astype(int))
    starts = np.where(changes == 1)[0]  # Silence -> Speech
    ends = np.where(changes == -1)[0]   # Speech -> Silence
    
    # Handle edge cases
    if len(ends) == 0 or len(starts) == 0:
        return [(0, len(audio))]
    
    if starts[0] > ends[0]:
        starts = np.concatenate(([0], starts))
    if ends[-1] < starts[-1]:
        ends = np.concatenate((ends, [len(audio) - 1]))
    
    # Filter segments by minimum silence length
    min_silence_samples = int(min_silence_len * sr)
    min_segment_samples = int(min_segment_len * sr)
    
    segments = []
    prev_end = 0
    
    for i in range(len(starts)):
        if i < len(ends):
            silence_duration = starts[i] - ends[i-1] if i > 0 else 0
            if silence_duration >= min_silence_samples or i == 0:
                segment_start = prev_end
                segment_end = ends[i]
                
                if segment_end - segment_start >= min_segment_samples:
                    segments.append((segment_start, segment_end))
                    prev_end = starts[i]
    
    # Add the last segment
    if prev_end < len(audio) - 1:
        segments.append((prev_end, len(audio) - 1))
    
    return segments
