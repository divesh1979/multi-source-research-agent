import logging
from typing import List, Dict, Any, Optional
import httpx
from config import settings

logger = logging.getLogger(__name__)

def execute_google_search(query: str, max_results: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Fetches web search results using SerpAPI, Tavily, or DuckDuckGo's HTML endpoint.
    Returns structured web search items.
    """
    limit = max_results if max_results is not None else settings.max_search_results
    if limit <= 0 or not query.strip():
        return []
    results: List[Dict[str, Any]] = []

    # 1. Try SerpAPI if configured
    if settings.serpapi_api_key:
        try:
            response = httpx.get(
                "https://serpapi.com/search",
                params={
                    "q": query,
                    "api_key": settings.serpapi_api_key,
                    "engine": "google",
                    "num": limit,
                },
                timeout=5.0,
            )
            response.raise_for_status()
            if response.status_code == 200:
                data = response.json()
                for item in data.get("organic_results", [])[:limit]:
                    results.append({
                        "platform": "Web Search",
                        "title": item.get("title", "Untitled"),
                        "snippet": item.get("snippet", ""),
                        "url": item.get("link", "#"),
                        "source": "SerpAPI"
                    })
                if results:
                    return results
        except Exception as e:
            logger.warning(f"SerpAPI search failed: {e}. Attempting fallbacks.")

    # 2. Try Tavily API if configured
    if settings.tavily_api_key:
        try:
            url = "https://api.tavily.com/search"
            payload = {"api_key": settings.tavily_api_key, "query": query, "max_results": limit}
            response = httpx.post(url, json=payload, timeout=5.0)
            response.raise_for_status()
            if response.status_code == 200:
                data = response.json()
                for item in data.get("results", []):
                    results.append({
                        "platform": "Web Search",
                        "title": item.get("title", "Untitled"),
                        "snippet": item.get("content", ""),
                        "url": item.get("url", "#"),
                        "source": "Tavily"
                    })
                if results:
                    return results
        except Exception as e:
            logger.warning(f"Tavily search failed: {e}. Attempting fallbacks.")

    # 3. Fallback: Public HTML Search / DuckDuckGo Lite API
    try:
        ddg_url = "https://html.duckduckgo.com/html/"
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
        response = httpx.get(ddg_url, params={"q": query}, headers=headers, timeout=5.0)
        response.raise_for_status()
        if response.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, "html.parser")
            for result in soup.select(".result")[:limit]:
                title_tag = result.select_one(".result__title a")
                snippet_tag = result.select_one(".result__snippet")
                
                title = title_tag.get_text(strip=True) if title_tag else "Search Result"
                snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""
                href = title_tag.get("href", "") if title_tag else ""
                if not href.startswith(("http://", "https://")):
                    continue
                    
                results.append({
                    "platform": "Web Search",
                    "title": title,
                    "snippet": snippet,
                    "url": href,
                    "source": "DuckDuckGo Fallback"
                })
            if results:
                return results
    except Exception as e:
        logger.warning(f"DuckDuckGo fallback search failed: {e}")

    return []
