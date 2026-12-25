import logging
from typing import List, Dict, Any, Optional
import httpx
from config import settings

logger = logging.getLogger(__name__)

def execute_reddit_search(query: str, max_posts: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Retrieves relevant Reddit discussions, top comments, and community sentiments.
    Uses PRAW when configured, then tries Reddit's public JSON search endpoint.
    """
    limit = max_posts if max_posts is not None else settings.max_reddit_posts
    if limit <= 0 or not query.strip():
        return []
    results: List[Dict[str, Any]] = []

    # 1. PRAW API integration if credentials are present
    if settings.reddit_client_id and settings.reddit_client_secret:
        try:
            import praw
            reddit = praw.Reddit(
                client_id=settings.reddit_client_id,
                client_secret=settings.reddit_client_secret,
                user_agent=settings.reddit_user_agent
            )
            for submission in reddit.subreddit("all").search(query, limit=limit):
                submission.comments.replace_more(limit=0)
                top_comments = [c.body for c in submission.comments[:3]]
                results.append({
                    "platform": "Reddit",
                    "title": submission.title,
                    "author": str(submission.author),
                    "subreddit": submission.subreddit.display_name,
                    "score": submission.score,
                    "num_comments": submission.num_comments,
                    "body": submission.selftext[:500],
                    "top_comments": top_comments,
                    "url": f"https://www.reddit.com{submission.permalink}",
                    "source": "Reddit PRAW API"
                })
            if results:
                return results
        except Exception as e:
            logger.warning(f"PRAW API failed: {e}. Attempting public JSON endpoints.")

    # 2. Public Reddit JSON API Endpoint
    try:
        url = "https://www.reddit.com/search.json"
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) MultiSourceAgent/1.0"}
        response = httpx.get(
            url,
            params={"q": query, "limit": limit, "sort": "relevance"},
            headers=headers,
            timeout=5.0,
        )
        response.raise_for_status()
        if response.status_code == 200:
            data = response.json()
            posts = data.get("data", {}).get("children", [])
            for post in posts:
                pdata = post.get("data", {})
                results.append({
                    "platform": "Reddit",
                    "title": pdata.get("title", ""),
                    "subreddit": pdata.get("subreddit", ""),
                    "score": pdata.get("score", 0),
                    "num_comments": pdata.get("num_comments", 0),
                    "body": pdata.get("selftext", "")[:400],
                    "url": f"https://www.reddit.com{pdata.get('permalink', '')}",
                    "source": "Reddit Public JSON API"
                })
            if results:
                return results
    except Exception as e:
        logger.warning(f"Reddit JSON endpoint failed: {e}")

    return []
