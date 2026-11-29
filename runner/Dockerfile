# Roblox asset runner: FastAPI + Blender 4.2 LTS headless (CPU, GPU-zero).
FROM python:3.11-slim

ARG BLENDER_MAJOR=4.2
ARG BLENDER_VERSION=4.2.0
ARG THREE_VERSION=0.128.0

ENV DEBIAN_FRONTEND=noninteractive \
    BLENDER_BIN=/opt/blender/blender \
    PYTHONUNBUFFERED=1

# Runtime libs Blender needs even in --background mode.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl xz-utils \
    libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 \
    libgl1 libglu1-mesa libsm6 libgomp1 libfreetype6 \
    && rm -rf /var/lib/apt/lists/*

# Blender 4.2 LTS
RUN curl -fSL "https://download.blender.org/release/Blender${BLENDER_MAJOR}/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
      -o /tmp/blender.tar.xz \
 && mkdir -p /opt/blender \
 && tar -xf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 \
 && rm /tmp/blender.tar.xz \
 && /opt/blender/blender --version

# three.js UMD (classic scripts, no CDN at runtime) for the suitability viewer
RUN mkdir -p /app/static/vendor \
 && curl -fSL "https://unpkg.com/three@${THREE_VERSION}/build/three.min.js" -o /app/static/vendor/three.min.js \
 && curl -fSL "https://unpkg.com/three@${THREE_VERSION}/examples/js/loaders/GLTFLoader.js" -o /app/static/vendor/GLTFLoader.js \
 && curl -fSL "https://unpkg.com/three@${THREE_VERSION}/examples/js/controls/OrbitControls.js" -o /app/static/vendor/OrbitControls.js

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY blender/ ./blender/
COPY static/ ./static/
COPY schemas/ ./schemas/
COPY tests/ ./tests/

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
