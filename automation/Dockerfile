FROM python:3.12-slim

WORKDIR /app

# Install cron
RUN apt-get update && apt-get install -y --no-install-recommends cron && \
    rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy pipeline code
COPY config.py rt_pipeline.py entrypoint.sh ./

# Make scripts executable
RUN chmod +x entrypoint.sh rt_pipeline.py

# Logs directory (inside container — real logs go to mounted volume)
RUN mkdir -p /app/logs

ENTRYPOINT ["./entrypoint.sh"]
