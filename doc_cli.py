#!/usr/bin/env python3
"""
doc_cli.py - interactive CLI to summarize a URL (PDF/HTML) or raw text.

Behavior:
 - If summary looks like a verbatim echo, CLI will attempt to expand context automatically
   (SerpAPI -> Wikipedia). If that fails it will prompt you to choose an action:
   1) Try web search now
   2) Paste more text (multiline until EOF)
   3) Try OpenAI abstractive summarization (requires OPENAI_API_KEY)
   4) Accept current summary and exit

Usage:
  python doc_cli.py --url "https://arxiv.org/pdf/2001.00001.pdf" -s 4
  python doc_cli.py --text "ACC commits to Net Zero by 2050" -s 3
  python doc_cli.py --text "short title" --interactive
"""

import sys
import argparse
import json
import os
import difflib
from typing import Optional, Dict, Any

import requests

# local helpers (must exist)
from tools.doc_reader import read_document
from tools.summarizer import summarize_paragraph, key_sentences
from tools.search_helper import serpapi_search, combine_search_results_text

# Optional OpenAI abstractive (only used if user chooses and OPENAI_API_KEY set)
try:
    import openai
except Exception:
    openai = None

WIKI_SEARCH_URL = "https://en.wikipedia.org/w/api.php"


def wiki_search_extract(query: str) -> Optional[str]:
    try:
        params = {"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": 3}
        r = requests.get(WIKI_SEARCH_URL, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        hits = data.get("query", {}).get("search", [])
        if not hits:
            return None
        pageids = [str(h.get("pageid")) for h in hits[:2] if h.get("pageid")]
        if not pageids:
            return None
        params2 = {
            "action": "query",
            "pageids": "|".join(pageids),
            "prop": "extracts",
            "exintro": True,
            "explaintext": True,
            "format": "json",
        }
        r2 = requests.get(WIKI_SEARCH_URL, params=params2, timeout=10)
        r2.raise_for_status()
        d2 = r2.json()
        pages = d2.get("query", {}).get("pages", {})
        parts = []
        for pid in pageids:
            pg = pages.get(pid, {})
            ext = pg.get("extract", "")
            if ext:
                parts.append(ext.strip())
        if not parts:
            return None
        return "\n\n".join(parts)
    except Exception:
        return None


def similarity_ratio(a: str, b: str) -> float:
    """Return a normalized similarity [0..1] between strings."""
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a.strip(), b.strip()).ratio()


def try_search_expand(query: str) -> Optional[str]:
    """Attempt SerpAPI then Wikipedia to expand a short query into text context."""
    # Try SerpAPI if key exists
    api_key = os.getenv("SERPAPI_API_KEY")
    if api_key:
        try:
            results = serpapi_search(query, num_results=6)
            if results:
                return combine_search_results_text(results)
        except Exception:
            pass
    # Fallback to Wikipedia
    wiki = wiki_search_extract(query)
    if wiki:
        return wiki
    return None


def openai_abstractive(text: str, max_tokens: int = 256) -> Optional[str]:
    """Optional abstractive summary via OpenAI (if OPENAI_API_KEY available and openai installed)."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    if openai is None:
        return None
    try:
        openai.api_key = key
        # Use a conservative prompt for a short abstractive summary.
        prompt = f"Summarize the following text in 3 sentences or fewer:\n\n{text}"
        # Use completions or ChatCompletion depending on installed openai; try ChatCompletion first
        try:
            resp = openai.ChatCompletion.create( # type: ignore
                model=os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=0.2,
            )
            choices = resp.get("choices", [])
            if choices:
                return choices[0]["message"]["content"].strip()
        except Exception:
            # fallback to older completions API
            resp = openai.Completion.create(model="text-davinci-003", prompt=prompt, max_tokens=max_tokens, temperature=0.2) # type: ignore
            return resp["choices"][0]["text"].strip()
    except Exception:
        return None
    return None


def summarize_text_and_detect_echo(text: str, sentences: int = 3) -> Dict[str, Any]:
    """
    Summarize and detect whether summary is basically the same as input.
    Returns a dict with summary, keys, excerpt, and a boolean 'is_echo'.
    """
    summary = summarize_paragraph(text, sentences_count=sentences)
    keys = key_sentences(text, sentences_count=max(3, sentences + 2))
    excerpt = text[:20000]
    is_echo = False
    # If summary is short and very similar to input, flag as echo.
    sim = similarity_ratio(summary, text)
    if sim > 0.85 or summary.strip() == text.strip():
        is_echo = True
    # Also consider if summary length is almost equal to input length (no compression)
    if len(summary.strip()) >= 0.9 * len(text.strip()):
        is_echo = True
    return {"summary": summary, "key_sentences": keys, "text_excerpt": excerpt, "is_echo": is_echo, "sim": sim}


def prompt_user_choice() -> str:
    """
    Ask user what to do next. Returns one of: 'search', 'paste', 'openai', 'accept', 'quit'
    """
    print("\nThe summarizer returned text nearly identical to the input.")
    print("Choose an action:")
    print("  1) Try a web search to expand context now (SerpAPI/Wikipedia)")
    print("  2) Paste more text (multi-line; end with Ctrl-D on mac/linux or Ctrl-Z on Windows)")
    print("  3) Try OpenAI abstractive summary (requires OPENAI_API_KEY)")
    print("  4) Accept current summary and continue")
    print("  5) Quit")
    choice = input("Enter 1/2/3/4/5: ").strip()
    mapping = {"1": "search", "2": "paste", "3": "openai", "4": "accept", "5": "quit"}
    return mapping.get(choice, "quit")


def read_pasted_text_interactively() -> str:
    print("\nPaste your text now. Finish with EOF (Ctrl-D on mac/linux, Ctrl-Z on Windows) on a new line.\n")
    lines = []
    try:
        while True:
            line = input()
            lines.append(line)
    except EOFError:
        pass
    return "\n".join(lines).strip()


def summarize_from_url_interactive(url: str, sentences: int = 3) -> Dict[str, Any]:
    doc = read_document(url, max_chars=500000)
    text = doc.get("text", "")
    if not text or not text.strip():
        raise RuntimeError("No readable text extracted from URL.")
    res = summarize_text_and_detect_echo(text, sentences=sentences)
    if res["is_echo"]:
        # attempt search expansion on title or URL (try doc title first)
        title = doc.get("title") or url
        expanded = try_search_expand(title)
        if expanded:
            print("[info] Expanded content found via web search/Wikipedia; re-running summarizer...")
            res = summarize_text_and_detect_echo(expanded, sentences=sentences)
            res["meta_url"] = url
            res["source_note"] = "Expanded from web search results based on document title."
            return res
        # fallback to prompting user
        while True:
            choice = prompt_user_choice()
            if choice == "search":
                expanded = try_search_expand(title)
                if expanded:
                    print("[info] Expanded content found; summarizing...")
                    res = summarize_text_and_detect_echo(expanded, sentences=sentences)
                    res["meta_url"] = url
                    res["source_note"] = "Expanded from web search results based on document title."
                    return res
                else:
                    print("[warn] No expanded content found via SerpAPI/Wikipedia.")
            elif choice == "paste":
                pasted = read_pasted_text_interactively()
                if pasted:
                    res = summarize_text_and_detect_echo(pasted, sentences=sentences)
                    res["meta_url"] = url
                    res["source_note"] = "Summary from pasted text provided interactively."
                    return res
                else:
                    print("No text pasted. Returning to menu.")
            elif choice == "openai":
                abstr = openai_abstractive(text)
                if abstr:
                    print("[info] OpenAI abstractive summary obtained.")
                    res = {"summary": abstr, "key_sentences": key_sentences(text, sentences_count=max(3, sentences + 2)), "text_excerpt": text[:20000], "is_echo": False}
                    res["meta_url"] = url
                    res["source_note"] = "Abstractive summary from OpenAI."
                    return res
                else:
                    print("[warn] OpenAI summarization failed or no API key configured.")
            elif choice == "accept":
                res["source_note"] = "Accepted original summary."
                res["meta_url"] = url
                return res
            else:
                raise SystemExit(0)
    else:
        res["meta_url"] = url
        return res


def summarize_from_text_interactive(text: str, sentences: int = 3) -> Dict[str, Any]:
    res = summarize_text_and_detect_echo(text, sentences=sentences)
    if res["is_echo"]:
        # try auto expansion
        expanded = try_search_expand(text)
        if expanded:
            print("[info] Expanded content found via web search/Wikipedia; re-running summarizer...")
            res = summarize_text_and_detect_echo(expanded, sentences=sentences)
            res["source_note"] = "Expanded from web search results for the short text."
            return res
        # else prompt user
        while True:
            choice = prompt_user_choice()
            if choice == "search":
                expanded = try_search_expand(text)
                if expanded:
                    print("[info] Expanded content found; summarizing...")
                    res = summarize_text_and_detect_echo(expanded, sentences=sentences)
                    res["source_note"] = "Expanded from web search results."
                    return res
                else:
                    print("[warn] No expanded content found via SerpAPI/Wikipedia.")
            elif choice == "paste":
                pasted = read_pasted_text_interactively()
                if pasted:
                    res = summarize_text_and_detect_echo(pasted, sentences=sentences)
                    res["source_note"] = "Summary from pasted text provided interactively."
                    return res
                else:
                    print("No text pasted. Returning to menu.")
            elif choice == "openai":
                abstr = openai_abstractive(text)
                if abstr:
                    print("[info] OpenAI abstractive summary obtained.")
                    res = {"summary": abstr, "key_sentences": key_sentences(text, sentences_count=max(3, sentences + 2)), "text_excerpt": text[:20000], "is_echo": False}
                    res["source_note"] = "Abstractive summary from OpenAI."
                    return res
                else:
                    print("[warn] OpenAI summarization failed or no API key configured.")
            elif choice == "accept":
                res["source_note"] = "Accepted original summary."
                return res
            else:
                raise SystemExit(0)
    else:
        return res


def pretty_output(result: Dict[str, Any], show_meta_url: bool = True):
    meta_url = result.get("meta_url")
    if meta_url and show_meta_url:
        print("\n=== SOURCE ===")
        print(f"URL: {meta_url}")
    print("\n=== SUMMARY ===\n")
    print(result.get("summary", "(no summary)"))
    print("\n=== KEY SENTENCES ===")
    for i, s in enumerate(result.get("key_sentences", [])[:8], start=1):
        print(f"{i}. {s}")
    if result.get("source_note"):
        print("\nNote:", result.get("source_note"))
    print("\n=== EXCERPT (truncated) ===")
    print(result.get("text_excerpt", "")[:1500] + ("..." if len(result.get("text_excerpt","")) > 1500 else ""))


def build_parser():
    p = argparse.ArgumentParser(description="Summarize a URL or a piece of text (interactive fallback on short inputs).")
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("-u", "--url", help="URL to a document (PDF or HTML).")
    grp.add_argument("-t", "--text", help="Raw text to summarize (enclose in quotes).")
    p.add_argument("-s", "--sentences", type=int, default=3, help="Approx number of sentences in the summary.")
    p.add_argument("--json", action="store_true", help="Output JSON instead of pretty human output.")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.url:
            res = summarize_from_url_interactive(args.url, sentences=args.sentences)
        else:
            res = summarize_from_text_interactive(args.text, sentences=args.sentences)

        # Normalise output dict for JSON/pretty
        out = {
            "summary": res.get("summary"),
            "key_sentences": res.get("key_sentences"),
            "text_excerpt": res.get("text_excerpt"),
            "note": res.get("source_note"),
            "sim": res.get("sim"),
            "meta_url": res.get("meta_url", None),
        }

        if args.json:
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            pretty_output(res)
        return 0
    except Exception as e:
        print("Error:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())