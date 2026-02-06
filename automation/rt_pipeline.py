#!/usr/bin/env python3
"""
Resilient Tomorrow Article Pipeline
====================================
Monitors the Substack RSS feed for new articles, converts them to markdown,
saves them to the RT_articles directory, and updates the knowledge base JSON
with Claude-generated metadata.

Usage:
    python rt_pipeline.py                  # Normal run — check for new articles
    python rt_pipeline.py --dry-run        # Preview without writing any files
    python rt_pipeline.py --force URL      # Re-process a specific article by URL
    python rt_pipeline.py --backfill N     # Process the N most recent articles regardless of state
"""

import argparse
import json
import logging
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure the automation package is importable regardless of cwd
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from config import (
    ARTICLES_DIR,
    AUTHOR,
    CLAUDE_MODEL,
    FEED_URL,
    KNOWLEDGE_BASE_FILE,
    LOG_DIR,
    MAX_TOKENS,
    PUBLICATION,
    PUBLICATION_URL,
    STATE_FILE,
    THEMATIC_CATEGORIES,
    USER_AGENT,
    VALID_ARTICLE_TYPES,
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_DIR.mkdir(parents=True, exist_ok=True)
log_file = LOG_DIR / f"pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


# ===========================================================================
# State management
# ===========================================================================

def load_state() -> dict:
    """Load the processing state (seen article GUIDs)."""
    if STATE_FILE.exists():
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"processed_guids": [], "last_run": None}


def save_state(state: dict) -> None:
    """Persist the processing state."""
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


# ===========================================================================
# RSS fetching
# ===========================================================================

def fetch_feed(feed_url: str = FEED_URL) -> list[dict]:
    """
    Fetch and parse the RSS feed. Returns a list of entry dicts.
    Substack blocks generic user-agents, so we set a browser-like one.
    """
    try:
        import feedparser
    except ImportError:
        logger.error("feedparser not installed. Run: pip install feedparser")
        sys.exit(1)

    logger.info(f"Fetching RSS feed: {feed_url}")

    # feedparser doesn't let us set headers easily, so we fetch raw XML first
    req = urllib.request.Request(feed_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw_xml = resp.read()
    except Exception as e:
        logger.error(f"Failed to fetch RSS feed: {e}")
        return []

    feed = feedparser.parse(raw_xml)

    if feed.bozo and not feed.entries:
        logger.error(f"Feed parse error: {feed.bozo_exception}")
        return []

    logger.info(f"Found {len(feed.entries)} entries in feed")
    return feed.entries


# ===========================================================================
# HTML → Markdown conversion
# ===========================================================================

def html_to_markdown(html_content: str) -> str:
    """Convert HTML article content to clean Markdown."""
    try:
        from bs4 import BeautifulSoup
        from markdownify import markdownify as md
    except ImportError:
        logger.error("Missing dependencies. Run: pip install markdownify beautifulsoup4")
        sys.exit(1)

    # Clean up the HTML first
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove Substack-specific boilerplate elements
    for el in soup.select(".subscription-widget-wrap, .footer, .post-ufi, .pencraft"):
        el.decompose()

    # Remove share/subscribe buttons
    for el in soup.find_all("a", class_="button"):
        if any(word in (el.get_text() or "").lower() for word in ["subscribe", "share", "like"]):
            el.decompose()

    cleaned_html = str(soup)

    # Convert to markdown
    markdown = md(
        cleaned_html,
        heading_style="ATX",
        bullets="-",
        strip=["script", "style", "meta"],
        newline_style="backslash",
    )

    # Clean up excessive whitespace
    markdown = re.sub(r"\n{4,}", "\n\n\n", markdown)
    markdown = re.sub(r"[ \t]+$", "", markdown, flags=re.MULTILINE)

    return markdown.strip()


# ===========================================================================
# Filename generation
# ===========================================================================

def make_filename(title: str, pub_date: datetime) -> str:
    """
    Generate a filename following the existing convention:
    YYYY-MM-DD_Title_Words_Here.md
    """
    date_str = pub_date.strftime("%Y-%m-%d")

    # Clean title for filename
    clean = title
    # Remove em-dashes and special punctuation, keep alphanumeric and spaces
    clean = re.sub(r"[—–\-]+", " ", clean)
    clean = re.sub(r"['']+", "", clean)
    clean = re.sub(r"[^\w\s]", "", clean)
    # Title case, replace spaces with underscores
    words = clean.split()
    title_part = "_".join(w.capitalize() for w in words if w)
    # Truncate if absurdly long
    if len(title_part) > 80:
        title_part = title_part[:80].rsplit("_", 1)[0]

    return f"{date_str}_{title_part}.md"


# ===========================================================================
# Article markdown assembly
# ===========================================================================

def build_article_markdown(title: str, subtitle: str | None, pub_date: datetime,
                           body_markdown: str) -> str:
    """
    Assemble the final markdown file with a header matching the existing
    article format.
    """
    lines = [f"# {title}"]

    if subtitle:
        lines.append(f"\n## {subtitle}")

    date_formatted = pub_date.strftime("%B %d, %Y").replace(" 0", " ")
    lines.append(f"\n**{AUTHOR}** · {date_formatted}")
    lines.append("\n---\n")
    lines.append(body_markdown)

    return "\n".join(lines)


# ===========================================================================
# Claude API — article analysis
# ===========================================================================

ANALYSIS_PROMPT = """You are analyzing a Resilient Tomorrow article for a knowledge base index.

Given the article below, produce a JSON object with these exact fields:

- "summary": A 2-4 sentence editorial summary. Match the tone of these examples:
  * "The article argues that true resistance against centralized power comes from building decentralized, self-organizing alternatives rather than through direct confrontation."
  * "This comprehensive playbook provides step-by-step strategies and templates for communities to resist displacement and build resilience against predatory real estate practices."

- "themes": An array of lowercase theme strings (5-10 themes). Examples: "community resilience", "energy independence", "systemic critique", "digital privacy", "mutual aid"

- "key_sections": An array of the main section headings from the article (use the actual H2/H3 headings)

- "series": Either null if standalone, or a string like "Series Name (Part X of Y)" if part of a series

- "article_type": One of these types: "foundational", "personal narrative", "practical guide", "philosophical framework", "systemic critique", "investigative analysis", "action guide", "call to action", "personal essay", "case study", "project update", "comprehensive guide", "framework", "analysis and call to action"

- "subtitle": The article's subtitle if one exists, or null

- "thematic_categories": An array of which of these existing index categories this article belongs to (choose all that apply):
  "community_building", "food_sovereignty", "energy_independence", "digital_privacy_and_AI", "systemic_critique", "practical_guides", "personal_narratives", "housing_and_displacement", "wealth_redefinition", "political_resistance"

Return ONLY valid JSON, no markdown fences, no explanation.

ARTICLE:
{article_text}
"""


def analyze_article_with_claude(article_text: str) -> dict | None:
    """Call Claude API to generate structured metadata for the article."""
    try:
        from anthropic import Anthropic
    except ImportError:
        logger.error("anthropic package not installed. Run: pip install anthropic")
        return None

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        logger.error("ANTHROPIC_API_KEY not set. Create a .env file or export it.")
        return None

    client = Anthropic(api_key=api_key)
    prompt = ANALYSIS_PROMPT.format(article_text=article_text[:25000])  # Trim if huge

    try:
        logger.info(f"Calling Claude ({CLAUDE_MODEL}) for article analysis...")
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip()

        # Strip markdown fences if Claude wraps them anyway
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)

        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse Claude response as JSON: {e}\nRaw: {raw[:500]}")
        return None
    except Exception as e:
        logger.error(f"Claude API call failed: {e}")
        return None


# ===========================================================================
# Knowledge base JSON update
# ===========================================================================

def load_knowledge_base() -> dict:
    """Load the existing knowledge base JSON."""
    with open(KNOWLEDGE_BASE_FILE, "r") as f:
        return json.load(f)


def save_knowledge_base(kb: dict) -> None:
    """Save the knowledge base JSON with consistent formatting."""
    with open(KNOWLEDGE_BASE_FILE, "w") as f:
        json.dump(kb, f, indent=2, ensure_ascii=False)
    logger.info(f"Knowledge base saved: {KNOWLEDGE_BASE_FILE}")


def get_next_article_id(kb: dict) -> int:
    """Determine the next article ID."""
    if not kb.get("articles"):
        return 1
    return max(a["id"] for a in kb["articles"]) + 1


def update_knowledge_base(kb: dict, title: str, subtitle: str | None,
                          pub_date: datetime, url: str, filename: str,
                          analysis: dict) -> dict:
    """Insert a new article entry and update thematic index."""
    new_id = get_next_article_id(kb)

    entry = {
        "id": new_id,
        "title": title,
        "subtitle": analysis.get("subtitle") or subtitle,
        "date_published": pub_date.strftime("%Y-%m-%d"),
        "url": url,
        "local_file": filename,
        "summary": analysis.get("summary", ""),
        "themes": analysis.get("themes", []),
        "key_sections": analysis.get("key_sections", []),
        "series": analysis.get("series"),
        "article_type": analysis.get("article_type", ""),
    }

    kb["articles"].append(entry)

    # Update thematic index
    thematic_cats = analysis.get("thematic_categories", [])
    for cat in thematic_cats:
        if cat in kb.get("thematic_index", {}):
            if new_id not in kb["thematic_index"][cat]:
                kb["thematic_index"][cat].append(new_id)
        else:
            # Create new category if Claude suggests one not in the existing index
            kb.setdefault("thematic_index", {})[cat] = [new_id]

    # Update publication metadata
    kb["publication"]["total_articles"] = len(kb["articles"])
    kb["publication"]["generated_date"] = datetime.now().strftime("%Y-%m-%d")

    logger.info(f"Added article #{new_id}: {title}")
    return kb


# ===========================================================================
# RSS entry parsing helpers
# ===========================================================================

def parse_pub_date(entry) -> datetime:
    """Extract publication date from an RSS entry."""
    from email.utils import parsedate_to_datetime

    if hasattr(entry, "published"):
        try:
            return parsedate_to_datetime(entry.published)
        except Exception:
            pass

    if hasattr(entry, "updated"):
        try:
            return parsedate_to_datetime(entry.updated)
        except Exception:
            pass

    logger.warning("Could not parse date, using today")
    return datetime.now(timezone.utc)


def get_article_content(entry) -> str:
    """Extract the full HTML content from an RSS entry."""
    # Substack puts full content in content:encoded (content[0].value in feedparser)
    if hasattr(entry, "content") and entry.content:
        return entry.content[0].value

    # Fallback to summary/description
    if hasattr(entry, "summary"):
        return entry.summary

    if hasattr(entry, "description"):
        return entry.description

    return ""


def get_subtitle(entry) -> str | None:
    """Try to extract subtitle from the RSS entry."""
    # Substack sometimes puts subtitle in the summary when content:encoded exists
    if hasattr(entry, "content") and entry.content and hasattr(entry, "summary"):
        summary = entry.summary or ""
        title = entry.get("title", "")
        # If the summary is short and different from title, it's likely the subtitle
        if summary and summary != title and len(summary) < 300:
            # Strip HTML tags from subtitle
            clean = re.sub(r"<[^>]+>", "", summary).strip()
            if clean and clean != title:
                return clean
    return None


# ===========================================================================
# Main pipeline
# ===========================================================================

def process_entry(entry, kb: dict, dry_run: bool = False) -> tuple[bool, str]:
    """
    Process a single RSS feed entry.
    Returns (success: bool, filename: str).
    """
    title = entry.get("title", "Untitled")
    link = entry.get("link", "")
    guid = entry.get("id", link)
    pub_date = parse_pub_date(entry)
    subtitle = get_subtitle(entry)

    logger.info(f"Processing: {title} ({pub_date.strftime('%Y-%m-%d')})")

    # --- Step 1: Convert HTML to Markdown ---
    html_content = get_article_content(entry)
    if not html_content:
        logger.warning(f"No content found for: {title}")
        return False, ""

    body_md = html_to_markdown(html_content)

    # --- Step 2: Build full markdown file ---
    full_md = build_article_markdown(title, subtitle, pub_date, body_md)
    filename = make_filename(title, pub_date)
    filepath = ARTICLES_DIR / filename

    if dry_run:
        logger.info(f"[DRY RUN] Would write: {filepath}")
        logger.info(f"[DRY RUN] Article length: {len(full_md)} chars")
    else:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_md)
        logger.info(f"Saved markdown: {filepath}")

    # --- Step 3: Analyze with Claude and update JSON ---
    analysis = analyze_article_with_claude(full_md)

    if analysis:
        if dry_run:
            logger.info(f"[DRY RUN] Would add to knowledge base:")
            logger.info(json.dumps(analysis, indent=2)[:500])
        else:
            update_knowledge_base(kb, title, subtitle, pub_date, link, filename, analysis)
    else:
        logger.warning("Claude analysis failed — article saved but JSON not updated.")
        if not dry_run:
            # Still add a minimal entry so the article isn't orphaned
            minimal = {
                "summary": "",
                "themes": [],
                "key_sections": [],
                "series": None,
                "article_type": "",
                "subtitle": subtitle,
                "thematic_categories": [],
            }
            update_knowledge_base(kb, title, subtitle, pub_date, link, filename, minimal)

    return True, filename


def main():
    parser = argparse.ArgumentParser(
        description="Resilient Tomorrow Article Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview what would happen without writing files",
    )
    parser.add_argument(
        "--force", type=str, metavar="URL",
        help="Re-process a specific article by its URL (ignores state)",
    )
    parser.add_argument(
        "--backfill", type=int, metavar="N",
        help="Process the N most recent articles regardless of state",
    )
    args = parser.parse_args()

    # Load .env if present
    try:
        from dotenv import load_dotenv
        env_file = SCRIPT_DIR / ".env"
        if env_file.exists():
            load_dotenv(env_file)
            logger.info("Loaded .env file")
    except ImportError:
        pass  # dotenv is optional if ANTHROPIC_API_KEY is already in env

    logger.info("=" * 60)
    logger.info("Resilient Tomorrow Article Pipeline — Starting")
    logger.info("=" * 60)

    # Fetch feed
    entries = fetch_feed()
    if not entries:
        logger.info("No entries found in feed. Exiting.")
        return

    # Load state and knowledge base
    state = load_state()
    kb = load_knowledge_base()
    processed_guids = set(state.get("processed_guids", []))

    # Also check existing local filenames to avoid duplicates from before state tracking
    existing_files = {f.name for f in ARTICLES_DIR.glob("*.md")}

    # Determine which entries to process
    to_process = []

    if args.force:
        # Find the specific entry by URL
        for entry in entries:
            if entry.get("link", "") == args.force or entry.get("id", "") == args.force:
                to_process.append(entry)
                break
        if not to_process:
            logger.error(f"Article not found in feed: {args.force}")
            return

    elif args.backfill:
        # Take the N most recent, sorted by date
        sorted_entries = sorted(entries, key=lambda e: parse_pub_date(e), reverse=True)
        to_process = sorted_entries[: args.backfill]
        logger.info(f"Backfill mode: processing {len(to_process)} most recent articles")

    else:
        # Normal mode: only new articles
        for entry in entries:
            guid = entry.get("id", entry.get("link", ""))
            if guid in processed_guids:
                continue

            # Also skip if the file already exists
            pub_date = parse_pub_date(entry)
            expected_file = make_filename(entry.get("title", ""), pub_date)
            if expected_file in existing_files:
                logger.info(f"Skipping (file exists): {entry.get('title', '')}")
                # Add to state so we don't check again
                processed_guids.add(guid)
                continue

            to_process.append(entry)

    if not to_process:
        logger.info("No new articles to process.")
        save_state({"processed_guids": list(processed_guids), "last_run": None})
        return

    logger.info(f"Articles to process: {len(to_process)}")

    # Process each article
    success_count = 0
    for entry in to_process:
        guid = entry.get("id", entry.get("link", ""))
        try:
            success, filename = process_entry(entry, kb, dry_run=args.dry_run)
            if success:
                success_count += 1
                if not args.dry_run:
                    processed_guids.add(guid)
        except Exception as e:
            logger.error(f"Failed to process '{entry.get('title', '')}': {e}", exc_info=True)

    # Save state and knowledge base
    if not args.dry_run:
        save_state({"processed_guids": list(processed_guids)})
        save_knowledge_base(kb)

    logger.info("=" * 60)
    logger.info(f"Pipeline complete. Processed {success_count}/{len(to_process)} articles.")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
