FROM python:3.11-slim

WORKDIR /app

# Install dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages
RUN pip install --no-cache-dir \
    flask \
    flask-cors \
    requests \
    aiohttp \
    asyncio

# Copy application files
COPY thunderbird_unified_integration.py /app/

# Create user for security
RUN useradd -m -u 1000 emailprocessor && \
    chown -R emailprocessor:emailprocessor /app

USER emailprocessor

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python3 -c "import requests; requests.get('http://localhost:5000/health')"

# Default command
CMD ["python3", "thunderbird_unified_integration.py"]