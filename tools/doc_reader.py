# tools/doc_reader.py
import requests
from readability import Document # type: ignore
from bs4 import BeautifulSoup # type: ignore
import fitz  # PyMuPDF # type: ignore
import io
from docx import Document as DocxDocument # type: ignore
from urllib.parse import urlparse

USER_AGENT = "Mozilla/5.0 (compatible; DocReader/1.0; +https://example.com)"

def _fetch_url(url: str, timeout: int = 20) -> requests.Response:
    headers = {"User-Agent": USER_AGENT}
    r = requests.get(url, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r

def read_document(url: str, max_chars: int = 100000) -> dict:
    """
    Fetch and extract readable text from a URL or PDF or DOCX.
    Returns dict:
      {
        "url": url,
        "content_type": "pdf|html|docx|txt|unknown",
        "title": Optional[str],
        "text": "full extracted text (truncated to max_chars)",
        "raw": raw bytes or None
      }
    """
    parsed = urlparse(url)
    path = parsed.path.lower()
    lower = path
    try:
        # quick local file handling (file:// or direct path)
        if url.startswith("file://") or (len(parsed.scheme) == 0 and (path.endswith(".pdf") or path.endswith(".docx") or path.endswith(".txt"))):
            # treat as file path
            if url.startswith("file://"):
                path_local = url[len("file://"):]
            else:
                path_local = url
            if path_local.endswith(".pdf"):
                with open(path_local, "rb") as fh:
                    return _read_pdf_bytes(fh.read(), url, max_chars=max_chars)
            if path_local.endswith(".docx"):
                doc = DocxDocument(path_local)
                full = []
                for p in doc.paragraphs:
                    if p.text:
                        full.append(p.text)
                text = "\n\n".join(full)[:max_chars]
                return {"url": url, "content_type": "docx", "title": "", "text": text, "raw": None}
            if path_local.endswith(".txt"):
                with open(path_local, "r", encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()[:max_chars]
                return {"url": url, "content_type": "txt", "title": "", "text": text, "raw": None}

        # web fetch
        resp = _fetch_url(url)
        ctype = resp.headers.get("Content-Type", "").lower()
        content = resp.content

        # PDF detection
        if "application/pdf" in ctype or lower.endswith(".pdf"):
            return _read_pdf_bytes(content, url, max_chars=max_chars)

        # docx detection (rare via web)
        if "application/vnd.openxmlformats-officedocument.wordprocessingml.document" in ctype or lower.endswith(".docx"):
            # try to write to bytes and parse with python-docx from in-memory
            try:
                tmp = io.BytesIO(content)
                doc = DocxDocument(tmp)
                full = []
                for p in doc.paragraphs:
                    if p.text:
                        full.append(p.text)
                text = "\n\n".join(full)[:max_chars]
                return {"url": url, "content_type": "docx", "title": "", "text": text, "raw": content}
            except Exception:
                pass

        # text/plain
        if "text/plain" in ctype or lower.endswith(".txt"):
            text = resp.text[:max_chars]
            return {"url": url, "content_type": "txt", "title": "", "text": text, "raw": content}

        # otherwise assume HTML / article
        html = resp.text
        doc = Document(html)
        summary_html = doc.summary()  # readable portion
        soup = BeautifulSoup(summary_html, "html.parser")
        text = soup.get_text(separator="\n", strip=True)
        # try to get title
        title = doc.title() or soup.title.string if soup.title else ""
        return {"url": url, "content_type": "html", "title": title or "", "text": text[:max_chars], "raw": content}
    except Exception as e:
        # fallback: try to return raw text
        try:
            return {"url": url, "content_type": "unknown", "title": "", "text": str(e), "raw": None}
        except Exception:
            return {"url": url, "content_type": "unknown", "title": "", "text": f"Error reading url: {e}", "raw": None}

def _read_pdf_bytes(bts: bytes, url: str, max_chars: int = 100000) -> dict:
    try:
        with io.BytesIO(bts) as pdf_stream:
            doc = fitz.open(stream=pdf_stream, filetype="pdf")
            text_parts = []
            for page in doc:
                # get_text("text") returns page text
                text_parts.append(page.get_text())
            full_text = "\n\n".join(text_parts)
            return {"url": url, "content_type": "pdf", "title": "", "text": full_text[:max_chars], "raw": bts}
    except Exception as e:
        return {"url": url, "content_type": "pdf", "title": "", "text": f"[PDF read error: {e}]", "raw": bts}