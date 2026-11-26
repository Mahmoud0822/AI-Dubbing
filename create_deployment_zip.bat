@echo off
echo Creating deployment package...

:: Set timestamp for unique zip filename
set timestamp=%date:~-4,4%%date:~-7,2%%date:~-10,2%_%time:~0,2%%time:~3,2%
set timestamp=%timestamp: =0%
set zipfile=ai_dubbing_deployment_%timestamp%.zip

:: Create temporary directory
set tempdir=deploy_temp
if exist "%tempdir%" rmdir /s /q "%tempdir%"
mkdir "%tempdir%"

:: Copy necessary directories
xcopy /E /I /Y "app" "%tempdir%\app"

:: Copy individual files
copy "requirements.txt" "%tempdir%\" >nul
copy "Procfile" "%tempdir%\" >nul
copy "runtime.txt" "%tempdir%\" >nul
copy ".htaccess" "%tempdir%\" >nul
copy "DEPLOYMENT.md" "%tempdir%\" >nul 2>&1
copy "README.md" "%tempdir%\" >nul 2>&1

:: Create .env.example
(
  echo # Environment Variables
  echo HUGGINGFACE_TOKEN=your_huggingface_token_here
  echo REDIS_HOST=localhost
  echo REDIS_PORT=6379
  echo REDIS_PASSWORD=your_redis_password_here
  echo REDIS_DB=0
  echo WHISPER_DEVICE=cpu
  echo VAD_FILTER=0
  echo CT2_FORCE_CPU=1
) > "%tempdir%\.env.example"

:: Create zip file
powershell -command "Compress-Archive -Path '%tempdir%\*' -DestinationPath '%zipfile%' -Force"

:: Clean up
rmdir /s /q "%tempdir%"

echo.
echo ============================================
echo Deployment package created: %zipfile%
echo ============================================
echo.
echo Next steps:
echo 1. Upload %zipfile% to Hostinger
echo 2. Extract it in your public_html directory
echo 3. Rename .env.example to .env and update with your settings
echo 4. Set up Python app in Hostinger control panel
echo 5. Configure environment variables
echo.
pause
