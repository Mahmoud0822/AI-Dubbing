# AI Dubbing Deployment Guide

## Prerequisites

1. Hostinger hosting account with Python support
2. Redis database (from Hostinger or external provider)
3. Hugging Face account with API token

## Deployment Steps

### 1. Set Up Environment Variables

Create a `.env` file in your project root with the following variables:

```env
# Redis Configuration
REDIS_HOST=your_redis_host
REDIS_PORT=6379
REDIS_PASSWORD=your_redis_password
REDIS_DB=0

# Application Settings
WHISPER_DEVICE=cpu
VAD_FILTER=0
CT2_FORCE_CPU=1
HUGGINGFACE_TOKEN=your_huggingface_token

# File Storage
UPLOAD_FOLDER=uploads
OUTPUT_FOLDER=outputs
MAX_CONTENT_LENGTH=100  # in MB
```

### 2. Upload Files to Hostinger

1. Log in to your Hostinger control panel
2. Go to "File Manager"
3. Upload all project files to your desired directory (e.g., `public_html`)

### 3. Set Up Python Application

1. Go to "Python App" in your Hostinger control panel
2. Create a new Python application with these settings:
   - Python version: 3.10
   - App root: Your project directory (e.g., `public_html`)
   - App URL: Your domain (e.g., `yourdomain.com`)
   - Startup command:
     ```
     gunicorn -w 4 -k uvicorn.workers.UvicornWorker app.main:app --bind 0.0.0.0:$PORT
     ```

### 4. Install Dependencies

1. In the Python App settings, enable "Automatically install requirements.txt"
2. Or connect via SSH and run:
   ```bash
   pip install -r requirements.txt
   ```

### 5. Set Up Redis

#### Option A: Hostinger Redis
1. Go to "Databases" in your Hostinger control panel
2. Create a new Redis database
3. Note the connection details and update your `.env` file

#### Option B: External Redis
1. Sign up for a Redis service (Redis Labs, Upstash, etc.)
2. Get the connection details
3. Update your `.env` file with the external Redis details

### 6. Set Up File Storage

1. Create the following directories in your project:
   ```bash
   mkdir uploads outputs
   chmod 755 uploads outputs
   ```

### 7. Start the Application

1. In the Python App settings, click "Restart"
2. Your application should now be running at your domain

## Testing the Deployment

1. Check the application status:
   ```
   GET https://yourdomain.com/health
   ```

2. Test the diarization endpoint:
   ```bash
   curl -X 'POST' \
     'https://yourdomain.com/api/diarize' \
     -H 'accept: application/json' \
     -H 'Content-Type: multipart/form-data' \
     -F 'audio_file=@path/to/your/audio.mp3'
   ```

## Troubleshooting

1. **Application not starting**
   - Check the error logs in the Python App section
   - Verify all environment variables are set correctly
   - Ensure the Redis server is running and accessible

2. **File upload issues**
   - Check directory permissions
   - Verify `UPLOAD_FOLDER` and `OUTPUT_FOLDER` exist
   - Check `MAX_CONTENT_LENGTH` is sufficient

3. **Redis connection errors**
   - Verify Redis server is running
   - Check hostname, port, and password
   - Ensure the server allows connections from your application's IP

## Maintenance

- Regularly monitor disk usage in the `uploads` and `outputs` directories
- Set up log rotation if needed
- Keep dependencies updated using `pip install -r requirements.txt --upgrade`

## Security Notes

- Never commit `.env` to version control
- Use HTTPS for all API endpoints
- Set appropriate file permissions
- Regularly update dependencies for security patches
