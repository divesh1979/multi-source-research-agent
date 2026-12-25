from pathlib import Path

import httpx

from agent import nodes
from agent.graph import build_research_graph
from config import settings
from schemas.output_models import (
    ResearchReport,
    SentimentOverview,
    SourceCitation,
)
from schemas.research_state import create_initial_state
from tools import brightdata_scraper, google_search, reddit_search
from tools.brightdata_scraper import BrightDataScraper, SnapshotManager


def test_pydantic_output_schemas():
    citation = SourceCitation(
        source_id="SRC-01",
        title="Test Citation",
        url="https://example.com",
        platform="Web Search",
    )
    assert citation.relevance_score is None

    report = ResearchReport(
        topic="Test Topic",
        executive_summary="Test Summary",
        key_findings=[],
        sentiment_analysis=SentimentOverview(
            overall_sentiment="Not assessed",
            community_consensus="Not assessed",
            expert_perspective="Not assessed",
            controversies_or_risks=[],
        ),
        detailed_analysis="No source-backed findings.",
        citations=[citation],
        methodology="Test Methodology",
    )
    assert report.topic == "Test Topic"
    assert report.citations[0].url == "https://example.com"


def test_google_search_does_not_invent_sources(monkeypatch):
    monkeypatch.setattr(settings, "serpapi_api_key", "")
    monkeypatch.setattr(settings, "tavily_api_key", "")

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(google_search.httpx, "get", offline)
    assert google_search.execute_google_search("LangGraph") == []


def test_reddit_search_does_not_invent_sources(monkeypatch):
    monkeypatch.setattr(settings, "reddit_client_id", "")
    monkeypatch.setattr(settings, "reddit_client_secret", "")

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(reddit_search.httpx, "get", offline)
    assert reddit_search.execute_reddit_search("LangGraph") == []


def test_scraper_returns_no_page_when_all_fetches_fail(monkeypatch):
    monkeypatch.setattr(settings, "brightdata_api_key", "")

    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(brightdata_scraper.httpx, "get", offline)
    scraper = BrightDataScraper()
    assert scraper.scrape_url("https://example.com") is None


def test_snapshot_manager(tmp_path):
    manager = SnapshotManager(snapshot_dir=tmp_path)
    raw_html = (
        "<html><head><title>Test Page</title></head><body>"
        "<h1>Header</h1><p>Main content paragraph here.</p></body></html>"
    )
    markdown = manager.html_to_clean_markdown(raw_html, "https://example.com/test")

    assert "# Test Page" in markdown
    assert "Main content paragraph here." in markdown

    snapshot = manager.save_snapshot("https://example.com/test", markdown)
    assert Path(snapshot["filepath"]).exists()
    assert snapshot["persisted"] is True


def test_graph_uses_planned_queries_and_scrapes_search_results(monkeypatch):
    google_queries = []
    reddit_queries = []
    scraped_urls = []
    google_limits = []
    reddit_limits = []

    monkeypatch.setattr(nodes, "get_llm", lambda: None)

    def fake_google(query, max_results=None):
        google_queries.append(query)
        google_limits.append(max_results)
        return [{
            "platform": "Web Search",
            "title": "Engineering documentation",
            "snippet": "The project documents version compatibility.",
            "url": "https://example.com/docs",
            "source": "Test provider",
        }]

    def fake_reddit(query, max_posts=None):
        reddit_queries.append(query)
        reddit_limits.append(max_posts)
        return [{
            "platform": "Reddit",
            "title": "Developer discussion",
            "body": "Users discuss practical trade-offs.",
            "url": "https://reddit.com/r/example/post",
            "source": "Test provider",
        }]

    def fake_scrape(url):
        scraped_urls.append(url)
        return {
            "url": url,
            "markdown_content": "The documentation describes compatibility details.",
            "scraper_engine": "Test scraper",
        }

    monkeypatch.setattr(nodes, "execute_google_search", fake_google)
    monkeypatch.setattr(nodes, "execute_reddit_search", fake_reddit)
    monkeypatch.setattr(nodes.scraper_tool, "scrape_url", fake_scrape)

    result = build_research_graph().invoke(
        create_initial_state("Example library", max_search_results=3, max_reddit_posts=2)
    )

    assert any("official documentation" in query for query in google_queries)
    assert any("developer experience" in query for query in reddit_queries)
    assert google_limits == [1, 1, 1]
    assert reddit_limits == [1, 1]
    assert scraped_urls == ["https://example.com/docs"]
    report = result["final_report"]
    assert {citation["url"] for citation in report["citations"]} == {
        "https://example.com/docs",
        "https://reddit.com/r/example/post",
    }
    assert report["key_findings"] == []


def test_graph_reports_insufficient_evidence_without_mock_claims(monkeypatch):
    monkeypatch.setattr(nodes, "get_llm", lambda: None)
    monkeypatch.setattr(nodes, "execute_google_search", lambda *args, **kwargs: [])
    monkeypatch.setattr(nodes, "execute_reddit_search", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        nodes.scraper_tool,
        "scrape_url",
        lambda url: (_ for _ in ()).throw(AssertionError("should not scrape without URLs")),
    )

    result = build_research_graph().invoke(create_initial_state("Unknown library"))
    report = result["final_report"]

    assert report["citations"] == []
    assert report["key_findings"] == []
    assert "No source material was retrieved" in report["executive_summary"]
    assert "technology-research.org" not in str(report)


def test_synthesis_rejects_citation_ids_not_in_retrieved_sources(monkeypatch):
    class FakeStructuredModel:
        def with_structured_output(self, _schema):
            return self

        def invoke(self, _prompt):
            return ResearchReport(
                topic="Example library",
                executive_summary="A source-backed summary.",
                key_findings=[
                    {
                        "title": "Finding",
                        "description": "A claim from the retrieved source.",
                        "supporting_evidence": "Version compatibility is documented.",
                        "confidence": "Medium",
                        "citation_ids": ["SRC-01", "SRC-99"],
                    }
                ],
                sentiment_analysis={
                    "overall_sentiment": "Not assessed",
                    "community_consensus": "Not assessed",
                    "expert_perspective": "Not assessed",
                    "controversies_or_risks": [],
                },
                detailed_analysis="Evidence-based analysis.",
                citations=[],
                methodology="LLM",
            )

    monkeypatch.setattr(nodes, "get_llm", lambda: FakeStructuredModel())
    state = create_initial_state("Example library")
    state["google_results"] = [{
        "platform": "Web Search",
        "title": "Official docs",
        "snippet": "Version compatibility is documented.",
        "url": "https://example.com/docs",
    }]

    result = nodes.synthesis_node(state)["final_report"]

    assert [citation["url"] for citation in result["citations"]] == [
        "https://example.com/docs"
    ]
    assert result["key_findings"][0]["citation_ids"] == ["SRC-01"]
