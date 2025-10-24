# agent_app.py
"""
Lightweight Research Agent using only web_search (no OpenAI).
Produces a ResearchResult (pydantic) built from top web search results.

Usage:
    python agent_app.py
or import run_query(query) from other code.

Requires:
    - tools/web_search.py implementing web_search(query, num_results=5)
    - agent_models.py defining ResearchResult and Source
    - SERPAPI_API_KEY in environment or .env (python-dotenv will load it)
"""
import os
import asyncio
from dotenv import load_dotenv
from typing import List, Dict, Optional

load_dotenv()

# Ensure SerpAPI key exists
SERPAPI_KEY = os.getenv("SERPAPI_API_KEY")
if not SERPAPI_KEY:
    raise RuntimeError("SERPAPI_API_KEY not set in .env or environment. This module requires SerpAPI for web search.")

from agent_models import ResearchResult, Source
from tools.web_search import web_search

# --- Simple helper functions for lightweight summarization ---

def build_short_answer_from_snippets(snippets: List[str], max_chars: int = 280) -> str:
    """
    Produce a short 1-3 sentence answer using the first useful snippet(s).
    This is a heuristic (no LLM): pick the first non-empty snippet and trim.
    """
    for s in snippets:
        if s and s.strip():
            txt = s.strip()
            if len(txt) <= max_chars:
                return txt
            # fallback: return first sentence-ish substring
            # naive split by period
            first_period = txt.find(".")
            if 0 < first_period < max_chars:
                return txt[: first_period + 1]
            return txt[:max_chars].rsplit(" ", 1)[0] + "..."
    return "No short summary available from web snippets."

def build_detailed_summary(results: List[Dict]) -> str:
    """
    Build a structured detailed summary by enumerating titles + snippets.
    """
    if not results:
        return "No results found."
    parts = []
    for i, r in enumerate(results, start=1):
        title = r.get("title", "").strip() or "Untitled"
        snippet = r.get("snippet", "").strip() or ""
        link = r.get("link", "") or r.get("source", "") or ""
        part = f"{i}. {title}\n{snippet}\n{link}"
        parts.append(part)
    return "\n\n".join(parts)

def estimate_confidence(num_results: int) -> Optional[float]:
    """
    Very naive confidence estimator: more results -> slightly higher confidence.
    This is only a heuristic since no model produced the answer.
    """
    if num_results <= 0:
        return None
    # confidence between 0.3 and 0.85
    base = 0.3
    add = min(0.55, 0.12 * num_results)
    return round(base + add, 2)

def convert_to_sources(results: List[Dict]) -> List[Source]:
    srcs = []
    for r in results:
        try:
            s = Source(
                title=(r.get("title") or "")[:240],
                snippet=(r.get("snippet") or "")[:2000],
                url=r.get("link") or r.get("source") or ""
            )
            srcs.append(s)
        except Exception:
            # skip malformed entries
            continue
    return srcs

# --- Main run_query function (async) ---

async def run_query(query: str, num_results: int = 5) -> ResearchResult:
    """
    Run a web-only research query and return a ResearchResult instance.
    """
    # fetch web results (this is sync in web_search, but keep async wrapper)
    try:
        results = web_search(query, num_results=num_results)
    except Exception as e:
        # bubble up as RuntimeError so callers can handle/log
        raise RuntimeError(f"web_search failed: {e}") from e

    # gather snippets for quick summary
    snippets = [r.get("snippet", "") or "" for r in results]

    short_answer = build_short_answer_from_snippets(snippets)
    detailed_summary = build_detailed_summary(results)
    conf = estimate_confidence(len(results))
    sources = convert_to_sources(results)

    research_result = ResearchResult(
        query=query,
        short_answer=short_answer,
        detailed_summary=detailed_summary,
        confidence=conf,
        sources=sources
    )
    return research_result

# CLI entrypoint
if __name__ == "__main__":
    q = input("Enter research query: ").strip()
    if not q:
        print("Empty query; exiting.")
    else:
        # run the async run_query in asyncio loop
        res = asyncio.run(run_query(q, num_results=5))
        print("\n=== SHORT ANSWER ===\n")
        print(res.short_answer)
        print("\n=== DETAILED SUMMARY ===\n")
        print(res.detailed_summary)
        print("\n=== SOURCES ===\n")
        for s in res.sources:
            print(f"- {s.title} — {s.url}")