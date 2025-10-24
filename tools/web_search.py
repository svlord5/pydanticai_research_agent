# tools/web_search.py
import os
from typing import List, Dict
import httpx

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

def web_search(query: str, num_results: int = 5) -> List[Dict]:
    """
    Simple SerpAPI call using httpx. Returns list of dicts: {title, snippet, link}.
    Requires SERPAPI_API_KEY in env.
    """
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        raise RuntimeError("SERPAPI_API_KEY not set in environment")

    params = {
        "q": query,
        "engine": "google",
        "num": num_results,
        "api_key": api_key,
    }

    with httpx.Client(timeout=20.0) as client:
        resp = client.get(SERPAPI_SEARCH_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    items: List[Dict] = []
    for r in data.get("organic_results", [])[:num_results]:
        items.append({
            "title": r.get("title") or "",
            "snippet": r.get("snippet") or r.get("snippet"),
            "link": r.get("link") or r.get("source") or "",
        })
    return items