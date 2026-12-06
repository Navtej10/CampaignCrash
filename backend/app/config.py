import os

from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
CAMPAIGNCRASH_MODEL = os.getenv("CAMPAIGNCRASH_MODEL", "qwen-2.5-32b")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

# Mock mode is automatic whenever no API key is configured, so the frontend
# can be built and demoed before any model wiring is in place.
MOCK_MODE = not GROQ_API_KEY
DEBUG_USAGE = os.getenv("DEBUG_USAGE", "").strip() == "1"
DEV_LIGHT_MODE = os.getenv("DEV_LIGHT_MODE", "").strip() == "1"

# Per-format constraints used by CampaignBrief and rewrite length validation.
# Only include limits that are well-defined for the format; omit uncertain ones.
FORMAT_CONSTRAINTS: dict[str, dict[str, int]] = {
    "search_ad": {
        "max_headlines": 3,
        "headline_max_chars": 30,
        "max_descriptions": 2,
        "description_max_chars": 90,
    },
    "email": {
        "subject_recommended_max_chars": 60,
        "preview_recommended_max_chars": 90,
    },
    "cta_banner": {
        "recommended_max_words": 35,
    },
    "text_copy": {
        "recommended_max_words": 150,
    },
    "audio": {
        "recommended_max_words": 160,
    },
    "carousel": {
        "min_images": 2,
        "max_images": 10,
    },
}
