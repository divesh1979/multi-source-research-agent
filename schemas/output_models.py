from typing import List, Literal, Optional
from pydantic import BaseModel, Field

class SourceCitation(BaseModel):
    """Metadata for a source actually retrieved by a provider."""
    source_id: str = Field(..., description="Unique reference ID (e.g. SRC-01)")
    title: str = Field(..., description="Article, thread, or document title")
    url: str = Field(..., description="Direct HTTP URL to source")
    platform: str = Field(..., description="Source origin platform (e.g. Google, Reddit, Web Scrape)")
    relevance_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional relevance score; omitted unless computed by a defined method",
    )

class KeyFinding(BaseModel):
    """Extracted key empirical insight with source backing."""
    title: str = Field(..., description="Concise statement of finding")
    description: str = Field(..., description="Detailed explanation of finding")
    supporting_evidence: str = Field(..., description="Direct quote or metric from source data")
    confidence: Literal["High", "Medium", "Low"] = Field(
        ..., description="Evidence confidence: High, Medium, or Low"
    )
    citation_ids: List[str] = Field(default_factory=list, description="IDs of backing citations")

class SentimentOverview(BaseModel):
    """Community consensus vs expert sentiment analysis."""
    overall_sentiment: Literal[
        "Positive", "Negative", "Mixed", "Neutral", "Not assessed"
    ] = Field(..., description="Overall sentiment, or Not assessed when evidence is insufficient")
    community_consensus: str = Field(..., description="Summary of community opinions (e.g. Reddit discussions)")
    expert_perspective: str = Field(..., description="Summary of official / documentation / web findings")
    controversies_or_risks: List[str] = Field(default_factory=list, description="Identified trade-offs or debate points")

class ResearchReport(BaseModel):
    """Structured Pydantic model for an engineering research report."""
    topic: str = Field(..., description="Research topic or user prompt")
    executive_summary: str = Field(..., description="Concise overview based on collected source evidence")
    key_findings: List[KeyFinding] = Field(..., description="Structured findings extracted across platforms")
    sentiment_analysis: SentimentOverview = Field(..., description="Multi-source sentiment breakdown")
    detailed_analysis: str = Field(..., description="Comprehensive synthesized markdown research report")
    citations: List[SourceCitation] = Field(..., description="Complete list of source citations")
    methodology: str = Field(..., description="Explanation of parallel data collection and LLM validation process")
