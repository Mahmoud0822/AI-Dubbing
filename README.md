# AI Dubbing MVP – Starter

## Stack
- FastAPI
- Whisper (or Faster-Whisper) for STT
- MarianMT / NLLB for translation
- Simple timing alignment
- SRT generator
- Coqui TTS for dubbing

## Quick start
1. Python 3.10+
2. Create venv and install
```
python -m venv .venv
source .venv/bin/activate  # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
3. Run API
```
uvicorn app.main:app --reload
```
4. Test endpoints
- GET /health
- POST /stt (file)
- POST /translate (json)
- POST /align (json)
- POST /srt (json)
- POST /tts (json)

## Notes
- Place input audio in `uploads/` or upload via /stt.
- Outputs go to `outputs/`.
- Models:
  - STT default: Whisper large-v2, language="ar"
  - Translation default: Helsinki-NLP opus-mt
  - TTS: Coqui TTS model name configurable

## Roadmap
- Parse Premiere XML/EDL to extract tracks
- Multi-track pipeline orchestrator
- Speaker libraries and voice cloning
- YouTube Studio integration
