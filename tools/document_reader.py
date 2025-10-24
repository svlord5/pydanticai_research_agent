import os
import io
import httpx
import tempfile
import docx2txt
from PyPDF2 import PdfReader

def read_document(path_or_url: str, max_chars: int = 10000) -> str:
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        response = httpx.get(path_or_url)
        response.raise_for_status()
        content = response.content
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.write(content)
        tmp.flush()
        path = tmp.name
    else:
        path = path_or_url

    text = ""
    if path.lower().endswith(".pdf"):
        reader = PdfReader(path)
        for page in reader.pages:
            text += page.extract_text() or ""
    elif path.lower().endswith(".docx"):
        text = docx2txt.process(path)
    else:
        raise ValueError("Unsupported file type: must be .pdf or .docx")

    return text[:max_chars]
