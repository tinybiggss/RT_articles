#!/bin/bash
# ============================================================
# Resilient Tomorrow Pipeline — Setup Script
# ============================================================
# This script:
#   1. Creates a Python virtual environment
#   2. Installs dependencies
#   3. Prompts for your Anthropic API key
#   4. Optionally sets up a cron job for scheduled checks
# ============================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
ENV_FILE="$SCRIPT_DIR/.env"
PIPELINE="$SCRIPT_DIR/rt_pipeline.py"

echo "============================================"
echo "  Resilient Tomorrow Pipeline — Setup"
echo "============================================"
echo ""

# --- Step 1: Python virtual environment ---
echo "→ Creating Python virtual environment..."
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

echo "→ Installing dependencies..."
pip install --upgrade pip -q
pip install -r "$SCRIPT_DIR/requirements.txt" -q
echo "  ✓ Dependencies installed"

# --- Step 2: API key ---
if [ -f "$ENV_FILE" ]; then
    echo ""
    echo "→ .env file already exists. Skipping API key setup."
    echo "  Edit $ENV_FILE to update your key."
else
    echo ""
    echo "→ Setting up Anthropic API key..."
    echo "  (This is needed for Claude to analyze articles and generate metadata)"
    echo ""
    read -p "  Enter your ANTHROPIC_API_KEY (or press Enter to skip): " api_key
    if [ -n "$api_key" ]; then
        echo "ANTHROPIC_API_KEY=$api_key" > "$ENV_FILE"
        chmod 600 "$ENV_FILE"
        echo "  ✓ API key saved to .env"
    else
        cp "$SCRIPT_DIR/.env.example" "$ENV_FILE"
        echo "  ⚠ Skipped. Edit $ENV_FILE before running the pipeline."
    fi
fi

# --- Step 3: Cron job (optional) ---
echo ""
echo "→ Cron job setup (optional)"
echo "  This will check the RSS feed automatically on a schedule."
echo ""
echo "  Options:"
echo "    1) Every 6 hours (recommended)"
echo "    2) Every hour"
echo "    3) Once daily (midnight)"
echo "    4) Skip — I'll run it manually"
echo ""
read -p "  Choose [1-4]: " cron_choice

CRON_CMD="cd $SCRIPT_DIR && $VENV_DIR/bin/python $PIPELINE >> $SCRIPT_DIR/logs/cron.log 2>&1"
CRON_MARKER="# RT_PIPELINE_CRON"

# Remove any existing RT pipeline cron entry
(crontab -l 2>/dev/null | grep -v "$CRON_MARKER") | crontab - 2>/dev/null || true

case "$cron_choice" in
    1)
        CRON_SCHEDULE="0 */6 * * *"
        echo "  Setting up cron: every 6 hours"
        ;;
    2)
        CRON_SCHEDULE="0 * * * *"
        echo "  Setting up cron: every hour"
        ;;
    3)
        CRON_SCHEDULE="0 0 * * *"
        echo "  Setting up cron: daily at midnight"
        ;;
    *)
        echo "  Skipping cron setup."
        CRON_SCHEDULE=""
        ;;
esac

if [ -n "$CRON_SCHEDULE" ]; then
    (crontab -l 2>/dev/null; echo "$CRON_SCHEDULE $CRON_CMD $CRON_MARKER") | crontab -
    echo "  ✓ Cron job installed"
fi

# --- Done ---
echo ""
echo "============================================"
echo "  Setup Complete!"
echo "============================================"
echo ""
echo "  Manual run:     cd $SCRIPT_DIR && .venv/bin/python rt_pipeline.py"
echo "  Dry run:        cd $SCRIPT_DIR && .venv/bin/python rt_pipeline.py --dry-run"
echo "  Force article:  cd $SCRIPT_DIR && .venv/bin/python rt_pipeline.py --force <URL>"
echo "  Backfill:       cd $SCRIPT_DIR && .venv/bin/python rt_pipeline.py --backfill 5"
echo ""
echo "  Logs:           $SCRIPT_DIR/logs/"
echo "  Config:         $SCRIPT_DIR/config.py"
echo "  API Key:        $SCRIPT_DIR/.env"
echo ""
