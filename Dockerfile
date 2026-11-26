# AI Dubbing Platform - FastAPI backend Dockerfile
# Base Python image
FROM python:3.11-slim

# Build-time options
ARG INSTALL_PIPER=1
ARG PIPER_URL="https://github.com/rhasspy/piper/releases/latest/download/piper_linux_amd64.tar.gz"
ARG GITHUB_TOKEN=

# Prevent Python from buffering stdout/stderr and writing .pyc files
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system dependencies (ffmpeg for audio/video processing)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Install Python dependencies first (leverage Docker layer caching)
# Use minimal requirements to avoid heavy/optional packages (e.g., pyannote)
COPY requirements_minimal.txt /app/
RUN python -m pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements_minimal.txt

# Copy application code
COPY app /app/app
# Optional: copy light assets if needed at runtime
COPY piper /app/piper

# Install curl and (optionally) download Piper Linux binary after copying voices
RUN if [ "$INSTALL_PIPER" = "1" ]; then \
        set -eux; \
        apt-get update; \
        apt-get install -y --no-install-recommends curl ca-certificates tar; \
        rm -rf /var/lib/apt/lists/*; \
        mkdir -p /app/piper; \
        TMP_TGZ=/tmp/piper.tar.gz; \
        echo "Attempting to download Piper binary"; \
        success=0; \
        AUTH_HEADER=""; \
        if [ -n "$GITHUB_TOKEN" ]; then AUTH_HEADER="-H Authorization: Bearer $GITHUB_TOKEN"; fi; \
        for url in \
            "$PIPER_URL" \
            "https://github.com/rhasspy/piper/releases/download/2024.02.06/piper_linux_amd64.tar.gz" \
            "https://github.com/rhasspy/piper/releases/download/2024.02.06/piper_linux_x86_64.tar.gz" \
            "https://github.com/rhasspy/piper/releases/download/2024.04.09/piper_linux_amd64.tar.gz" \
            "https://github.com/rhasspy/piper/releases/download/2024.04.09/piper_linux_x86_64.tar.gz" \
        ; do \
            if [ -n "$url" ]; then \
                echo "Trying $url"; \
                if curl $AUTH_HEADER --retry 5 --retry-delay 3 -fL -o "$TMP_TGZ" "$url"; then \
                    success=1; \
                    break; \
                fi; \
            fi; \
        done; \
        if [ "$success" = "0" ] || [ ! -s "$TMP_TGZ" ]; then \
            echo "ERROR: Failed to download Piper binary from all known URLs"; \
            exit 22; \
        fi; \
        tar -xzf "$TMP_TGZ" -C /app/piper; \
        chmod +x /app/piper/piper || true; \
        rm -f "$TMP_TGZ"; \
    else \
        echo "Skipping Piper installation during build"; \
    fi

# Prefer Piper inside the Linux container and point to models
# NOTE: You must place a Linux Piper binary at /app/piper/piper (executable)
# The ONNX models are platform-independent and already copied under /app/piper/voices
ARG PREFER_PIPER=1
ENV PREFER_PIPER=${PREFER_PIPER} \
    PIPER_EXE=/app/piper/piper \
    PIPER_MODEL_EN=/app/piper/voices/en_US-amy/en_US-amy-medium.onnx

# Ensure the Piper binary is executable if present (no-op if missing)
RUN chmod +x /app/piper/piper || true

# Ensure runtime directories exist
RUN mkdir -p /app/uploads /app/outputs

# Expose the default uvicorn port
EXPOSE 8000

# Start the FastAPI app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
