# agent_models.py
from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional

class Source(BaseModel):
    title: str = Field(..., description="Title of the source")
    snippet: str = Field(..., description="Short snippet or excerpt")
    url: HttpUrl = Field(..., description="URL of the source")

class ResearchResult(BaseModel):
    query: str = Field(..., description="Original user query")
    short_answer: str = Field(..., description="Concise answer (1-3 sentences)")
    detailed_summary: str = Field(..., description="Detailed structured summary")
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Estimated confidence")
    sources: List[Source] = Field(..., description="List of found sources")