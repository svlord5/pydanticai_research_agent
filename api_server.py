# api_server.py
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import asyncio
from agent_app import agent, run_query # type: ignore
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="PydanticAI Research Agent API")

class QueryPayload(BaseModel):
    query: str

@app.post("/research")
async def research_endpoint(payload: QueryPayload):
    if not payload.query or payload.query.strip() == "":
        raise HTTPException(status_code=400, detail="query is required")
    # Reuse the same run_query helper
    result = await run_query(payload.query)
    return result.dict()