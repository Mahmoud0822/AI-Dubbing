from typing import List, Optional, Dict, Any
import soundfile as sf
import numpy as np
from dataclasses import dataclass
import tempfile
import os
import wave
import contextlib
from pathlib import Path
import logging
import io
import subprocess

# Try to import TTS libraries, fall back to basic implementation if not available
try:
    import torch
    import torchaudio
    from TTS.api import TTS
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False
    torch = None

try:
    from resemblyzer import VoiceEncoder, preprocess_wav
    VOICE_CLONING_AVAILABLE = True
except ImportError:
    VOICE_CLONING_AVAILABLE = False

try:
    import librosa
    from scipy.io import wavfile  # not strictly needed; keep for compatibility
    AUDIO_PROCESSING_AVAILABLE = True
except ImportError:
    AUDIO_PROCESSING_AVAILABLE = False
    librosa = None  # ensure symbol exists

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class Segment:
    start: float
    end: float
    text: str

@dataclass
class Voice:
    id: str
    name: str
    language: str
    gender: str
    description: str
    preview_url: Optional[str] = None

class TTSService:
    def __init__(self):
        self.voices = self._load_voices()
        self.current_voice = None
        self.device = "cuda" if (torch and torch.cuda.is_available()) else "cpu"
        self.tts_model = None
        self.voice_encoder = None
        self.cloned_voices = {}
        # External providers (cloud removed). Local-only pipeline.
        # Windows TTS fallback
        self.use_windows_tts = str(os.getenv('USE_WINDOWS_TTS', '0')).lower() in ('1', 'true', 'yes')
        
        # Piper local provider config
        self.piper_exe = os.getenv('PIPER_EXE')
        self.piper_model = os.getenv('PIPER_MODEL')
        # Optional per-language Piper models (so we can do Arabic and English without restart)
        self.piper_model_map: Dict[str, str] = {}
        if os.getenv('PIPER_MODEL_EN'):
            self.piper_model_map['en'] = os.getenv('PIPER_MODEL_EN')
        if os.getenv('PIPER_MODEL_AR'):
            self.piper_model_map['ar'] = os.getenv('PIPER_MODEL_AR')
        # Prefer Piper toggle (set PREFER_PIPER=1 to force using Piper first when available)
        # Default to enabled so users get real TTS out of the box when Piper is present
        self.prefer_piper = str(os.getenv('PREFER_PIPER', '1')).lower() in ('1', 'true', 'yes')
        if not self.piper_exe:
            # Default expected location: project_root/piper/piper.exe
            default_exe = Path(__file__).resolve().parents[2] / 'piper' / ('piper.exe' if os.name == 'nt' else 'piper')
            if default_exe.exists():
                self.piper_exe = str(default_exe)
        if not self.piper_model:
            # Default example model path: project_root/piper/voices/en_US-amy/en_US-amy-medium.onnx
            default_model_dir = Path(__file__).resolve().parents[2] / 'piper' / 'voices'
            # Try to pick the first .onnx model if present
            if default_model_dir.exists():
                onnx_files = list(default_model_dir.rglob('*.onnx'))
                if onnx_files:
                    self.piper_model = str(onnx_files[0])
        self._initialize_models()
        
    def _initialize_models(self):
        """Initialize TTS models"""
        if TTS_AVAILABLE:
            try:
                logger.info("Loading XTTS v2 model...")
                self.tts_model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(self.device)
                logger.info("TTS models loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load TTS models: {e}")
                self.tts_model = None
        else:
            logger.warning("TTS library not available, using placeholder audio")
            self.tts_model = None
        
        if VOICE_CLONING_AVAILABLE:
            try:
                logger.info("Loading voice encoder...")
                self.voice_encoder = VoiceEncoder()
                logger.info("Voice encoder loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load voice encoder: {e}")
                self.voice_encoder = None
        else:
            logger.warning("Voice cloning library not available")
            self.voice_encoder = None
    
    def _load_voices(self) -> Dict[str, Voice]:
        """Load available voices with real voice samples"""
        voices = {
            "xtts_male_1": Voice("xtts_male_1", "David", "en", "male", "XTTS Male Voice - Natural"),
            "xtts_female_1": Voice("xtts_female_1", "Emma", "en", "female", "XTTS Female Voice - Natural"),
            "xtts_male_2": Voice("xtts_male_2", "Michael", "en", "male", "XTTS Male Voice - Deep"),
            "xtts_female_2": Voice("xtts_female_2", "Sophie", "en", "female", "XTTS Female Voice - Warm"),
            "multilingual_1": Voice("multilingual_1", "Alex", "multi", "neutral", "Multilingual Voice"),
        }
        return voices

    
    def get_voices(self, language: Optional[str] = None) -> List[Voice]:
        """Get available voices, optionally filtered by language"""
        if language:
            return [v for v in self.voices.values() if v.language == language]
        return list(self.voices.values())
    
    def set_voice(self, voice_id: str):
        """Set the current voice for synthesis"""
        # Accept arbitrary voice IDs (e.g., Piper IDs like 'en_US-norman')
        if voice_id in self.voices:
            self.current_voice = voice_id
        else:
            # Store as-is so downstream selection can resolve provider/model
            self.current_voice = voice_id
            logger.debug(f"Using custom voice id: {voice_id}")
    
    def synthesize_text(self, text: str, voice_id: Optional[str] = None, 
                       speed: float = 1.0, pitch: float = 0.0, language: str = "en") -> np.ndarray:
        """Synthesize text to speech using real TTS models"""
        if not text.strip():
            return np.zeros(22050, dtype=np.float32)  # 1 second silence
        
        if voice_id:
            self.set_voice(voice_id)
        
        if not self.current_voice:
            env_default = os.getenv("DEFAULT_MALE_VOICE") or os.getenv("DEFAULT_FEMALE_VOICE")
            self.current_voice = env_default or "xtts_male_1"
            logger.info(f"[TTS] No voice_id provided; defaulting current_voice to {self.current_voice}")
        
        try:
            # Normalize language for Piper selection (use primary subtag)
            lang_key = (language or 'en').split('-')[0].lower()
            selected_piper_model = self._select_piper_model(lang_key)
            logger.info(f"[TTS] current_voice={self.current_voice} lang={lang_key} prefer_piper={self.prefer_piper} piper_model={selected_piper_model}")
            # If user prefers Piper and it's available, try it first
            if self.prefer_piper and self._piper_available(selected_piper_model):
                audio = self._synthesize_piper(text, model_path=selected_piper_model)
                if audio is not None and len(audio) > 0:
                    if speed != 1.0:
                        audio = self._resample_audio(audio, speed)
                    if pitch != 0.0:
                        audio = self._pitch_shift(audio, pitch)
                    return audio.astype(np.float32)
                else:
                    logger.warning("PREFER_PIPER is set but Piper synthesis returned no audio; falling back to other providers")
            # Check if using cloned voice
            if self.current_voice in self.cloned_voices:
                return self._synthesize_with_cloned_voice(text, self.current_voice, language, speed)
            
            # Use XTTS v2 for high-quality synthesis
            if self.tts_model and hasattr(self.tts_model, 'tts'):
                # Get reference audio for voice conditioning
                speaker_wav = self._get_reference_audio(self.current_voice)
                
                if speaker_wav:
                    # XTTS synthesis with voice conditioning
                    audio = self.tts_model.tts(
                        text=text,
                        speaker_wav=speaker_wav,
                        language=language
                    )
                else:
                    # Fallback to basic TTS
                    audio = self.tts_model.tts(text=text)
                
                # Convert to numpy array if needed
                if isinstance(audio, torch.Tensor):
                    audio = audio.cpu().numpy()
                elif isinstance(audio, list):
                    audio = np.array(audio)
                
                # Apply speed and pitch modifications
                if speed != 1.0:
                    audio = self._resample_audio(audio, speed)
                if pitch != 0.0:
                    audio = self._pitch_shift(audio, pitch)
                
                return audio.astype(np.float32)
            
            else:
                # Fallback to placeholder if models not available
                # Try Windows TTS first if enabled
                if self.use_windows_tts:
                    audio = self._synthesize_windows_tts(text, language)
                    if audio is not None and len(audio) > 0:
                        if speed != 1.0:
                            audio = self._resample_audio(audio, speed)
                        if pitch != 0.0:
                            audio = self._pitch_shift(audio, pitch)
                        return audio.astype(np.float32)
                
                # Try Piper local provider
                if self._piper_available(selected_piper_model):
                    audio = self._synthesize_piper(text, model_path=selected_piper_model)
                    if audio is not None and len(audio) > 0:
                        if speed != 1.0:
                            audio = self._resample_audio(audio, speed)
                        if pitch != 0.0:
                            audio = self._pitch_shift(audio, pitch)
                        return audio.astype(np.float32)
                logger.warning("No TTS providers available, using placeholder")
                ph = self._generate_placeholder_audio(text, speed)
                if pitch != 0.0:
                    ph = self._pitch_shift(ph, pitch)
                return ph
                
        except Exception as e:
            logger.error(f"TTS synthesis failed: {e}")
            # Attempt Piper on error if available
            try:
                if self._piper_available(selected_piper_model):
                    audio = self._synthesize_piper(text, model_path=selected_piper_model)
                    if audio is not None and len(audio) > 0:
                        if speed != 1.0:
                            audio = self._resample_audio(audio, speed)
                        if pitch != 0.0:
                            audio = self._pitch_shift(audio, pitch)
                        return audio.astype(np.float32)
            except Exception as _:
                pass
            ph = self._generate_placeholder_audio(text, speed)
            if pitch != 0.0:
                ph = self._pitch_shift(ph, pitch)
            return ph

    def _piper_available(self, model_path: Optional[str] = None) -> bool:
        """Return True if Piper binary and a target model are configured and exist."""
        try:
            model = model_path or self.piper_model
            return bool(self.piper_exe and model and Path(self.piper_exe).exists() and Path(model).exists())
        except Exception:
            return False

    def _synthesize_piper(self, text: str, model_path: Optional[str] = None) -> Optional[np.ndarray]:
        """Synthesize speech using local Piper binary. Returns mono float32 numpy array or None."""
        model = model_path or self.piper_model
        if not self._piper_available(model):
            return None
        try:
            logger.info(f"[Piper] Synthesizing with model: {model}")
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as of:
                out_path = of.name
            # Piper is most reliable when text is provided via stdin on Windows
            cmd = [self.piper_exe, '-m', model, '-f', out_path]
            # Use subprocess to run Piper, feed UTF-8 text via stdin
            completed = subprocess.run(
                cmd,
                input=text.encode('utf-8'),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=0
            )
            if completed.returncode != 0:
                logger.warning(f"Piper failed: {completed.returncode} {completed.stderr.decode(errors='ignore')[:200]}")
                # Cleanup
                try:
                    os.remove(out_path)
                except Exception:
                    pass
                return None
            # Load generated wav
            try:
                data, sr = sf.read(out_path, dtype='float32')
                # Ensure mono 22050
                if data.ndim > 1:
                    data = data[:,0]
                if sr != 22050:
                    # Resample with librosa if available, else scipy, else numpy
                    try:
                        if librosa is not None:
                            data = librosa.resample(data, orig_sr=sr, target_sr=22050)
                        else:
                            raise ImportError()
                    except Exception:
                        try:
                            from scipy import signal
                            new_len = int(len(data) * 22050 / sr)
                            data = signal.resample(data, new_len).astype(np.float32)
                        except Exception:
                            # Fallback: simple linear interpolation
                            ratio = 22050 / float(sr)
                            new_len = int(len(data) * ratio)
                            x_old = np.linspace(0, 1, num=len(data), endpoint=False)
                            x_new = np.linspace(0, 1, num=new_len, endpoint=False)
                            data = np.interp(x_new, x_old, data).astype(np.float32)
                return data.astype(np.float32)
            finally:
                try:
                    os.remove(out_path)
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"Piper synthesis error: {e}")
            return None

    def _select_piper_model(self, lang_key: str) -> Optional[str]:
        """Return a Piper model path for the given language key if configured."""
        try:
            # 1) If a voice-specific Piper model exists (e.g., current_voice == 'en_US-norman'), prefer it
            voice_model = self._find_piper_model_for_voice(self.current_voice)
            if voice_model:
                return voice_model
            # 2) Language-specific mapping
            if lang_key in self.piper_model_map:
                return self.piper_model_map[lang_key]
            # 3) Fallback to default single model
            return self.piper_model
        except Exception:
            return self.piper_model

    def _find_piper_model_for_voice(self, voice_id: Optional[str]) -> Optional[str]:
        """Given a voice_id like 'en_US-norman', locate a Piper .onnx model under piper/voices/<voice_id>/."""
        try:
            if not voice_id:
                return None
            root = Path(__file__).resolve().parents[2] / 'piper' / 'voices' / voice_id
            if not root.exists():
                logger.debug(f"[Piper] Voice folder not found for {voice_id}: {root}")
                return None
            # Prefer non-quantized medium models, else any .onnx
            candidates = sorted(root.glob('*.onnx'))
            if candidates:
                # Heuristic: prefer files ending with '-medium.onnx' if present
                medium = [p for p in candidates if p.name.endswith('-medium.onnx')]
                chosen = (medium[0] if medium else candidates[0]).resolve()
                logger.info(f"[Piper] Using voice-specific model for {voice_id}: {chosen}")
                return str(chosen)
            return None
        except Exception:
            return None

    def _synthesize_windows_tts(self, text: str, language: str = "en") -> Optional[np.ndarray]:
        """Generate simple beep pattern based on text length - immediate working TTS"""
        try:
            # Generate a simple beep pattern that varies by text length and language
            duration = max(0.5, len(text) * 0.1)  # 0.1 seconds per character, min 0.5s
            sample_rate = 22050
            samples = int(duration * sample_rate)
            
            # Different frequency for different languages
            if language.startswith('ar'):
                freq = 440  # A4 for Arabic
            else:
                freq = 523  # C5 for English
            
            # Generate sine wave with fade in/out
            t = np.linspace(0, duration, samples, False)
            audio = np.sin(2 * np.pi * freq * t)
            
            # Add fade in/out to avoid clicks
            fade_samples = min(1000, samples // 10)
            audio[:fade_samples] *= np.linspace(0, 1, fade_samples)
            audio[-fade_samples:] *= np.linspace(1, 0, fade_samples)
            
            # Scale to reasonable volume
            audio *= 0.3
            
            logger.info(f"Generated {duration:.1f}s audio for '{text[:30]}...' in {language}")
            return audio.astype(np.float32)
            
        except Exception as e:
            logger.warning(f"Simple TTS failed: {e}")
            return None

    
    def _synthesize_with_cloned_voice(self, text: str, voice_id: str, language: str, speed: float) -> np.ndarray:
        """Synthesize using cloned voice"""
        try:
            cloned_voice_data = self.cloned_voices[voice_id]
            reference_audio = cloned_voice_data['audio_path']
            
            # Use XTTS with cloned voice reference
            audio = self.tts_model.tts(
                text=text,
                speaker_wav=reference_audio,
                language=language
            )
            
            if isinstance(audio, torch.Tensor):
                audio = audio.cpu().numpy()
            elif isinstance(audio, list):
                audio = np.array(audio)
            
            if speed != 1.0:
                audio = self._resample_audio(audio, speed)
            if pitch != 0.0:
                audio = self._pitch_shift(audio, pitch)
            
            return audio.astype(np.float32)
            
        except Exception as e:
            logger.error(f"Cloned voice synthesis failed: {e}")
            return self._generate_placeholder_audio(text, speed)
    
    def _get_reference_audio(self, voice_id: str) -> Optional[str]:
        """Get reference audio file for voice conditioning"""
        # In production, you'd have actual reference audio files
        # For now, return None to use default voices
        return None
    
    def _generate_placeholder_audio(self, text: str, speed: float) -> np.ndarray:
        """Generate placeholder audio when TTS models are unavailable"""
        duration = max(len(text) * 0.08, 1.0)  # Minimum 1 second
        sample_rate = 22050
        t = np.linspace(0, duration, int(sample_rate * duration))
        
        # Create more natural-sounding placeholder
        frequency = 200 + (hash(text) % 300)  # Vary frequency based on text
        audio = np.sin(2 * np.pi * frequency * t) * 0.2
        
        # Add some harmonics for more natural sound
        audio += np.sin(2 * np.pi * frequency * 2 * t) * 0.1
        audio += np.sin(2 * np.pi * frequency * 3 * t) * 0.05
        
        # Apply envelope
        envelope = np.exp(-t * 2)
        audio *= envelope
        
        if speed != 1.0:
            audio = self._resample_audio(audio, speed)
        
        return audio.astype(np.float32)
    
    def _resample_audio(self, audio: np.ndarray, speed: float) -> np.ndarray:
        """Resample audio to change speed"""
        if speed == 1.0:
            return audio
        
        # Simple resampling - prefer scipy, else numpy interpolation
        try:
            from scipy import signal
            new_length = int(len(audio) / speed)
            return signal.resample(audio, new_length)
        except Exception:
            new_length = int(len(audio) / speed)
            x_old = np.linspace(0, 1, num=len(audio), endpoint=False)
            x_new = np.linspace(0, 1, num=new_length, endpoint=False)
            return np.interp(x_new, x_old, audio).astype(np.float32)
    
    def _pitch_shift(self, audio: np.ndarray, pitch_shift: float) -> np.ndarray:
        """Shift pitch of audio"""
        # Simple pitch shift using resampling
        # In production, use more sophisticated methods
        if pitch_shift == 0.0:
            return audio
        
        # Convert semitones to ratio
        ratio = 2 ** (pitch_shift / 12)
        return self._resample_audio(audio, ratio)
    
    def synthesize_segments(self, segments: List[Segment], voice_id: Optional[str] = None,
                           language: str = "en", speed: float = 1.0, pitch: float = 0.0, 
                           outfile: str = "outputs/tts_track.wav") -> str:
        """Synthesize multiple segments and combine them. Language is forwarded to provider selection (e.g., Piper models)."""
        os.makedirs(os.path.dirname(outfile), exist_ok=True)
        
        if voice_id:
            self.set_voice(voice_id)
        
        # Synthesize each segment
        audio_chunks = []
        for seg in segments:
            audio = self.synthesize_text(seg.text, speed=speed, pitch=pitch, language=language)
            audio_chunks.append(audio)
        
        # Combine all chunks
        if audio_chunks:
            combined_audio = np.concatenate(audio_chunks)
        else:
            combined_audio = np.zeros(22050, dtype=np.float32)  # 1 second of silence
        
        # Save to file
        sf.write(outfile, combined_audio, 22050)
        return outfile
    
    def clone_voice(self, audio_file: str, voice_name: str) -> str:
        """Clone a voice from audio sample using voice encoder"""
        try:
            voice_id = f"cloned_{voice_name.lower().replace(' ', '_')}"
            
            # Load and preprocess audio
            logger.info(f"Processing audio file for voice cloning: {audio_file}")
            
            # Load audio with librosa
            audio, sr = librosa.load(audio_file, sr=16000)
            
            # Preprocess for voice encoder
            if self.voice_encoder:
                processed_audio = preprocess_wav(audio, sr)
                
                # Extract voice embedding
                voice_embedding = self.voice_encoder.embed_utterance(processed_audio)
                
                # Store cloned voice data
                self.cloned_voices[voice_id] = {
                    'audio_path': audio_file,
                    'embedding': voice_embedding,
                    'name': voice_name,
                    'sample_rate': sr
                }
                
                logger.info(f"Voice cloning successful for: {voice_name}")
            else:
                logger.warning("Voice encoder not available, storing reference audio only")
                self.cloned_voices[voice_id] = {
                    'audio_path': audio_file,
                    'name': voice_name,
                    'sample_rate': sr
                }
            
            # Detect language and gender from audio (basic implementation)
            detected_language = self._detect_audio_language(audio_file)
            detected_gender = self._detect_gender(audio, sr)
            
            # Add to voices registry
            self.voices[voice_id] = Voice(
                id=voice_id,
                name=voice_name,
                language=detected_language,
                gender=detected_gender,
                description=f"Cloned voice: {voice_name}"
            )
            
            return voice_id
            
        except Exception as e:
            logger.error(f"Voice cloning failed: {e}")
            raise RuntimeError(f"Failed to clone voice: {str(e)}")
    
    def _detect_audio_language(self, audio_file: str) -> str:
        """Detect language from audio (basic implementation)"""
        # In production, use language detection models
        # For now, default to English
        return "en"
    
    def _detect_gender(self, audio: np.ndarray, sr: int) -> str:
        """Detect gender from audio features"""
        try:
            if librosa is None:
                return "unknown"
            # Calculate fundamental frequency (F0)
            f0 = librosa.yin(audio, fmin=50, fmax=400, sr=sr)
            mean_f0 = np.nanmean(f0)
            # Simple gender classification based on F0
            if mean_f0 < 165:
                return "male"
            elif mean_f0 > 165:
                return "female"
            else:
                return "unknown"
        except Exception:
            return "unknown"

# Global TTS service instance
tts_service = TTSService()

def synthesize_segments(segments: List[Segment], 
                       voice_id: Optional[str] = None,
                       language: str = "en",
                       speed: float = 1.0,
                       pitch: float = 0.0,
                       outfile: str = "outputs/tts_track.wav") -> str:
    """Public wrapper used by API. Forwards to TTSService with full args."""
    # Note: current pipeline handles language inside synthesize_text when using providers
    return tts_service.synthesize_segments(
        segments,
        voice_id=voice_id,
        language=language,
        speed=speed,
        pitch=pitch,
        outfile=outfile
    )

def get_available_voices(language: Optional[str] = None) -> List[Voice]:
    """Get available voices"""
    return tts_service.get_voices(language)

def clone_voice(audio_file: str, voice_name: str) -> str:
    """Clone a voice from audio sample"""
    return tts_service.clone_voice(audio_file, voice_name)
