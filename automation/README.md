# Resilient Tomorrow Article Pipeline

Monitors the Substack RSS feed for new Resilient Tomorrow articles, converts them to markdown, saves them to `RT_articles/`, and uses Claude to generate rich metadata for `rt_articles_knowledge_base.json`.

## Quick Start

```bash
cd RT_articles/automation
bash setup.sh
```

The setup script will:
1. Create a Python virtual environment
2. Install dependencies
3. Prompt for your Anthropic API key
4. Optionally install a cron job for automatic checks

## Usage

**Check for new articles:**
```bash
.venv/bin/python rt_pipeline.py
```

**Preview without writing anything:**
```bash
.venv/bin/python rt_pipeline.py --dry-run
```

**Re-process a specific article:**
```bash
.venv/bin/python rt_pipeline.py --force https://resilienttomorrow.substack.com/p/article-slug
```

**Backfill the 5 most recent articles:**
```bash
.venv/bin/python rt_pipeline.py --backfill 5
```

## What It Does

1. **Fetches** the Substack RSS feed
2. **Compares** against `state.json` to find new articles
3. **Converts** HTML content to clean Markdown with a consistent header
4. **Saves** as `YYYY-MM-DD_Title_Words.md` in `RT_articles/`
5. **Calls Claude** (Sonnet) to analyze the article and generate: summary, themes, key sections, article type, series info
6. **Updates** `rt_articles_knowledge_base.json` with the new entry and thematic index

## Files

| File | Purpose |
|------|---------|
| `rt_pipeline.py` | Main pipeline script |
| `config.py` | Configuration (paths, feed URL, model) |
| `requirements.txt` | Python dependencies |
| `.env` | Your Anthropic API key (not committed) |
| `state.json` | Tracks processed article GUIDs |
| `logs/` | Run logs with timestamps |
| `setup.sh` | One-time setup script |

## Configuration

Edit `config.py` to change the feed URL, Claude model, author name, or other settings. The API key lives in `.env` (never committed to git).

## Cron Management

To view your current cron job:
```bash
crontab -l | grep RT_PIPELINE
```

To remove it:
```bash
crontab -l | grep -v RT_PIPELINE_CRON | crontab -
```

To re-run setup and choose a new schedule:
```bash
bash setup.sh
```
