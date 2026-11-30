import re
from app.models import Persona

# Platform context applied uniformly to every persona during reaction generation.
PLATFORM_CONTEXT: dict[str, str] = {
    "instagram_feed": (
        "Seen in an Instagram Feed while thumb-scrolling between friends' posts and Reels; "
        "visual hierarchy and the first line of caption decide within 1.5 seconds whether you stop."
    ),
    "instagram_story": (
        "Seen in Instagram Stories; you tap through stories in under a second unless the first "
        "frame/hook stops your thumb immediately."
    ),
    "facebook_feed": (
        "Seen in a Facebook Feed mixed with family updates and news; you skim fast and distrust "
        "anything that looks like clickbait or vague engagement bait."
    ),
    "youtube": (
        "Seen on YouTube (pre-roll, in-feed, or thumbnail); you have your finger on 'Skip Ad' "
        "or are scanning thumbnails for clear, non-clickbait value."
    ),
    "google_search": (
        "Seen in Google Search results stacked directly next to 3-4 competing ads and organic "
        "results; judged almost entirely on specificity, numbers, and intent match."
    ),
    "email_inbox": (
        "Seen in a crowded email inbox; subject line and preview text are a separate gate before "
        "you ever open the message, and you delete generic promos on sight."
    ),
    "linkedin_feed": (
        "Seen in a LinkedIn Feed between work updates and industry posts; you evaluate on "
        "professional credibility, concrete ROI, and are put off by empty buzzwords."
    ),
    "other": (
        "Seen in a busy digital feed or page alongside competing content; you give it at most a "
        "2-second glance before deciding whether to engage."
    ),
}


# Fixed contrast personas always included alongside generated audience personas and off_target.
FIXED_CONTRAST_PERSONAS: list[Persona] = [
    Persona(
        id="claim_skeptic",
        name="Claim skeptic",
        kind="contrast",
        description=(
            "Immediately distrusts superlatives like 'best', '#1', 'guaranteed', "
            "or 'proven' unless backed by specific numbers, methodology, or verifiable proof."
        ),
        age=42,
        situation="Skimming during lunch, hyper-alert to marketing hype",
        device="Desktop browser",
        mood="Analytical and cynical",
        prior_experience="Familiar with category marketing tropes and inflated claims",
        motivation="See concrete evidence or specific mechanics rather than adjectives",
        skepticism_trigger="Words like 'best', '#1', 'guaranteed', or vague percentages without a source",
        language_region="English (General)",
    ),
    Persona(
        id="competitor_loyalist",
        name="Competitor loyalist",
        kind="contrast",
        description=(
            "Already uses and likes an established alternative; asks 'why would I switch "
            "from what I already use?' and needs a clear differentiation or switching incentive."
        ),
        age=35,
        situation="Seeing the ad while already satisfied with a competing product",
        device="Mobile phone",
        mood="Indifferent unless shown a clear edge",
        prior_experience="Active daily user of a well-known competitor",
        motivation="Only switch if there is a clear, low-friction advantage over current tool",
        skepticism_trigger="Generic benefits that their current product already does",
        language_region="English (General)",
    ),
]


def build_language_lens_persona(target_audience: str) -> Persona:
    """Build the language_lens contrast persona parameterized by the audience's region/language."""
    audience_hint = target_audience.strip() or "general global audience"
    return Persona(
        id="language_lens",
        name="Language & local-trust lens",
        kind="contrast",
        description=(
            f"Non-native or regional reader evaluating from the context of '{audience_hint}'. "
            "Mobile-first, reads literally, tripped up by idioms/slang, and looks for local "
            "trust signals (currency, regional availability, clear plain phrasing)."
        ),
        age=29,
        situation=f"Reading on mobile while commuting, evaluating fit for ({audience_hint})",
        device="Mid-range Android phone on cellular data",
        mood="Focused, literal reader",
        prior_experience="Uses mobile-first tools; cautious of foreign/unfamiliar brands",
        motivation="Verify it works in their region/language with clear, literal terms",
        skepticism_trigger="Idioms, US-centric assumptions, missing currency/region clarity, dense text",
        language_region=f"Non-native / regional lens ({audience_hint})",
    )


# Backward-compatible alias for any callers importing DEFAULT_PERSONAS.
DEFAULT_PERSONAS: list[Persona] = FIXED_CONTRAST_PERSONAS + [build_language_lens_persona("")]


# ---------------------------------------------------------------------------
# Age-band derivation & unique identity enforcement
# ---------------------------------------------------------------------------

def _split_age_range(min_age: int, max_age: int) -> list[str]:
    """Split [min_age, max_age] into 2 or 3 contiguous age bands."""
    if max_age < min_age:
        min_age, max_age = max_age, min_age
    span = max_age - min_age + 1
    if span <= 4:
        return [f"{min_age}-{max_age}"]
    num_bands = 2 if span <= 8 else 3
    step = span // num_bands
    rem = span % num_bands
    bands: list[str] = []
    cur = min_age
    for idx in range(num_bands):
        size = step + (1 if idx < rem else 0)
        end = min(max_age, cur + size - 1)
        bands.append(f"{cur}-{end}")
        cur = end + 1
    return bands


def derive_age_bands(
    target_audience: str,
    ad_text: str = "",
    objective: str = "",
) -> tuple[list[str], str | None]:
    """Derive 2-3 age bands from target_audience, or infer from ad/objective with an assumption note."""
    text = (target_audience or "").strip()
    range_match = re.search(r"\b(\d{2})\s*(?:-|–|to)\s*(\d{2})\b", text, re.IGNORECASE)
    if range_match:
        lo = max(16, min(90, int(range_match.group(1))))
        hi = max(16, min(90, int(range_match.group(2))))
        return _split_age_range(lo, hi), None

    plus_match = re.search(r"\b(\d{2})\s*\+", text)
    if plus_match:
        lo = max(16, min(80, int(plus_match.group(1))))
        hi = min(85, lo + 25)
        return _split_age_range(lo, hi), None

    combined = f"{text} {ad_text} {objective}".lower()
    if any(k in combined for k in ("student", "college", "university", "gen z", "campus")):
        lo, hi = 18, 24
        reason = "student/early-career cues in the campaign"
    elif any(k in combined for k in ("retiree", "senior", "pension", "65+", "medicare")):
        lo, hi = 55, 70
        reason = "senior/retiree cues in the campaign"
    elif any(k in combined for k in ("executive", "enterprise", "founder", "vp", "b2b", "director")):
        lo, hi = 30, 50
        reason = "B2B/leadership cues in the campaign"
    else:
        lo, hi = 24, 45
        reason = "general adult consumer cues"

    bands = _split_age_range(lo, hi)
    assumption = (
        f"Target audience omitted an age range; inferred {lo}–{hi} ({', '.join(bands)}) from {reason}."
    )
    return bands, assumption


def age_band_midpoint(band: str) -> int:
    m = re.match(r"(\d+)\s*-\s*(\d+)", band.strip())
    if m:
        return (int(m.group(1)) + int(m.group(2))) // 2
    return 30


_REGIONAL_NAME_POOLS: list[tuple[tuple[str, ...], list[str]]] = [
    (("spanish", "latam", "mexico", "bilingual", "hispanic"), [
        "Carlos Mendez", "Lucia Morales", "Mateo Rivera", "Elena Vargas", "Diego Navarro",
    ]),
    (("india", "hindi", "south asian", "bengali", "tamil"), [
        "Priya Nair", "Arjun Mehta", "Kavita Rao", "Rohan Kulkarni", "Ananya Iyer",
    ]),
    (("uk", "british", "london", "england"), [
        "Oliver Bennett", "Hannah Gallagher", "George Whitaker", "Amelia Clarke", "Theo Pritchard",
    ]),
    (("canada", "canadian", "toronto"), [
        "Nadia Tremblay", "Ethan Moreau", "Chloe Bouchard", "Owen Fraser", "Maya Gagnon",
    ]),
    (("east asian", "chinese", "japanese", "korean", "singapore"), [
        "Kenji Sato", "Mei-Ling Zhou", "Min-Jun Park", "Yuki Takahashi", "Rachel Lim",
    ]),
    (("africa", "nigeria", "kenya", "ghana"), [
        "Chinedu Eze", "Amina Mensah", "Tunde Adeyemi", "Zainab Kamau", "Kofi Boateng",
    ]),
]

_DEFAULT_NAME_POOL: list[str] = [
    "Jordan Vance", "Taylor Brooks", "Samira Haddad", "Marcus Lindqvist",
    "Nora Kowalski", "Devon Mercer", "Claire O'Connor", "Rafael Silva",
    "Hannah Kim", "Daniel Ortiz",
]


def _pick_pool_for_region(language_region: str | None) -> list[str]:
    region_lower = (language_region or "").lower()
    for keywords, pool in _REGIONAL_NAME_POOLS:
        if any(kw in region_lower for kw in keywords):
            return pool + _DEFAULT_NAME_POOL
    return _DEFAULT_NAME_POOL


def infer_primary_region(ad_text: str, target_audience: str = "") -> tuple[str, str]:
    """Infer primary region and an assumption note from currency, regulator, or language cues."""
    combined = f"{ad_text} {target_audience}"
    lower = combined.lower()

    if "₹" in combined or "inr" in lower or any(k in lower for k in ("sebi", "rbi", "upi", "india", "indian")):
        return "India", "Assuming India: ad/audience references ₹/INR or Indian cues"
    if "£" in combined or "gbp" in lower or any(k in lower for k in ("fca", "nhs", "uk ", "u.k.", "british", "london")):
        return "UK", "Assuming UK: ad/audience references £/GBP or UK cues"
    if "€" in combined or "eur" in lower or any(k in lower for k in ("gdpr", "sepa", "eu ", "europe")):
        return "Europe", "Assuming Europe: ad/audience references €/EUR or EU cues"
    if "cad" in lower or any(k in lower for k in ("canada", "canadian", "toronto")):
        return "Canada", "Assuming Canada: ad/audience references CAD or Canadian cues"
    if "$" in combined or "usd" in lower or any(k in lower for k in ("sec", "fdic", "irs", "401k", "us ", "u.s.", "american")):
        cue = "$" if "$" in combined else "USD/US cues"
        return "US", f"Assuming US: ad uses {cue}"
    return "US", "Assuming US: default primary market (no regional currency or regulator specified)"


def _first_name(full_name: str) -> str:
    parts = (full_name or "").strip().split()
    return parts[0].lower() if parts else ""


def ensure_unique_persona_identities(personas: list[Persona]) -> list[Persona]:
    """Enforce unique persona_id and unique FIRST names (case-insensitive) across all personas."""
    seen_ids: set[str] = set()
    seen_first_names: set[str] = set()
    result: list[Persona] = []

    for idx, p in enumerate(personas):
        pid = (p.id or f"persona_{idx + 1}").strip()
        if pid in seen_ids:
            suffix = 2
            while f"{pid}_{suffix}" in seen_ids:
                suffix += 1
            pid = f"{pid}_{suffix}"
        seen_ids.add(pid)

        name = (p.name or f"Persona {idx + 1}").strip()
        first = _first_name(name)
        if not first or first in seen_first_names:
            pool = _pick_pool_for_region(p.language_region)
            replacement = next(
                (cand for cand in pool if _first_name(cand) not in seen_first_names),
                None,
            )
            if replacement:
                name = replacement
            else:
                name = f"{name} {idx + 1}"
            first = _first_name(name)
        seen_first_names.add(first)

        if pid != p.id or name != p.name:
            result.append(p.model_copy(update={"id": pid, "name": name}))
        else:
            result.append(p)

    return result
