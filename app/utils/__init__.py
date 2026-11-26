"""
Utility functions for the AI Dubbing application.
"""

# Import all utility functions
from .file_utils import *  # noqa
from .audio_utils import *  # noqa

# Make all imported functions available at the package level
__all__ = [
    # From file_utils
    'get_extension', 'is_allowed_file', 'generate_unique_filename',
    'save_upload_file', 'ensure_directory', 'cleanup_old_files',
    'get_output_path', 'get_media_type', 'validate_media_file', 'save_media_file',
    # From audio_utils
    'normalize_audio', 'convert_audio', 'extract_audio', 'get_audio_duration',
    'get_audio_info', 'mix_audio_tracks', 'adjust_audio_speed', 'adjust_audio_volume',
    'trim_audio', 'concat_audio'  # Add other audio utility functions as needed
]
