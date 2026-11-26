@echo off
setlocal enabledelayedexpansion

echo Installing Pyannote and dependencies...
pip install -r requirements_pyannote.txt

if %ERRORLEVEL% NEQ 0 (
    echo Failed to install Pyannote dependencies. Please check the error above.
    exit /b %ERRORLEVEL%
)

echo.
echo Installation complete! Please set your Hugging Face token in the .env file:
echo HUGGINGFACE_TOKEN=your_token_here

pause
