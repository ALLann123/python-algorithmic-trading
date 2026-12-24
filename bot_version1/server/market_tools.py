
import os
import json
import logging
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from dotenv import load_dotenv
from fastmcp import FastMCP


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

mcp = FastMCP("Forex Intelligence Server")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

CACHE_FILE = DATA_DIR / "forex_factory_calendar.json"

FRED_API_KEY = os.getenv("FRED_API_KEY")

FOREX_FACTORY_URL = (
    "https://nfs.faireconomy.media/"
    "ff_calendar_thisweek.json"
)

FRED_URL = "https://api.stlouisfed.org/fred"

FED_RSS_URLS = {
    "monetary_policy":
        "https://www.federalreserve.gov/feeds/press_monetary.xml",

    "speeches":
        "https://www.federalreserve.gov/feeds/speeches.xml",

    "testimony":
        "https://www.federalreserve.gov/feeds/testimony.xml"
}

NY_TZ = ZoneInfo("America/New_York")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("forex-intelligence")


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def utc_now():
    return datetime.now(timezone.utc)


def is_cache_valid(max_age_minutes=60):

    if not CACHE_FILE.exists():
        return False

    modified = datetime.fromtimestamp(
        CACHE_FILE.stat().st_mtime,
        tz=timezone.utc
    )

    age = utc_now() - modified

    return age < timedelta(minutes=max_age_minutes)


def load_cached_calendar():

    with open(CACHE_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_cached_calendar(data):

    with open(CACHE_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


# --------------------------------------------------
# TOOL 1: FOREX FACTORY ECONOMIC CALENDAR
# --------------------------------------------------

@mcp.tool
async def get_forex_factory_calendar(
    impact_filter: str = "all"
):
    """
    Retrieve Forex Factory's current weekly economic
    calendar export.

    impact_filter can be:
    all, high, medium, or low.

    Returns event time, currency, impact, actual,
    forecast and previous values where available.

    The weekly export is cached for 60 minutes.
    """

    if impact_filter.lower() not in [
        "all", "high", "medium", "low"
    ]:
        return {
            "error": "Invalid impact_filter"
        }

    try:

        if is_cache_valid():

            logger.info("Using cached Forex Factory calendar")

            data = load_cached_calendar()

            cache_status = "cached"

        else:

            logger.info("Downloading Forex Factory calendar")

            headers = {
                "User-Agent": "ForexIntelligenceResearch/1.0"
            }

            async with httpx.AsyncClient(
                timeout=25,
                follow_redirects=True
            ) as client:

                response = await client.get(
                    FOREX_FACTORY_URL,
                    headers=headers
                )

                response.raise_for_status()

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "json" not in content_type:
                    raise ValueError(
                        "Forex Factory did not return JSON. "
                        "Check whether the export request was denied."
                    )

                data = response.json()

            if not isinstance(data, list):
                raise ValueError(
                    "Unexpected calendar response format"
                )

            save_cached_calendar(data)

            cache_status = "fresh"

        # Filter the requested impact level.
        events = []

        for event in data:

            impact = str(
                event.get("impact", "")
            ).strip().lower()

            currency = str(
                event.get("country", "")
            ).strip().upper()

            # Our first version focuses on USD events.
            if currency not in ["USD", "ALL"]:
                continue

            if (
                impact_filter.lower() != "all"
                and impact != impact_filter.lower()
            ):
                continue

            events.append({
                "date": event.get("date"),
                "currency": currency,
                "title": event.get("title"),
                "impact": impact,
                "actual": event.get("actual"),
                "forecast": event.get("forecast"),
                "previous": event.get("previous"),
                "source": "Forex Factory",
                "url": "https://www.forexfactory.com/calendar"
            })

        return {
            "source": "Forex Factory",
            "cache_status": cache_status,
            "retrieved_at": utc_now().isoformat(),
            "count": len(events),
            "events": events
        }

    except Exception as exc:

        logger.exception("Forex Factory error")

        # Never disguise a failed download as an empty calendar.
        return {
            "source": "Forex Factory",
            "error": str(exc),
            "events": None
        }


# --------------------------------------------------
# TOOL 2: FRED TREASURY YIELDS
# --------------------------------------------------

@mcp.tool
async def get_fred_treasury_yields():
    """
    Retrieve the latest available US 2-year and
    10-year Treasury yields from FRED.

    DGS2 = 2-year Treasury yield.
    DGS10 = 10-year Treasury yield.
    """

    if not FRED_API_KEY:
        return {
            "error": "FRED_API_KEY is missing"
        }

    series_ids = ["DGS2", "DGS10"]

    results = {}

    try:

        async with httpx.AsyncClient(
            timeout=20
        ) as client:

            for series_id in series_ids:

                params = {
                    "series_id": series_id,
                    "api_key": FRED_API_KEY,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": 10
                }

                response = await client.get(
                    f"{FRED_URL}/series/observations",
                    params=params
                )

                response.raise_for_status()

                observations = response.json().get(
                    "observations", []
                )

                valid = [
                    item for item in observations
                    if item.get("value") not in [".", None]
                ]

                if valid:

                    latest = valid[0]

                    results[series_id] = {
                        "date": latest["date"],
                        "value_percent": float(
                            latest["value"]
                        )
                    }

                else:

                    results[series_id] = None

        return {
            "source": "FRED",
            "retrieved_at": utc_now().isoformat(),
            "yields": results
        }

    except Exception as exc:

        logger.exception("FRED error")

        return {
            "source": "FRED",
            "error": str(exc)
        }


# --------------------------------------------------
# TOOL 3: FEDERAL RESERVE RSS NEWS
# --------------------------------------------------

def parse_rss_items(xml_content, category):

    root = ET.fromstring(xml_content)

    items = []

    # RSS feeds use channel/item.
    for item in root.findall(".//item"):

        def get_text(tag):

            element = item.find(tag)

            return (
                element.text.strip()
                if element is not None and element.text
                else None
            )

        items.append({
            "category": category,
            "title": get_text("title"),
            "summary": get_text("description"),
            "published": get_text("pubDate"),
            "url": get_text("link"),
            "source": "Federal Reserve"
        })

    return items


@mcp.tool
async def get_federal_reserve_news():
    """
    Retrieve official Federal Reserve monetary
    policy announcements, speeches and testimony.
    """

    results = []

    try:

        headers = {
            "User-Agent": "ForexIntelligenceResearch/1.0"
        }

        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True
        ) as client:

            for category, url in FED_RSS_URLS.items():

                try:

                    response = await client.get(
                        url,
                        headers=headers
                    )

                    response.raise_for_status()

                    items = parse_rss_items(
                        response.text,
                        category
                    )

                    results.extend(items[:10])

                except Exception as exc:

                    logger.warning(
                        "RSS feed %s failed: %s",
                        category,
                        exc
                    )

        return {
            "source": "Federal Reserve",
            "retrieved_at": utc_now().isoformat(),
            "count": len(results),
            "news": results
        }

    except Exception as exc:

        logger.exception("Federal Reserve RSS error")

        return {
            "source": "Federal Reserve",
            "error": str(exc)
        }


# --------------------------------------------------
# TOOL 4: COMBINED MARKET CONTEXT
# --------------------------------------------------

@mcp.tool
async def get_market_context():
    """
    Retrieve a combined snapshot of the Forex Factory
    calendar, Treasury yields and Federal Reserve news.

    Useful for an overall S&P 500 macroeconomic briefing.
    """

    calendar = await get_forex_factory_calendar("high")

    yields = await get_fred_treasury_yields()

    fed_news = await get_federal_reserve_news()

    return {
        "retrieved_at": utc_now().isoformat(),

        "calendar": calendar,

        "treasury_yields": yields,

        "federal_reserve_news": fed_news
    }


# --------------------------------------------------
# START MCP SERVER
# --------------------------------------------------

if __name__ == "__main__":

    mcp.run(transport="stdio")