# tools/summarizer.py
"""
Lightweight extractive summarizer (no NumPy).
Provides:
 - key_sentences(text, sentences_count)
 - summarize_paragraph(text, sentences_count)
 - summarize_text kept as alias for backward compatibility
"""

from typing import List
import re
import math

# NLTK tokenizers are required (punkt/punkt_tab)
try:
    import  nltk # type: ignore
    from nltk.tokenize import sent_tokenize # type: ignore
except Exception as e:
    raise RuntimeError(
        "NLTK required. Run: python -c \"import nltk; nltk.download('punkt'); nltk.download('punkt_tab')\""
    ) from e

_WORD_RE = re.compile(r"\w+", flags=re.UNICODE)

def _word_list(text: str) -> List[str]:
    return [w.lower() for w in _WORD_RE.findall(text)]

def _score_sentences(sentences: List[str]):
    # small English stoplist
    STOPWORDS = {
        "the","and","is","in","it","of","to","a","for","that","on","with","as","are","was",
        "were","be","by","an","this","which","or","from","at","but","not","have","has","had",
        "its","they","their","them","we","he","she","you","your","i","my","me","so","if"
    }
    freq = {}
    for sent in sentences:
        for w in _WORD_RE.findall(sent.lower()):
            if w in STOPWORDS or len(w) <= 2:
                continue
            freq[w] = freq.get(w, 0) + 1
    if not freq:
        return {i: 0.0 for i in range(len(sentences))}
    maxf = max(freq.values())
    for k in list(freq.keys()):
        freq[k] = freq[k] / maxf
    scores = {}
    for i, sent in enumerate(sentences):
        words = _WORD_RE.findall(sent.lower())
        if not words:
            scores[i] = 0.0
            continue
        score = sum(freq.get(w, 0.0) for w in words)
        score = score / (math.log(len(words)+1) + 1e-6)
        scores[i] = score
    return scores

def key_sentences(text: str, sentences_count: int = 6) -> List[str]:
    """
    Return the top N sentences as a list, ranked highest-first.
    """
    if not text or not text.strip():
        return []
    sentences = sent_tokenize(text)
    if len(sentences) <= sentences_count:
        return [s.strip() for s in sentences]
    scores = _score_sentences(sentences)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:sentences_count]
    return [sentences[i].strip() for i, _ in ranked]

def _clean_sentence(sent: str) -> str:
    s = sent.strip()
    s = re.sub(r'\s+', ' ', s)
    if not s:
        return s
    if s[-1] not in '.!?':
        s = s + '.'
    s = s[0].upper() + s[1:] if s and s[0].islower() else s
    return s

def summarize_paragraph(text: str, sentences_count: int = 3) -> str:
    """
    Return a single paragraph made from top extractive sentences (ranked highest-first).
    """
    top = key_sentences(text, sentences_count=sentences_count)
    if not top:
        return ""
    cleaned = [_clean_sentence(s) for s in top if s and s.strip()]
    paragraph = " ".join(cleaned)
    paragraph = re.sub(r'\s+', ' ', paragraph).strip()
    return paragraph

# Backwards-compatible alias used earlier
def summarize_text(text: str, sentences_count: int = 4) -> str:
    return summarize_paragraph(text, sentences_count=sentences_count)