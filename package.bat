@echo off
setlocal enabledelayedexpansion

:: Configuration
set TIMESTAMP=%DATE:~-4%%DATE:~3,2%%DATE:~0,2%_%TIME:~0,2%%TIME:~3,2%
set TIMESTAMP=!TIMESTAMP: =0!
set DEPLOY_DIR=deploy_package
set ZIP_FILE=ai_dubbing_deploy_!TIMESTAMP!.zip

:: Clean up previous deployment
if exist "%DEPLOY_DIR%" (
    echo Removing existing deployment directory...
    rmdir /s /q "%DEPLOY_DIR%"
)

:: Create deployment directory
mkdir "%DEPLOY_DIR%"
mkdir "%DEPLOY_DIR%\app"
mkdir "%DEPLOY_DIR%\app\services"

:: Copy Python files
echo Copying Python files...
copy "app\*.py" "%DEPLOY_DIR%\app\"
copy "app\services\*.py" "%DEPLOY_DIR%\app\services\"

:: Copy configuration files
echo Copying configuration files...
if exist "requirements.txt" copy "requirements.txt" "%DEPLOY_DIR%\"
if exist "Procfile" copy "Procfile" "%DEPLOY_DIR%\"
if exist "runtime.txt" copy "runtime.txt" "%DEPLOY_DIR%\"
if exist ".htaccess" copy ".htaccess" "%DEPLOY_DIR%\"
if exist "DEPLOYMENT.md" copy "DEPLOYMENT.md" "%DEPLOY_DIR%\"
if exist "README.md" copy "README.md" "%DEPLOY_DIR%\"

:: Create .env.example
echo Creating .env.example...
if exist ".env" (
    type ".env" | findstr /v "HUGGINGFACE_TOKEN" | findstr /v "REDIS_PASSWORD" | findstr /v "SECRET_KEY" > "%DEPLOY_DIR%\.env.example"
    echo HUGGINGFACE_TOKEN=your_token_here>> "%DEPLOY_DIR%\.env.example"
    echo REDIS_PASSWORD=your_redis_password>> "%DEPLOY_DIR%\.env.example"
    echo SECRET_KEY=your_secret_key>> "%DEPLOY_DIR%\.env.example"
)

:: Create ZIP file
echo Creating ZIP file...
powershell -command "Compress-Archive -Path '%DEPLOY_DIR%\*' -DestinationPath '%ZIP_FILE%' -Force"

:: Clean up
rmdir /s /q "%DEPLOY_DIR%"

echo.
echo =============================================
echo Deployment package created: %ZIP_FILE%
echo =============================================
echo.
echo Next steps:
echo 1. Upload %ZIP_FILE% to Hostinger
echo 2. Extract it in your public_html directory
echo 3. Rename .env.example to .env and update with your settings
echo 4. Set up Python app in Hostinger control panel
echo 5. Configure environment variables
echo.
pause
