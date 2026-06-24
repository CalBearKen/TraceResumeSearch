FROM node:20 AS build-stage
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.10-slim AS backend-stage
WORKDIR /app
# Install system deps required for building some python packages if needed.
# Clean apt lists in the same layer to keep the image small and reduce surface.
RUN apt-get update && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root user
RUN groupadd -g 1000 appgroup && \
    useradd -u 1000 -g appgroup -m -s /bin/bash appuser

# Copy backend requirements
COPY backend/requirements.txt ./backend/
RUN pip install --default-timeout=200 --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=build-stage /app/frontend/dist ./frontend/dist

# Set permissions for appuser home and app directory
RUN chown -R appuser:appgroup /app

USER appuser
ENV PATH="/home/appuser/.local/bin:${PATH}"

WORKDIR /app/backend
EXPOSE 8000

# Install the mounted trace-sdk at runtime and start the server.
# SECURITY: no --reload in the container image. The reloader re-executes the
# source tree on any file change, turning a stray file write into code execution.
# For local hot-reload, enable it in a dev compose override, not in the image.
CMD bash -c "pip install --user -e /app/trace-engine-core[text,mcp] && uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers"

