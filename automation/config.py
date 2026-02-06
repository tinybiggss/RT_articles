"""
Configuration for the Resilient Tomorrow article pipeline.
"""
import os
from pathlib import Path

# --- Paths ---
# In Docker, RT_articles is mounted at /data. Locally, it's the parent of automation/.
_docker_data = Path("/data")
if _docker_data.exists() and (_docker_data / "rt_articles_knowledge_base.json").exists():
    ARTICLES_DIR = _docker_data
    AUTOMATION_DIR = _docker_data / "automation"
else:
    AUTOMATION_DIR = Path(__file__).parent
    ARTICLES_DIR = AUTOMATION_DIR.parent

KNOWLEDGE_BASE_FILE = ARTICLES_DIR / "rt_articles_knowledge_base.json"
STATE_FILE = AUTOMATION_DIR / "state.json"
LOG_DIR = AUTOMATION_DIR / "logs"

# --- RSS Feed ---
FEED_URL = "https://resilienttomorrow.substack.com/feed"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# --- Claude API ---
CLAUDE_MODEL = "claude-sonnet-4-5-20250514"
MAX_TOKENS = 4096

# --- Article Metadata ---
AUTHOR = "Mike Jones"
PUBLICATION = "Resilient Tomorrow"
PUBLICATION_URL = "https://resilienttomorrow.substack.com"

# --- Existing article types for reference ---
VALID_ARTICLE_TYPES = [
    "foundational",
    "personal narrative",
    "practical guide",
    "philosophical framework",
    "systemic critique",
    "investigative analysis",
    "action guide",
    "call to action",
    "personal essay",
    "case study",
    "project update",
    "comprehensive guide",
    "framework",
    "analysis and call to action",
]

# --- Existing thematic index categories ---
THEMATIC_CATEGORIES = [
    "community_building",
    "food_sovereignty",
    "energy_independence",
    "digital_privacy_and_AI",
    "systemic_critique",
    "practical_guides",
    "personal_narratives",
    "housing_and_displacement",
    "wealth_redefinition",
    "political_resistance",
]
