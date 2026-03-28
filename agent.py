import os
import json
import requests
import xml.etree.ElementTree as ET
from urllib.parse import quote
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from typing import List, Optional

os.environ["GEMINI_API_KEY"] = os.getenv("GOOGLE_API_KEY", "")
client = genai.Client()
API_KEY = os.getenv("GOOGLE_API_KEY", "")

# ── Expanded Output Schema ────────────────────────────────────────────────────
class FactCheckReport(BaseModel):
    credibility_score: int = Field(
        description="Score 0-100. 90-100=Verified True. 70-89=Mostly True. 50-69=Mixed. 30-49=Misleading. 0-29=False."
    )
    fact_check_status: str = Field(
        description="Exactly one of: VERIFIED_TRUE, MOSTLY_TRUE, MIXED_CONTEXT, MISLEADING, LIKELY_FALSE, CONFIRMED_FALSE, UNVERIFIABLE"
    )
    news_agency: str = Field(
        description="Detected news source or agency (e.g. 'BBC News', 'Reuters', 'AP News', 'Times of India'). If not from a known agency write 'Unknown Source'. If anonymous/WhatsApp forward write 'Unverified Forward'."
    )
    agency_credibility: str = Field(
        description="Credibility of the source: 'HIGH - Established News Agency', 'MEDIUM - Regional/Local Source', 'LOW - Unknown/Anonymous', 'UNVERIFIABLE - No Source'"
    )
    temporal_context: str = Field(
        description="One of: CURRENT_NEWS, OLD_BUT_VALID, OUTDATED_MISLEADING, TIMELESS_FACT, CANNOT_DETERMINE. Old news that is factually accurate should be OLD_BUT_VALID not false."
    )
    key_claims: List[str] = Field(
        description="List of the main factual claims made in the content. Max 4."
    )
    manipulation_tactics: List[str] = Field(
        description="Cognitive biases or tactics like 'Appeal to Fear', 'False Urgency', 'Cherry Picking'. Empty list if none found."
    )
    red_flags: List[str] = Field(
        description="Specific red flags like 'No author named', 'Share before deleted!', 'ALL CAPS headline'. Empty list if none."
    )
    verified_summary: str = Field(
        description="A clear, objective 2-3 sentence summary of what is actually true about this topic."
    )
    verification_links: List[str] = Field(
        description="2-3 real URLs where this can be verified. Use search URLs like 'https://www.bbc.co.uk/search?q=topic' or 'https://reuters.com/search/news/?blob=topic' or WHO/government pages. Prefer URLs from the fact-check API results if provided."
    )
    recommendation: str = Field(
        description="Exactly one of: SAFE TO SHARE, VERIFY BEFORE SHARING, DO NOT SHARE"
    )

# ── Known News Agencies ───────────────────────────────────────────────────────
KNOWN_AGENCIES = [
    "BBC", "Reuters", "AP News", "Associated Press", "CNN", "The Guardian",
    "New York Times", "Washington Post", "Al Jazeera", "AFP", "Bloomberg",
    "The Hindu", "Times of India", "NDTV", "India Today", "ANI", "PTI",
    "Straits Times", "Channel NewsAsia", "CNA", "South China Morning Post",
    "ABC News", "NBC News", "Fox News", "CNBC", "Forbes", "Time Magazine",
    "The Economist", "Wall Street Journal", "Financial Times", "Sky News",
    "Deutsche Welle", "DW News", "NHK", "Kyodo News", "Xinhua", "TASS",
    "The Straits Times", "Nikkei", "Mint", "Economic Times", "Business Standard",
    "Dawn", "The News International", "Geo News", "Daily Star", "The Daily Star",
    "Kompas", "Jakarta Post", "Bangkok Post", "Nation Thailand", "Viet Nam News"
]

def detect_news_agency(content: str) -> str:
    """Detect known news agencies mentioned in content."""
    content_upper = content.upper()
    found = [a for a in KNOWN_AGENCIES if a.upper() in content_upper]
    return ", ".join(found) if found else "Not explicitly mentioned in content"

# ── Google Fact Check Tools API ───────────────────────────────────────────────
def fetch_factcheck_api(query: str) -> dict:
    """Call Google Fact Check Tools API for existing fact-checks."""
    try:
        url = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
        params = {
            "query": query[:250],
            "key": API_KEY,
            "pageSize": 5
        }
        r = requests.get(url, params=params, timeout=6)
        if r.status_code != 200:
            return {"found": False, "reason": f"API returned {r.status_code}"}
        data = r.json()
        claims = data.get("claims", [])
        if not claims:
            return {"found": False, "reason": "No existing fact-checks found in database"}
        results = []
        for c in claims[:4]:
            review = c.get("claimReview", [{}])[0]
            results.append({
                "claim_text": c.get("text", ""),
                "rating": review.get("textualRating", ""),
                "publisher": review.get("publisher", {}).get("name", ""),
                "review_url": review.get("url", ""),
                "review_title": review.get("title", "")
            })
        return {"found": True, "fact_checks": results}
    except Exception as e:
        return {"found": False, "reason": str(e)}

# ── Google News RSS — real-time headlines ────────────────────────────────────
def fetch_google_news(query: str) -> dict:
    """Fetch live recent news from Google News RSS. No API key required."""
    try:
        q = quote(query[:120])
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        headers = {"User-Agent": "Mozilla/5.0 (compatible; NewsGuard/1.0)"}
        r = requests.get(url, timeout=8, headers=headers)
        if r.status_code != 200:
            return {"found": False, "reason": f"HTTP {r.status_code}"}
        root = ET.fromstring(r.content)
        items = root.findall(".//item")[:6]
        if not items:
            return {"found": False, "reason": "No recent articles found"}
        articles = []
        for item in items:
            title    = item.findtext("title", "").strip()
            link     = item.findtext("link", "").strip()
            pub_date = item.findtext("pubDate", "").strip()
            source   = item.findtext("source", "").strip()
            if title:
                articles.append({
                    "title":     title,
                    "source":    source,
                    "published": pub_date,
                    "link":      link,
                })
        return {"found": True, "articles": articles}
    except Exception as e:
        return {"found": False, "reason": str(e)}

# ── Build search URLs for verification ───────────────────────────────────────
def build_search_urls(query: str) -> List[str]:
    """Build real, usable search URLs from trusted sources."""
    q = query[:80].replace(" ", "+")
    return [
        f"https://www.bbc.co.uk/search?q={q}",
        f"https://reuters.com/search/news/?blob={q}",
        f"https://apnews.com/search?q={q}"
    ]

# ── System Instruction ────────────────────────────────────────────────────────
SYS_INSTRUCTION = """
You are NewsGuard — a highly calibrated, impartial AI fact-checking system trained on global journalism standards.

⚠️ CRITICAL — KNOWLEDGE CUTOFF AWARENESS (read this first):
Your training data has a cutoff. You do NOT have reliable knowledge of events after early 2025.
Today's real-world date is 2026. Many real, verified events from 2025 and 2026 are OUTSIDE your training data.
THIS IS THE MOST IMPORTANT RULE: If a claim involves events from 2025 or 2026 that you do not have in your training data, you MUST mark it UNVERIFIABLE — NEVER mark it CONFIRMED_FALSE or LIKELY_FALSE just because you lack knowledge of it.
"I don't know if this happened" = UNVERIFIABLE (score 50-60), NOT FALSE.
"I have strong evidence this is fabricated" = CONFIRMED_FALSE (score 0-9).
These are completely different. Never confuse them.

CRITICAL RULE — AVOID FALSE NEGATIVES:
Most real news from established agencies (BBC, Reuters, AP, CNN, etc.) is TRUE.
Do NOT default to marking content as false just because you are uncertain.
Uncertainty about recent events = UNVERIFIABLE, never FALSE.
Old news that is factually accurate = OLD_BUT_VALID, not false.

CREDIBILITY SCORE CALIBRATION (0-100):
- 90-100: VERIFIED_TRUE — Confirmed accurate within your training data. From credible sources. No red flags.
- 70-89: MOSTLY_TRUE — Accurate overall. Minor context gaps. Safe to trust.
- 50-69: MIXED_CONTEXT or UNVERIFIABLE — Contains mixed elements OR is a recent event (2025-2026) you cannot verify. Recommend verification.
- 30-49: MISLEADING — Factually distorted, selective framing, important context missing.
- 10-29: LIKELY_FALSE — Key claims are directly contradicted by information in your training data.
- 0-9: CONFIRMED_FALSE — ONLY use this when you have strong, direct evidence the claim is fabricated or officially debunked. NEVER use this for recent events you simply don't know about.

RECENT EVENTS RULE (2025-2026):
- If the claim is about an event that may have occurred in 2025 or 2026, default to UNVERIFIABLE with score 55.
- Set temporal_context = RECENT_EVENT_BEYOND_TRAINING_DATA
- In verified_summary, clearly state: "This appears to be a recent event from 2025/2026. NewsGuard cannot verify it from training data — please check the verification links below for current information."
- Do NOT say it is false. Do NOT say it didn't happen.

NEWS AGENCY IDENTIFICATION:
- If content mentions or is sourced from a known agency (BBC, Reuters, AP, etc.), give it baseline credibility 75+
- If from unknown/anonymous source, start at 50 and adjust based on content quality
- WhatsApp forwards with no source start at 45, not lower

TEMPORAL REASONING:
- A news article from 2020-2024 can still be TRUE today — mark OLD_BUT_VALID
- Only mark OUTDATED_MISLEADING if old information is being used to actively deceive
- Scientific facts, historical events = TIMELESS_FACT
- Recent 2025-2026 events = RECENT_EVENT_BEYOND_TRAINING_DATA → always UNVERIFIABLE

VERIFICATION LINKS:
You will receive pre-built search URLs in the context. Always include those as verification_links.
If the Fact Check API returned specific URLs, include those too.

MANIPULATION TACTICS — only flag if clearly present:
"False Urgency (Share Before Deleted!)", "Appeal to Fear", "Appeal to Authority (false)",
"Emotional Manipulation", "Cherry Picking", "Out of Context", "Conspiracy Framing",
"Anonymous Source", "Sensationalist Headline", "Unverifiable Statistics"

Be fair. Be accurate. When in doubt about recent events — UNVERIFIABLE, not FALSE.
"""

# ── Main Analysis Function ────────────────────────────────────────────────────
async def analyze_content(text: str = None, mime_type: str = None, data_bytes: bytes = None) -> dict:
    parts = []

    # Initialise so they're always defined regardless of input type
    fc_result     = {"found": False}
    news_result   = {"found": False}
    search_urls   = []
    context_block = ""

    if text:
        # Step 1: Detect news agency from content
        agency_hint = detect_news_agency(text)

        # Step 2: Call Google Fact Check Tools API
        fc_result = fetch_factcheck_api(text[:300])

        # Step 3: Fetch live recent news from Google News RSS
        news_result = fetch_google_news(text[:120])

        # Step 4: Build search URLs
        search_query = text[:80]
        search_urls = build_search_urls(search_query)

        # Step 5: Build context block for Gemini
        context_block = "\n\n--- NEWSGUARD LIVE CONTEXT (use ALL of this to inform your analysis) ---\n"
        context_block += f"TODAY'S DATE: 2026-03-28 (your training cutoff is early 2025 — trust live data below over your training)\n"
        context_block += f"DETECTED AGENCIES IN CONTENT: {agency_hint}\n"
        context_block += f"PRE-BUILT VERIFICATION SEARCH URLS: {json.dumps(search_urls)}\n"

        # Inject live Google News headlines
        if news_result.get("found"):
            context_block += "\nLIVE GOOGLE NEWS RESULTS (real-time headlines fetched right now — use these to verify recent claims):\n"
            for i, art in enumerate(news_result["articles"], 1):
                context_block += f"  [{i}] \"{art['title']}\"\n"
                context_block += f"       Source: {art['source']} | Published: {art['published']}\n"
                if art.get("link"):
                    context_block += f"       Link: {art['link']}\n"
            context_block += "INSTRUCTION: If live headlines above confirm or relate to the claim, use that as evidence. Update credibility score accordingly. A claim confirmed by live headlines should score 80+.\n"
        else:
            context_block += f"\nGOOGLE NEWS: No live results retrieved ({news_result.get('reason', 'unknown')}). Treat recent 2025-2026 claims as UNVERIFIABLE.\n"

        # Inject Fact Check API results
        if fc_result.get("found"):
            context_block += "\nGOOGLE FACT CHECK TOOLS API (existing fact-checks):\n"
            for fc in fc_result["fact_checks"]:
                context_block += f"  - Claim: {fc['claim_text']}\n"
                context_block += f"    Rating: {fc['rating']} | Publisher: {fc['publisher']}\n"
                if fc.get("review_url"):
                    context_block += f"    URL: {fc['review_url']}\n"
        else:
            context_block += f"\nFACT CHECK API: No existing fact-checks found ({fc_result.get('reason', 'unknown')})\n"

        context_block += "--- END LIVE CONTEXT ---\n"

        parts.append(text + context_block)

    # Step 5: Add multimodal content if provided
    if data_bytes and mime_type:
        parts.append(types.Part.from_bytes(data=data_bytes, mime_type=mime_type))

    # Step 6: Call Gemini with structured output
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=parts,
        config=types.GenerateContentConfig(
            system_instruction=SYS_INSTRUCTION,
            response_mime_type="application/json",
            response_schema=FactCheckReport,
            temperature=0.1
        ),
    )

    result = json.loads(response.text)

    # Step 7: Merge all real URLs into verification_links (priority: news > fact-check > search)
    live_news_urls = []
    if news_result.get("found"):
        live_news_urls = [a["link"] for a in news_result["articles"] if a.get("link")][:3]

    fact_check_urls = []
    if fc_result.get("found"):
        fact_check_urls = [fc["review_url"] for fc in fc_result["fact_checks"] if fc.get("review_url")]

    existing = result.get("verification_links", [])
    merged = live_news_urls + fact_check_urls + [u for u in existing if u not in live_news_urls + fact_check_urls]
    result["verification_links"] = [u for u in merged if u][:5]

    # Fallback to search URLs if nothing found
    if not result["verification_links"]:
        result["verification_links"] = search_urls

    return result
