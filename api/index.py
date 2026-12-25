import logging

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from schemas.research_state import create_initial_state

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Multi-Source AI Research Agent API",
    description="Vercel Serverless API endpoint for LangGraph research workflow",
    version="1.0"
)

class ResearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=1000)

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": "Multi-Source AI Research Agent API",
        "endpoints": {
            "health": "GET /",
            "docs": "GET /docs",
            "research_get": "GET /api/research?query=your_topic",
            "research_post": "POST /api/research"
        }
    }

@app.get("/api/research")
def run_research_get(
    query: str = Query(
        "LangGraph Python package maintenance and release history",
        min_length=1,
        max_length=1000,
    )
):
    return execute_research(query)

@app.post("/api/research")
def run_research_post(request: ResearchRequest):
    return execute_research(request.query)

def execute_research(query: str):
    query = query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query prompt cannot be empty.")
    
    try:
        from agent.graph import agent_app
        final_state = agent_app.invoke(create_initial_state(query))
    except Exception as exc:
        logger.exception("Research workflow failed")
        raise HTTPException(status_code=500, detail="Research workflow failed.") from exc

    report = final_state.get("final_report")
    if not report:
        raise HTTPException(status_code=500, detail="Research workflow returned no report.")
    return report
