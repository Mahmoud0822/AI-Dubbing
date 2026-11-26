from datetime import timedelta
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
import re
from pathlib import Path

@dataclass
class SubtitleSegment:
    start: float
    end: float
    text: str
    language: str = "en"
    speaker: Optional[str] = None
    style: Optional[str] = None

class SRTGenerator:
    def __init__(self):
        self.default_language = "en"
        self.max_line_length = 42  # Maximum characters per line
        self.max_lines = 2  # Maximum lines per subtitle
    
    def segments_to_srt(self, segments: List, output_format: str = "srt", 
                       language: str = "en", include_speaker: bool = False,
                       style: Optional[str] = None) -> str:
        """
        Convert segments to subtitle format
        
        Args:
            segments: List of segments with timing and text
            output_format: Output format ("srt", "vtt", "ass", "ssa")
            language: Language code for the subtitles
            include_speaker: Whether to include speaker information
            style: Styling information for advanced formats
            
        Returns:
            Formatted subtitle string
        """
        if not segments:
            return ""
        
        if output_format.lower() == "srt":
            return self._generate_srt(segments, include_speaker)
        elif output_format.lower() == "vtt":
            return self._generate_vtt(segments, language, include_speaker)
        elif output_format.lower() in ["ass", "ssa"]:
            return self._generate_ass(segments, language, include_speaker, style)
        else:
            raise ValueError(f"Unsupported output format: {output_format}")
    
    def _get_segment_text(self, segment) -> str:
        """Return the best text for a segment, supporting multiple segment schemas.

        Preference order:
        1) segment.text
        2) segment.translated_text (for aligned translated segments)
        3) segment.original_text
        4) Empty string
        """
        if hasattr(segment, 'text') and isinstance(getattr(segment, 'text'), str):
            return getattr(segment, 'text')
        if hasattr(segment, 'translated_text') and isinstance(getattr(segment, 'translated_text'), str):
            return getattr(segment, 'translated_text')
        if hasattr(segment, 'original_text') and isinstance(getattr(segment, 'original_text'), str):
            return getattr(segment, 'original_text')
        return ""

    def _generate_srt(self, segments: List, include_speaker: bool = False) -> str:
        """Generate SRT format subtitles"""
        srt_content = []
        
        for i, segment in enumerate(segments, 1):
            # Format timing
            start_time = self._format_srt_time(segment.start)
            end_time = self._format_srt_time(segment.end)
            
            # Format text
            text_value = self._get_segment_text(segment)
            text = self._format_subtitle_text(text_value, include_speaker, segment)
            
            # Build SRT entry
            srt_entry = f"{i}\n{start_time} --> {end_time}\n{text}\n"
            srt_content.append(srt_entry)
        
        return "\n".join(srt_content)
    
    def _generate_vtt(self, segments: List, language: str, include_speaker: bool = False) -> str:
        """Generate WebVTT format subtitles"""
        vtt_content = ["WEBVTT", f"Language: {language}", ""]
        
        for i, segment in enumerate(segments, 1):
            # Format timing
            start_time = self._format_vtt_time(segment.start)
            end_time = self._format_vtt_time(segment.end)
            
            # Format text
            text_value = self._get_segment_text(segment)
            text = self._format_subtitle_text(text_value, include_speaker, segment)
            
            # Build VTT entry
            vtt_entry = f"{start_time} --> {end_time}\n{text}\n"
            vtt_content.append(vtt_entry)
        
        return "\n".join(vtt_content)
    
    def _generate_ass(self, segments: List, language: str, include_speaker: bool = False, 
                     style: Optional[str] = None) -> str:
        """Generate ASS/SSA format subtitles with styling"""
        ass_content = [
            "[Script Info]",
            f"Title: AI Generated Subtitles",
            f"Language: {language}",
            "ScriptType: v4.00+",
            "WrapStyle: 1",
            "ScaledBorderAndShadow: yes",
            "YCbCr Matrix: TV.601",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,10,10,10,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]
        
        for segment in segments:
            # Format timing
            start_time = self._format_ass_time(segment.start)
            end_time = self._format_ass_time(segment.end)
            
            # Format text
            text_value = self._get_segment_text(segment)
            text = self._format_subtitle_text(text_value, include_speaker, segment)
            
            # Build ASS entry
            ass_entry = f"Dialogue: 0,{start_time},{end_time},Default,,0,0,0,,{text}"
            ass_content.append(ass_entry)
        
        return "\n".join(ass_content)
    
    def _format_srt_time(self, seconds: float) -> str:
        """Format time in SRT format (HH:MM:SS,mmm)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"
    
    def _format_vtt_time(self, seconds: float) -> str:
        """Format time in VTT format (HH:MM:SS.mmm)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millisecs = int((seconds % 1) * 1000)
        
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millisecs:03d}"
    
    def _format_ass_time(self, seconds: float) -> str:
        """Format time in ASS format (H:MM:SS.cc)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centisecs = int((seconds % 1) * 100)
        
        return f"{hours}:{minutes:02d}:{secs:02d}.{centisecs:02d}"
    
    def _format_subtitle_text(self, text: str, include_speaker: bool, segment) -> str:
        """Format subtitle text with proper line breaks and speaker info"""
        # Clean text
        text = text.strip()
        
        # Add speaker if requested and available
        if include_speaker and hasattr(segment, 'speaker') and segment.speaker:
            text = f"{segment.speaker}: {text}"
        
        # Split into lines if too long
        if len(text) > self.max_line_length:
            lines = self._split_text_into_lines(text)
            return "\n".join(lines)
        
        return text
    
    def _split_text_into_lines(self, text: str) -> List[str]:
        """Split long text into appropriate subtitle lines"""
        words = text.split()
        lines = []
        current_line = ""
        
        for word in words:
            # Check if adding this word would exceed line length
            if len(current_line + " " + word) <= self.max_line_length:
                current_line += (" " + word) if current_line else word
            else:
                if current_line:
                    lines.append(current_line.strip())
                current_line = word
        
        # Add the last line
        if current_line:
            lines.append(current_line.strip())
        
        # Ensure we don't exceed maximum lines
        if len(lines) > self.max_lines:
            # Combine lines to fit within limit
            combined_lines = []
            current_combined = ""
            
            for line in lines:
                if len(current_combined + " " + line) <= self.max_line_length * 1.5:
                    current_combined += (" " + line) if current_combined else line
                else:
                    if current_combined:
                        combined_lines.append(current_combined.strip())
                    current_combined = line
            
            if current_combined:
                combined_lines.append(current_combined.strip())
            
            lines = combined_lines[:self.max_lines]
        
        return lines
    
    def generate_bilingual_srt(self, segments: List, primary_lang: str = "en", 
                               secondary_lang: str = "ar") -> str:
        """Generate bilingual SRT with both languages"""
        srt_content = []
        
        for i, segment in enumerate(segments, 1):
            # Format timing
            start_time = self._format_srt_time(segment.start)
            end_time = self._format_srt_time(segment.end)
            
            # Get texts for both languages
            # Prefer explicit language-specific fields if present
            primary_text = getattr(segment, f"{primary_lang}_text", None)
            secondary_text = getattr(segment, f"{secondary_lang}_text", None)

            # If not present, gracefully fallback for aligned segments:
            # Treat translated_text as primary (tgt) and original_text as secondary (src)
            if primary_text is None:
                if hasattr(segment, 'translated_text') and isinstance(getattr(segment, 'translated_text'), str):
                    primary_text = getattr(segment, 'translated_text')
                else:
                    primary_text = self._get_segment_text(segment)
            if secondary_text is None:
                if hasattr(segment, 'original_text') and isinstance(getattr(segment, 'original_text'), str):
                    secondary_text = getattr(segment, 'original_text')
                else:
                    secondary_text = ""
            
            # Format bilingual text
            if secondary_text:
                text = f"{primary_text}\n{secondary_text}"
            else:
                text = primary_text
            
            # Build SRT entry
            srt_entry = f"{i}\n{start_time} --> {end_time}\n{text}\n"
            srt_content.append(srt_entry)
        
        return "\n".join(srt_content)
    
    def save_subtitles(self, content: str, output_path: str, encoding: str = "utf-8"):
        """Save subtitles to file with proper encoding"""
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Add BOM for UTF-8 if needed
        if encoding.lower() == "utf-8":
            with open(output_file, "w", encoding=encoding, newline="\n") as f:
                f.write(content)
        else:
            with open(output_file, "w", encoding=encoding, newline="\n") as f:
                f.write(content)

# Global SRT generator instance
srt_generator = SRTGenerator()

def segments_to_srt(segments, output_format="srt", language="en", 
                   include_speaker=False, style=None):
    """Backward compatibility function"""
    return srt_generator.segments_to_srt(
        segments, output_format, language, include_speaker, style
    )

def generate_bilingual_srt(segments, primary_lang="en", secondary_lang="ar"):
    """Generate bilingual SRT subtitles"""
    return srt_generator.generate_bilingual_srt(segments, primary_lang, secondary_lang)

def align_segments_by_reference(segments, reference_segments, tolerance=0.5):
    """
    Align translated segments to match the timing of reference segments.
    
    Args:
        segments: List of segments to align (usually translated segments)
        reference_segments: List of reference segments with correct timing
        tolerance: Maximum time difference (in seconds) to consider segments matching
        
    Returns:
        List of aligned segments with timing from reference_segments and text from segments
    """
    if not segments or not reference_segments:
        return []
        
    aligned_segments = []
    seg_idx = 0
    ref_idx = 0
    
    while seg_idx < len(segments) and ref_idx < len(reference_segments):
        current_seg = segments[seg_idx]
        current_ref = reference_segments[ref_idx]
        
        # Calculate time difference between segment starts
        start_diff = abs(current_seg['start'] - current_ref['start'])
        
        if start_diff <= tolerance:
            # If segments are close enough in time, align them
            aligned_segments.append({
                'start': current_ref['start'],
                'end': current_ref['end'],
                'text': current_seg['text'],
                'language': current_seg.get('language', 'en'),
                'speaker': current_seg.get('speaker')
            })
            seg_idx += 1
            ref_idx += 1
        elif current_seg['start'] < current_ref['start']:
            # If current segment starts before reference, skip it
            seg_idx += 1
        else:
            # If reference starts before current segment, skip reference
            ref_idx += 1
    
    return aligned_segments

def save_subtitles(content, output_path, encoding="utf-8"):
    """Save subtitles to file with proper encoding"""
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Add BOM for UTF-8 if needed
    if encoding.lower() == "utf-8":
        with open(output_file, "w", encoding=encoding, newline="\n") as f:
            f.write(content)
    else:
        with open(output_file, "w", encoding=encoding, newline="\n") as f:
            f.write(content)

# Global SRT generator instance
srt_generator = SRTGenerator()
