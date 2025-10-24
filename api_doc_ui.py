# api_doc_ui.py
import os
from typing import Optional
from fastapi import FastAPI, Request, HTTPException, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, HttpUrl
from dotenv import load_dotenv

load_dotenv()

# Auto-download NLTK tokenizers if needed
import nltk # type: ignore
def _ensure_nltk_data():
    needed = ["punkt", "punkt_tab"]
    for pkg in needed:
        try:
            nltk.data.find(f"tokenizers/{pkg}")
        except LookupError:
            print(f"[nltk] downloading missing resource: {pkg} …")
            nltk.download(pkg, quiet=True)

_ensure_nltk_data()

from tools.doc_reader import read_document
from tools.summarizer import summarize_paragraph, key_sentences
from tools.search_helper import serpapi_search, combine_search_results_text

app = FastAPI(title="Doc Reader UI")

# ensure directories
STATIC_DIR = "static"
TEMPLATES_DIR = "templates"
if not os.path.isdir(STATIC_DIR):
    os.makedirs(STATIC_DIR, exist_ok=True)
if not os.path.isdir(TEMPLATES_DIR):
    os.makedirs(TEMPLATES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

class ReadPayload(BaseModel):
    url: Optional[HttpUrl] = None
    text: Optional[str] = None
    sentences: int = 3

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/read", response_class=HTMLResponse)
def read_form(
    request: Request,
    url: str = Form(None),
    raw_text: str = Form(None),
    sentences: int = Form(3),
):
    """
    Accepts either a URL (url) or raw text (raw_text). If text is very short,
    fetch context via SerpAPI and summarize that.
    """
    warning = None

    if not (url or (raw_text and raw_text.strip())):
        return templates.TemplateResponse(
            "index.html", {"request": request, "error": "Provide a URL or paste text."}
        )

    try:
        if raw_text and raw_text.strip():
            text_candidate = raw_text.strip()

            # If text is short (e.g., title), try to fetch context via search
            if len(text_candidate) < 100 and len(text_candidate.split()) <= 10:
                search_results = serpapi_search(text_candidate, num_results=6)
                if search_results:
                    combined = combine_search_results_text(search_results)
                    doc = {
                        "url": None,
                        "content_type": "search_aggregation",
                        "title": text_candidate,
                        "text": combined,
                    }
                else:
                    # No SerpAPI key or search failed: keep the short text, warn user
                    warning = (
                        "Short input treated as a title; provide more text or set SERPAPI_API_KEY for automatic context lookup."
                    )
                    doc = {"url": None, "content_type": "text", "title": "", "text": text_candidate}
            else:
                # long enough text
                doc = {"url": None, "content_type": "text", "title": "", "text": text_candidate}
        else:
            # URL path: read PDF/HTML
            doc = read_document(url, max_chars=300000)
    except Exception as e:
        return templates.TemplateResponse("index.html", {"request": request, "error": f"Failed to read document: {e}"})

    text = doc.get("text", "")
    if not text or not text.strip():
        return templates.TemplateResponse(
            "index.html",
            {"request": request, "error": "No readable text found at the URL or in the provided text."},
        )

    summary_par = summarize_paragraph(text, sentences_count=sentences)
    keys = key_sentences(text, sentences_count=min(6, sentences + 2))

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "result": {
                "meta": {
                    "url": doc.get("url") or url or "",
                    "content_type": doc.get("content_type") or ("text" if raw_text else ""),
                    "title": doc.get("title") or "",
                    "length": len(text),
                },
                "summary": summary_par,
                "key_sentences": keys,
                "text_excerpt": text[:20000],
            },
            "warning": warning,
        },
    )

@app.post("/api/read")
def read_api(payload: ReadPayload):
    """
    JSON API: Accepts either payload.text or payload.url (text preferred).
    If text is short, tries SerpAPI to add context.
    """
    if not (payload.text and payload.text.strip()) and not payload.url:
        raise HTTPException(status_code=400, detail="Provide 'text' or 'url'.")

    note = None

    try:
        if payload.text and payload.text.strip():
            text_candidate = payload.text.strip()
            if len(text_candidate) < 100 and len(text_candidate.split()) <= 10:
                search_results = serpapi_search(text_candidate, num_results=6)
                if search_results:
                    combined = combine_search_results_text(search_results)
                    doc = {
                        "url": None,
                        "content_type": "search_aggregation",
                        "title": text_candidate,
                        "text": combined,
                    }
                else:
                    note = "Short input treated as a title; no SERPAPI_API_KEY configured. Provide more text or a URL for better results."
                    doc = {"url": None, "content_type": "text", "title": "", "text": text_candidate}
            else:
                doc = {"url": None, "content_type": "text", "title": "", "text": text_candidate}
        else:
            doc = read_document(str(payload.url), max_chars=300000)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read document: {e}")

    text = doc.get("text", "")
    if not text or not text.strip():
        raise HTTPException(status_code=422, detail="No readable text found.")

    summary_par = summarize_paragraph(text, sentences_count=payload.sentences)
    keys = key_sentences(text, sentences_count=min(6, payload.sentences + 2))

    return {
        "meta": {
            "url": doc.get("url") or "",
            "content_type": doc.get("content_type") or ("text" if payload.text else ""),
            "title": doc.get("title") or "",
            "length": len(text),
        },
        "summary": summary_par,
        "key_sentences": keys,
        "text_excerpt": text[:20000],
        "note": note,
    }