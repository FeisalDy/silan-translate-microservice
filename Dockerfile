# Use a slim Python base
FROM python:3.9-slim

# Prevent Python from buffering stdout/stderr
ENV PYTHONUNBUFFERED=1

# Set working directory for your app
WORKDIR /app

# Copy dependency file first for caching
COPY requirements.txt .

# Create venv in a separate path (outside /app)
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# Ensure the virtual environment’s bin directory is prioritized
ENV PATH="/opt/venv/bin:$PATH"

# Copy the rest of the code (for prod builds)
COPY . .

# Default command (can be overridden in docker-compose)
CMD ["python", "examples/NovelTranslation/redis_queue_worker.py"]
