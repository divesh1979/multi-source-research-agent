import json
import logging
import math
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from config import settings
from schemas.output_models import (
    KeyFinding,
    ResearchReport,
    SentimentOverview,
    SourceCitation,
)
from schemas.research_state import AgentState
from tools.google_search import execute_google_search
from tools.reddit_search import execute_reddit_search
from tools.brightdata_scraper import scraper_tool
from prompts.templates import PLANNER_PROMPT_TEMPLATE, SYNTHESIS_PROMPT_TEMPLATE

logger = logging.getLogger(__name__)


class QueryPlan(BaseModel):
    google_queries: List[str] = Field(default_factory=list)
    reddit_queries: List[str] = Field(default_factory=list)


def get_llm():
    """Return a configured chat model, or None when it cannot be initialized."""
    if not settings.openai_api_key:
        return None
    try:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openai_api_key,
            temperature=0.2,
        )
    except Exception as exc:
        logger.warning("Could not initialize the configured LLM: %s", exc)
        return None


def _unique_queries(queries: List[str], original_query: str) -> List[str]:
    unique: List[str] = []
    seen = set()
    for query in [original_query, *queries]:
        clean_query = query.strip()
        normalized = clean_query.casefold()
        if clean_query and normalized not in seen:
            unique.append(clean_query)
            seen.add(normalized)
    return unique


def planner_node(state: AgentState) -> Dict[str, Any]:
    query = state["original_query"]
    google_queries: List[str] = []
    reddit_queries: List[str] = []

    llm = get_llm()
    if llm:
        try:
            planner = llm.with_structured_output(QueryPlan)
            plan: QueryPlan = planner.invoke(
                PLANNER_PROMPT_TEMPLATE.format_messages(query=query)
            )
            google_queries = plan.google_queries
            reddit_queries = plan.reddit_queries
        except Exception as exc:
            logger.warning("Query planning failed; using deterministic queries: %s", exc)

    if not google_queries:
        google_queries = [f"{query} official documentation", f"{query} release history"]
    if not reddit_queries:
        reddit_queries = [f"{query} developer experience"]

    google_queries = _unique_queries(google_queries, query)
    reddit_queries = _unique_queries(reddit_queries, query)

    return {
        "google_queries": google_queries,
        "reddit_queries": reddit_queries,
        "execution_logs": [
            f"Planner: prepared {len(google_queries)} web and "
            f"{len(reddit_queries)} Reddit queries."
        ],
    }


def _search_queries(
    queries: List[str],
    limit: int,
    search_function,
) -> List[Dict[str, Any]]:
    if limit <= 0 or not queries:
        return []

    per_query_limit = max(1, math.ceil(limit / len(queries)))
    results: List[Dict[str, Any]] = []
    seen_urls = set()
    for query in queries:
        for result in search_function(query, max_results=per_query_limit):
            url = result.get("url", "")
            if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                continue
            if url not in seen_urls:
                results.append(result)
                seen_urls.add(url)
            if len(results) >= limit:
                return results
    return results


def google_node(state: AgentState) -> Dict[str, Any]:
    queries = state.get("google_queries") or [state["original_query"]]
    limit = state.get("max_search_results", settings.max_search_results)
    results = _search_queries(queries, limit, execute_google_search)
    message = (
        f"Web search: retrieved {len(results)} source(s)."
        if results
        else "Web search: no sources retrieved; no results will be invented."
    )
    return {"google_results": results, "execution_logs": [message]}


def reddit_node(state: AgentState) -> Dict[str, Any]:
    queries = state.get("reddit_queries") or [state["original_query"]]
    limit = state.get("max_reddit_posts", settings.max_reddit_posts)
    results = _search_queries(
        queries,
        limit,
        lambda query, max_results: execute_reddit_search(query, max_posts=max_results),
    )
    message = (
        f"Reddit search: retrieved {len(results)} source(s)."
        if results
        else "Reddit search: no sources retrieved; no results will be invented."
    )
    return {"reddit_results": results, "execution_logs": [message]}


def _valid_http_url(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def scraping_node(state: AgentState) -> Dict[str, Any]:
    google_items = state.get("google_results", [])
    target_urls: List[str] = []
    for item in google_items:
        url = item.get("url")
        if _valid_http_url(url) and url not in target_urls:
            target_urls.append(url)

    snapshots = []
    for url in target_urls[:2]:
        snapshot = scraper_tool.scrape_url(url)
        if snapshot and snapshot.get("markdown_content"):
            snapshots.append(snapshot)

    if snapshots:
        message = f"Scraping: retrieved page content from {len(snapshots)} source(s)."
    elif target_urls:
        message = "Scraping: page content could not be retrieved from selected search results."
    else:
        message = "Scraping: skipped because web search returned no usable URLs."
    return {"scraped_snapshots": snapshots, "execution_logs": [message]}


def aggregate_node(state: AgentState) -> Dict[str, Any]:
    google = state.get("google_results", [])
    reddit = state.get("reddit_results", [])
    snapshots = state.get("scraped_snapshots", [])
    context = (
        f"Web results: {len(google)}; Reddit posts: {len(reddit)}; "
        f"pages scraped: {len(snapshots)}."
    )
    return {
        "aggregated_context": context,
        "execution_logs": [f"Aggregation: {context}"],
    }


def _collect_sources(state: AgentState) -> tuple[List[Dict[str, Any]], List[SourceCitation]]:
    records: List[Dict[str, Any]] = []
    citations: List[SourceCitation] = []
    source_by_url: Dict[str, Dict[str, Any]] = {}

    def add_source(
        title: str,
        url: Any,
        platform: str,
        evidence: str,
        source: str = "",
    ) -> None:
        if not _valid_http_url(url) or not evidence.strip():
            return
        record = source_by_url.get(url)
        if record:
            if evidence not in record["evidence"]:
                record["evidence"].append(evidence)
            return

        source_id = f"SRC-{len(records) + 1:02d}"
        record = {
            "source_id": source_id,
            "title": title or url,
            "url": url,
            "platform": platform,
            "source": source,
            "evidence": [evidence],
        }
        source_by_url[url] = record
        records.append(record)
        citations.append(
            SourceCitation(
                source_id=source_id,
                title=record["title"],
                url=url,
                platform=platform,
            )
        )

    for item in state.get("google_results", []):
        evidence = item.get("snippet", "")
        add_source(
            item.get("title", ""),
            item.get("url"),
            item.get("platform", "Web Search"),
            evidence if isinstance(evidence, str) else "",
            item.get("source", ""),
        )

    for item in state.get("reddit_results", []):
        evidence_parts = [item.get("body", "")]
        evidence_parts.extend(item.get("top_comments", []))
        evidence = "\n".join(part for part in evidence_parts if isinstance(part, str))
        add_source(
            item.get("title", ""),
            item.get("url"),
            "Reddit",
            evidence,
            item.get("source", ""),
        )

    for item in state.get("scraped_snapshots", []):
        evidence = item.get("markdown_content", "")
        add_source(
            item.get("title", ""),
            item.get("url"),
            "Web page",
            evidence if isinstance(evidence, str) else "",
            item.get("scraper_engine", ""),
        )

    return records, citations


def _fallback_report(
    topic: str,
    sources: List[Dict[str, Any]],
    citations: List[SourceCitation],
) -> ResearchReport:
    if not sources:
        summary = (
            f"No source material was retrieved for '{topic}'. "
            "No evidence-backed findings can be provided."
        )
        details = (
            "## Insufficient source material\n\n"
            "Search providers returned no usable sources. Check provider availability, "
            "network access, and credentials, then retry."
        )
    else:
        summary = (
            f"Retrieved {len(sources)} source(s) for '{topic}', but automated synthesis "
            "was unavailable. Review the source evidence before drawing conclusions."
        )
        detail_lines = ["## Retrieved source evidence"]
        for source in sources:
            evidence = " ".join(source["evidence"][0].split())
            detail_lines.append(
                f"\n### {source['source_id']}: {source['title']}\n\n"
                f"{evidence[:700]}\n\nSource: {source['url']}"
            )
        details = "\n".join(detail_lines)

    return ResearchReport(
        topic=topic,
        executive_summary=summary,
        key_findings=[],
        sentiment_analysis=SentimentOverview(
            overall_sentiment="Not assessed",
            community_consensus="Not assessed; no LLM synthesis was available.",
            expert_perspective="Not assessed; no LLM synthesis was available.",
            controversies_or_risks=[],
        ),
        detailed_analysis=details,
        citations=citations,
        methodology=(
            "Source records are derived from retrieved provider results. "
            "No synthetic sources or findings were added."
        ),
    )


def synthesis_node(state: AgentState) -> Dict[str, Any]:
    topic = state["original_query"]
    sources, citations = _collect_sources(state)
    llm = get_llm()
    report: Optional[ResearchReport] = None

    if llm and sources:
        try:
            structured_llm = llm.with_structured_output(ResearchReport)
            report = structured_llm.invoke(
                SYNTHESIS_PROMPT_TEMPLATE.format_messages(
                    topic=topic,
                    sources_data=json.dumps(sources, indent=2),
                )
            )
        except Exception as exc:
            logger.warning("LLM synthesis failed; returning source-only report: %s", exc)

    if report:
        valid_source_ids = {citation.source_id for citation in citations}
        report_data = report.model_dump()
        valid_findings = []
        for finding in report_data["key_findings"]:
            finding["citation_ids"] = [
                source_id
                for source_id in finding.get("citation_ids", [])
                if source_id in valid_source_ids
            ]
            if finding["citation_ids"]:
                valid_findings.append(finding)
        report_data["key_findings"] = valid_findings
        report_data["citations"] = [citation.model_dump() for citation in citations]
        report_data["methodology"] = (
            "LLM synthesis over retrieved source records. The bibliography is built "
            "from those records, and unsupported citation IDs are removed."
        )
        final_report = ResearchReport.model_validate(report_data).model_dump()
        log_message = (
            f"Synthesis: generated a report from {len(sources)} retrieved source(s); "
            "bibliography is restricted to retrieved URLs."
        )
    else:
        final_report = _fallback_report(topic, sources, citations).model_dump()
        log_message = (
            "Synthesis: LLM unavailable or no sources retrieved; returned an "
            "evidence-only status report."
        )

    return {
        "final_report": final_report,
        "execution_logs": [log_message],
    }
