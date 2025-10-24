# tools/search_helper.py
import os
import httpx
from typing import List, Dict, Optional

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

def serpapi_search(query: str, num_results: int = 5, timeout: float = 15.0) -> Optional[List[Dict]]:
    """
    Return list of search result dicts ({title, snippet, link}) using SerpAPI REST.
    Returns None if no SERPAPI_API_KEY is set or on failure.
    """
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        return None

    params = {
        "q": query,
        "engine": "google",
        "num": num_results,
        "api_key": api_key,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.get(SERPAPI_SEARCH_URL, params=params)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return None

    items = []
    for r in data.get("organic_results", [])[:num_results]:
        items.append({
            "title": r.get("title") or "",
            "snippet": r.get("snippet") or "",
            "link": r.get("link") or r.get("source") or ""
        })
    return items

def combine_search_results_text(results: List[Dict]) -> str:
    """
    Convert search results list to a single concatenated text block for summarization.
    Keeps title + snippet + link lines.
    """
    parts = []
    for r in results:
        t = (r.get("title") or "").strip()
        s = (r.get("snippet") or "").strip()
        l = (r.get("link") or "").strip()
        lines = []
        if t: lines.append(f"{t}.")
        if s: lines.append(s)
        if l: lines.append(f"Source: {l}")
        parts.append(" ".join(lines))
    return "\n\n".join(parts)