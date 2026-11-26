# Import and expose the required functions
from .transcription import transcribe_file, get_available_languages, detect_language
from .translation import translate_text, translate_batch, get_supported_languages
from .tts import synthesize_segments, get_available_voices, clone_voice
from .video_processor import extract_audio_from_video, replace_audio_in_video, get_video_info, process_video_for_dubbing
from .diarization import diarize_audio
from .audio_mix import mix_with_ducking
from .srt_generator import segments_to_srt, generate_bilingual_srt, align_segments_by_reference

__all__ = [
    'transcribe_file',
    'get_available_languages',
    'detect_language',
    'translate_text',
    'translate_batch',
    'get_supported_languages',
    'synthesize_segments',
    'get_available_voices',
    'clone_voice',
    'extract_audio_from_video',
    'replace_audio_in_video',
    'get_video_info',
    'process_video_for_dubbing',
    'diarize_audio',
    'mix_with_ducking',
    'segments_to_srt',
    'generate_bilingual_srt',
    'align_segments_by_reference'
]