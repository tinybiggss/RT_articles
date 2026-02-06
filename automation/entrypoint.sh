#!/bin/bash
set -e

echo "============================================"
echo "  Resilient Tomorrow Pipeline — Container"
echo "============================================"
echo "  Schedule: every 6 hours"
echo "  Articles dir: /data"
echo "  Started: $(date)"
echo "============================================"

# Verify the API key is set
if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo "ERROR: ANTHROPIC_API_KEY is not set."
    echo "  Add it to your .env file or pass it via docker-compose."
    exit 1
fi

# Run once immediately on startup
echo ""
echo "→ Running initial check..."
cd /app
python3 rt_pipeline.py 2>&1 | tee -a /data/automation/logs/container.log
echo ""

# Set up the cron job (every 6 hours)
CRON_CMD="cd /app && ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY python3 rt_pipeline.py >> /data/automation/logs/container.log 2>&1"
echo "0 */6 * * * $CRON_CMD" > /etc/cron.d/rt-pipeline
chmod 0644 /etc/cron.d/rt-pipeline
crontab /etc/cron.d/rt-pipeline

echo "→ Cron job installed. Tailing logs..."
echo ""

# Start cron in foreground and tail logs so the container stays alive
cron
touch /data/automation/logs/container.log
tail -f /data/automation/logs/container.log
