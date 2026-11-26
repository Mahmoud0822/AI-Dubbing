"""
Audio Mixing Service with Background Preservation and Ducking

Features
- Prefer FFmpeg sidechain ducking for high quality and speed
- Fallback to pydub-based simple ducking/overlay if FFmpeg not available
- File-based API to integrate with existing video workflow

Env
- FFMPEG_EXE (optional): path/name of ffmpeg binary for CLI fallback
"""
from __future__ import annotations

import os
import logging
from typing import Optional

import numpy as np

try:
    import ffmpeg  # ffmpeg-python
    FFMPEG_PY_AVAILABLE = True
except Exception:
    ffmpeg = None  # type: ignore
    FFMPEG_PY_AVAILABLE = False

try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except Exception:
    AudioSegment = None  # type: ignore
    PYDUB_AVAILABLE = False

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

FFMPEG_EXE = os.getenv("FFMPEG_EXE", "ffmpeg")


class AudioMixService:
    """Mix original/background audio with dubbed voiceover using ducking."""

    def __init__(self):
        self.ffmpeg_available = FFMPEG_PY_AVAILABLE
        self.pydub_available = PYDUB_AVAILABLE

    def mix_with_ducking(
        self,
        background_path: str,
        voiceover_path: str,
        output_path: str,
        duck_db: float = 12.0,
        threshold_db: float = -30.0,
        ratio: float = 8.0,
        attack_ms: int = 50,
        release_ms: int = 300,
        bg_gain_db: float = 0.0,
        vo_gain_db: float = 0.0,
    ) -> str:
        """
        Mix background with voiceover and duck background when voiceover is present.

        Args:
            background_path: original/background audio file
            voiceover_path: dubbed speech audio file
            output_path: target path (wav or aac/m4a)
            duck_db: desired approximate duck amount in dB (used to derive compressor params)
            threshold_db: compressor threshold for sidechain
            ratio: compression ratio for ducking (higher -> more duck)
            attack_ms, release_ms: compressor envelope
            bg_gain_db: static gain applied to background pre-mix
            vo_gain_db: static gain applied to voiceover pre-mix
        Returns:
            output_path
        """
        # Prefer ffmpeg-python graph (best quality)
        if self.ffmpeg_available:
            try:
                logger.info(
                    "Mixing with FFmpeg sidechain ducking: bg=%s, vo=%s -> %s",
                    background_path,
                    voiceover_path,
                    output_path,
                )

                # Build filtergraph:
                # [0:a]volume=bg_gain, aformat=fltp:44100 [bg];
                # [1:a]volume=vo_gain, aformat=fltp:44100 [vo];
                # [bg][vo] sidechaincompress=threshold=...:ratio=...:attack=...:release=...:makeup=0:mix=1 [ducked];
                # amix=inputs=2:weights=1 1 (we'll just take ducked as background and add voiceover at 0 dB)

                inp_bg = ffmpeg.input(background_path)
                inp_vo = ffmpeg.input(voiceover_path)

                # Apply static gains
                bg = inp_bg.audio.filter("volume", f"{bg_gain_db}dB").filter("aformat", sample_rates=44100)
                vo = inp_vo.audio.filter("volume", f"{vo_gain_db}dB").filter("aformat", sample_rates=44100)

                # Map duck_db to ratio/threshold heuristically if provided
                # Keep threshold as given; adjust ratio loosely based on duck_db
                ratio_eff = max(1.0, ratio)
                attack = max(1, int(attack_ms))
                release = max(1, int(release_ms))
                thr_lin = 10 ** (threshold_db / 20.0)

                # Apply sidechain compression by passing two inputs to the filter
                ducked = ffmpeg.filter([bg, vo], "sidechaincompress",
                    threshold=thr_lin,
                    ratio=ratio_eff,
                    attack=attack,
                    release=release,
                    makeup=0,
                )

                # Sum ducked background with original voiceover
                mixed = ffmpeg.filter([ducked, vo], "amix", inputs=2, dropout_transition=0, duration='shortest')

                out = ffmpeg.output(mixed, output_path, acodec="pcm_s16le" if output_path.lower().endswith(".wav") else "aac")
                out = out.overwrite_output().global_args("-loglevel", "error")
                ffmpeg.run(out, quiet=True)
                return output_path
            except Exception as e:
                logger.warning(f"FFmpeg ducking failed, falling back to pydub: {e}")

        # Fallback: simple pydub overlay with constant ducking when VO present
        if self.pydub_available:
            try:
                logger.info("Mixing with pydub fallback (constant duck)")
                bg = AudioSegment.from_file(background_path)
                vo = AudioSegment.from_file(voiceover_path)

                if bg_gain_db:
                    bg = bg + bg_gain_db
                if vo_gain_db:
                    vo = vo + vo_gain_db

                # Stretch/loop bg to at least vo length
                if len(bg) < len(vo):
                    loops = int(np.ceil(len(vo) / max(1, len(bg))))
                    bg = bg * loops
                bg = bg[: len(vo)]

                # Apply constant duck during entire VO duration
                ducked_bg = bg - abs(duck_db)
                mixed = ducked_bg.overlay(vo)
                mixed.export(output_path, format="wav" if output_path.lower().endswith(".wav") else None)
                return output_path
            except Exception as e:
                logger.error(f"pydub mixing failed: {e}")
                raise RuntimeError(f"Audio mixing failed: {e}")

        raise RuntimeError("No available backend for audio mixing (need ffmpeg-python or pydub)")


# Singleton-style convenience
_audio_mixer = AudioMixService()

def mix_with_ducking(
    background_path: str,
    voiceover_path: str,
    output_path: str,
    duck_db: float = 12.0,
    threshold_db: float = -30.0,
    ratio: float = 8.0,
    attack_ms: int = 50,
    release_ms: int = 300,
    bg_gain_db: float = 0.0,
    vo_gain_db: float = 0.0,
) -> str:
    return _audio_mixer.mix_with_ducking(
        background_path,
        voiceover_path,
        output_path,
        duck_db,
        threshold_db,
        ratio,
        attack_ms,
        release_ms,
        bg_gain_db,
        vo_gain_db,
    )
