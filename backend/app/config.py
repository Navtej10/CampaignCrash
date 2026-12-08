import os

from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


# Provider selection
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower() or "groq"
LLM_FALLBACK = os.getenv("LLM_FALLBACK", "none").strip().lower() or "none"

# Groq config
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
CAMPAIGNCRASH_MODEL = os.getenv("CAMPAIGNCRASH_MODEL", "qwen-2.5-32b").strip()

# Gemini / Gemma config
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMMA_MODEL = os.getenv("GEMMA_MODEL", "gemma-4-31b-it").strip() or "gemma-4-31b-it"
ALLOW_NON_GEMMA = os.getenv("ALLOW_NON_GEMMA", "").strip() == "1"
GEMINI_TIMEOUT_SECONDS = _float_env("GEMINI_TIMEOUT_SECONDS", 60.0)

ALLOWED_GEMMA_MODELS: frozenset[str] = frozenset(
    {
        "gemma-4-31b-it",
        "gemma-4-26b-a4b-it",
        "gemma-3-27b-it",
        "gemma-3-12b-it",
        "gemma-3-4b-it",
        "gemma-3-1b-it",
        "gemma-3n-e4b-it",
        "gemma-3n-e2b-it",
    }
)

# Rate governor config (free-tier protection)
GEMINI_RPM = _int_env("GEMINI_RPM", 10)
GEMINI_TPM = _int_env("GEMINI_TPM", 10000)
GEMINI_RPD = _int_env("GEMINI_RPD", 800)
GEMINI_MAX_CONCURRENCY = _int_env("GEMINI_MAX_CONCURRENCY", 2)
GEMINI_MAX_WAIT_SECONDS = _float_env("GEMINI_MAX_WAIT_SECONDS", 90.0)
GEMINI_MAX_CALLS_PER_RUN = _int_env("GEMINI_MAX_CALLS_PER_RUN", 40)
GEMINI_IMAGE_TOKEN_ESTIMATE = _int_env("GEMINI_IMAGE_TOKEN_ESTIMATE", 1200)
USAGE_DB_PATH = os.getenv("USAGE_DB_PATH", "./data/usage.db").strip() or "./data/usage.db"

# Per-client IP rate limits for public deployment
MAX_RUNS_PER_IP_HOUR = _int_env("MAX_RUNS_PER_IP_HOUR", 3)
MAX_RUNS_PER_IP_DAY = _int_env("MAX_RUNS_PER_IP_DAY", 10)

# Server & CORS
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]


def is_mock_mode() -> bool:
    explicit = os.getenv("MOCK_MODE", "").strip()
    if explicit == "1":
        return True
    if explicit == "0":
        return False
    if LLM_PROVIDER == "gemini":
        return not GEMINI_API_KEY
    return not GROQ_API_KEY


# Mock mode is automatic whenever no API key is configured for the active provider,
# or when MOCK_MODE=1 is set explicitly.
MOCK_MODE = is_mock_mode()
DEBUG_USAGE = os.getenv("DEBUG_USAGE", "").strip() == "1"
DEV_LIGHT_MODE = os.getenv("DEV_LIGHT_MODE", "").strip() == "1"

# Image limits
MAX_CAROUSEL_IMAGES = 8
MAX_LANDING_PAGE_IMAGES = 3
MAX_VIDEO_FRAMES = 8
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB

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
        "max_images": MAX_CAROUSEL_IMAGES,
    },
}
