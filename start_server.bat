@echo off
echo Starting AI Dubbing Server...
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
