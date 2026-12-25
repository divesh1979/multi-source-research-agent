from typing import List, Dict, Any, Optional
from typing_extensions import TypedDict, Annotated
import operator
from config import settings

class AgentState(TypedDict):
    """
    State passed between nodes in the research workflow.

    List reducers combine results returned by parallel graph branches.
    """
    original_query: str
    google_queries: List[str]
    reddit_queries: List[str]
    max_search_results: int
    max_reddit_posts: int
    google_results: Annotated[List[Dict[str, Any]], operator.add]
    reddit_results: Annotated[List[Dict[str, Any]], operator.add]
    scraped_snapshots: Annotated[List[Dict[str, Any]], operator.add]
    aggregated_context: Optional[str]
    final_report: Optional[Dict[str, Any]]
    execution_logs: Annotated[List[str], operator.add]


def create_initial_state(
    query: str,
    max_search_results: Optional[int] = None,
    max_reddit_posts: Optional[int] = None,
) -> AgentState:
    """Create a fresh graph state with configured or per-run result limits."""
    return {
        "original_query": query.strip(),
        "google_queries": [],
        "reddit_queries": [],
        "max_search_results": (
            settings.max_search_results if max_search_results is None else max_search_results
        ),
        "max_reddit_posts": (
            settings.max_reddit_posts if max_reddit_posts is None else max_reddit_posts
        ),
        "google_results": [],
        "reddit_results": [],
        "scraped_snapshots": [],
        "aggregated_context": "",
        "final_report": None,
        "execution_logs": [],
    }
