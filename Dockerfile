# Stage 1: Build Python packages and download Playwright browsers & noVNC
# Using a Debian-based image for consistency and compatibility.
#
# Build from the backend directory (requirements.txt + main.py live there):
#   docker build -f Dockerfile -t xdr-backend ./backend
# Or from repo root using this file with backend context:
#   docker build -f Dockerfile -t xdr-backend ./backend
FROM python:3.12.9-slim-bookworm AS builder

WORKDIR /app

# Install build dependencies for Python packages (gcc, g++, libpq-dev)
# and essential tools for cloning git repos.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libpq-dev \
    git curl \
    # Clean up apt caches immediately
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Upgrade pip and install core Python dependencies
COPY ./requirements.txt /app/
RUN pip install --upgrade pip "setuptools>=78.1.1" "wheel>=0.46.2"
# Install all Python dependencies, including pydantic and playwright, in the builder.
# They will install glibc-compatible binaries/wheels here.
RUN pip install --no-cache-dir -r requirements.txt  && pip install pydantic[email]==2.7.4 pydantic-core==2.18.4 --no-deps
RUN pip install ujson # Ensure ujson is installed if not in requirements.txt

# Install Playwright browsers in the builder. They will be downloaded to ~/.cache/ms-playwright.
RUN python -m playwright install chromium

# Download noVNC
RUN git clone --depth 1 --branch v1.3.0 https://github.com/novnc/noVNC.git /opt/noVNC


# Stage 2: Final runtime image (using Debian-slim for compatibility)
FROM python:3.12-slim-bookworm AS runtime

# Set environment variables for VNC and noVNC
ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:99
ENV VNC_RESOLUTION=1280x800x24
ENV VNC_PORT=5900
ENV NOVNC_PORT=6080
ENV HOME=/root
ENV TZ=UTC
# Phase 13 page worker concurrency (prefork -c). Override at runtime if needed.
ENV AUDIT_PAGE_WORKERS=4
# /api/run_audit + CDP defaults (headless background Chrome; dedicated queue)
ENV AUDIT_BROWSER_ENGINE=nodriver
ENV AUDIT_NODRIVER_HEADLESS=true
ENV AUDIT_RUN_AUDIT_QUEUE=run-audit
ENV AUDIT_RUN_AUDIT_BEACON_WAIT_S=0.7
ENV AUDIT_RUN_AUDIT_BEACON_MISS_S=0.35
ENV AUDIT_RUN_AUDIT_PROGRESS_EVERY=5
ENV AUDIT_RUN_AUDIT_SCENARIO_COMMIT_EVERY=5
# Debian chromium package path (nodriver / Chrome-looking binary)
ENV CHROME_BIN=/usr/bin/chromium
ENV BROWSER_EXECUTABLE_PATH=/usr/bin/chromium

WORKDIR /app

# Install *only* runtime system dependencies needed for Playwright, VNC/Xvfb, and Supervisor on Debian.
# This list is for Debian, not Alpine.
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Core utilities/dependencies
    git \
    curl \
    supervisor \
    bash \
    libpq-dev \
    # Xvfb, x11vnc, fluxbox (core VNC/Desktop components)
    xvfb \
    x11vnc \
    fluxbox \
    # Chromium and its core dependencies for Playwright
    chromium \
    # Other potential display/font dependencies if Chromium itself doesn't pull them all
    fonts-liberation \
    libappindicator3-1 \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcairo2 \
    libcups2 \
    libdbus-1-3 \
    libgbm1 \
    libgdk-pixbuf2.0-0 \
    libglib2.0-0 \
    libnspr4 \
    libnss3 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxi6 \
    libxrandr2 \
    libxss1 \
    libxtst6 \
    # websockify
    websockify \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    # Nodriver looks for google-chrome; Debian ships chromium
    && (test -x /usr/bin/chromium && ln -sf /usr/bin/chromium /usr/bin/google-chrome || true) \
    && (test -x /usr/bin/chromium && ln -sf /usr/bin/chromium /usr/bin/google-chrome-stable || true)

# Copy all installed Python packages from the builder stage
# This will include pydantic, playwright, and ujson, all built for glibc.
COPY --from=builder /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
# Celery / console scripts installed by pip
COPY --from=builder /usr/local/bin/ /usr/local/bin/

# Trivy 1520 still saw setuptools 70.3.0 + msgpack 1.1.2 after pip upgrade:
# COPY --from=builder leaves old *.dist-info, and ensurepip bundles the 70.3.0 wheel.
RUN pip install --no-cache-dir --upgrade --force-reinstall \
      "setuptools>=78.1.1" \
      "msgpack>=1.2.1" \
    && find /usr -depth \( \
         -name 'setuptools-70.*' -o -name 'msgpack-1.1.*' \
         -o -name 'setuptools-70*.whl' -o -name 'msgpack-1.1*.whl' \
       \) -exec rm -rf {} +

# Copy the playwright browser binaries from its default cache location
# Playwright typically installs to ~/.cache/ms-playwright
COPY --from=builder /root/.cache/ms-playwright /root/.cache/ms-playwright

# Ensure Playwright finds its browsers by setting the env var to the cache path
ENV PLAYWRIGHT_BROWSERS_PATH="/root/.cache/ms-playwright"

# Copy noVNC files
COPY --from=builder /opt/noVNC /opt/noVNC

# Copy application code
COPY ./ /app

# Embed supervisord.conf — mirrors run-backend + run-audit-worker + run-audit-beat
# Phase 13: control / discovery / page (prefork) / beat as separate processes.
# /api/run_audit consumer listens on dedicated run-audit queue (not default celery).
RUN mkdir -p /etc/supervisor/conf.d/
RUN cat <<'EOF' > /etc/supervisor/conf.d/supervisord.conf
[supervisord]
nodaemon=true
loglevel=info

[program:xvfb]
command=Xvfb :99 -screen 0 1280x800x24 -ac +extension GLX +render -noreset
autorestart=true
startretries=10
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

[program:fluxbox]
command=fluxbox -display :99
autorestart=true
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

[program:x11vnc]
# Use -nopw to disable password. Highly insecure for anything but isolated local dev.
command=x11vnc -display :99 -forever -loop -nopw -rfbport 5900 -shared -o /tmp/x11vnc.log
autorestart=true
startretries=10
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

[program:novnc_proxy]
command=bash /opt/noVNC/utils/novnc_proxy --vnc localhost:5900 --listen 6080 --web /opt/noVNC
autorestart=true
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

[program:backend_api]
command=python main.py
directory=/app
autorestart=true
priority=10
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Control plane: orchestrator + aggregate + watchdog consumer (no discovery)
[program:audit_control]
command=python -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-aggregate -l info -c 1 --pool=solo --prefetch-multiplier=1 -n audit-control@%%h
directory=/app
autorestart=true
priority=20
stopwaitsecs=60
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Discovery: CDP BFS isolated so it cannot starve control plane
[program:audit_discovery]
command=python -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-discovery -l info -c 1 --pool=solo --prefetch-multiplier=1 -n audit-discovery@%%h
directory=/app
autorestart=true
priority=20
stopwaitsecs=120
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Page workers: prefork so Celery hard time limits enforce (Linux/prod)
[program:audit_page]
command=python -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info --pool=prefork -c %(ENV_AUDIT_PAGE_WORKERS)s --prefetch-multiplier=1 -n audit-page@%%h
directory=/app
autorestart=true
priority=20
stopwaitsecs=120
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Analytics presence consumer for POST /api/run_audit (dedicated run-audit queue)
[program:audit_consumer]
command=python -m celery -A core.celery_audit_consumer.app worker -l info --pool=solo -Q %(ENV_AUDIT_RUN_AUDIT_QUEUE)s -n audit-consumer@%%h
directory=/app
autorestart=true
priority=20
stopwaitsecs=60
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Beat: schedule sweep + durable watchdog timer
[program:audit_beat]
command=python -m celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info
directory=/app
autorestart=true
priority=20
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0
EOF

# Expose ports for noVNC web interface, direct VNC connection, and your application
EXPOSE ${NOVNC_PORT} ${VNC_PORT} 8000

# Use supervisord as the entrypoint to manage all processes
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
