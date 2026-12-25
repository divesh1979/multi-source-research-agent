import json
import time
import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.parse import urlsplit
import httpx
from bs4 import BeautifulSoup
from config import settings

logger = logging.getLogger(__name__)

class SnapshotManager:
    """
    Convert scraped HTML to Markdown and persist timestamped local snapshots.
    """
    def __init__(self, snapshot_dir: Optional[Path] = None):
        self.snapshot_dir = snapshot_dir or settings.snapshot_dir
        try:
            self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"Could not create snapshot directory {self.snapshot_dir}: {e}")

    def _generate_snapshot_id(self, url: str) -> str:
        url_hash = hashlib.md5(url.encode('utf-8')).hexdigest()[:8]
        timestamp = int(time.time())
        return f"snap_{timestamp}_{url_hash}"

    def html_to_clean_markdown(self, html: str, url: str) -> str:
        """Converts raw HTML into clean, structured Markdown text for LLM consumption."""
        soup = BeautifulSoup(html, "html.parser")
        
        # Remove script, style, nav, footer tags
        for element in soup(["script", "style", "nav", "footer", "header", "noscript", "iframe"]):
            element.decompose()
            
        title = soup.title.string.strip() if soup.title and soup.title.string else "Scraped Page Content"
        
        # Extract main text content
        paragraphs = []
        for tag in soup.find_all(['h1', 'h2', 'h3', 'p', 'li']):
            text = tag.get_text(strip=True)
            if len(text) > 20:
                if tag.name in ['h1', 'h2', 'h3']:
                    paragraphs.append(f"\n### {text}\n")
                elif tag.name == 'li':
                    paragraphs.append(f"- {text}")
                else:
                    paragraphs.append(text)
                    
        cleaned_body = "\n\n".join(paragraphs) if paragraphs else "No readable main content extracted."
        
        return f"# {title}\n**Source URL**: {url}\n\n{cleaned_body[:4000]}"

    def save_snapshot(self, url: str, content: str, raw_html: str = "") -> Dict[str, Any]:
        """Saves a structured snapshot file with metadata and returns snapshot details."""
        snapshot_id = self._generate_snapshot_id(url)
        snapshot_filepath = self.snapshot_dir / f"{snapshot_id}.json"
        
        metadata = {
            "snapshot_id": snapshot_id,
            "url": url,
            "timestamp": time.time(),
            "content_length": len(content),
            "markdown_content": content,
            "filepath": str(snapshot_filepath.absolute())
        }
        
        try:
            metadata["persisted"] = True
            with open(snapshot_filepath, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)
            logger.info(f"Snapshot saved: {snapshot_id} for URL: {url}")
        except Exception as e:
            logger.warning(f"Could not save snapshot file for {url}: {e}")
            metadata["filepath"] = None
            metadata["persisted"] = False
            metadata["persistence_error"] = str(e)
            
        return metadata


class BrightDataScraper:
    """
    Try Bright Data and direct HTTP retrieval, returning no page when both fail.
    """
    def __init__(self):
        self.api_key = settings.brightdata_api_key
        self.zone = settings.brightdata_zone
        self.snapshot_manager = SnapshotManager()

    def scrape_url(self, url: str) -> Optional[Dict[str, Any]]:
        """Scrape a real page, returning None when neither configured path succeeds."""
        parsed_url = urlsplit(url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            logger.warning("Skipping invalid scrape URL: %r", url)
            return None

        # 1. Try BrightData Scraping REST Endpoint if API key configured
        if self.api_key:
            try:
                brightdata_url = "https://api.brightdata.com/dca/trigger"
                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }
                payload = {"zone": self.zone, "url": url, "format": "raw"}
                response = httpx.post(brightdata_url, headers=headers, json=payload, timeout=5.0)
                if response.status_code == 200 and response.text.strip():
                    html_content = response.text
                    markdown = self.snapshot_manager.html_to_clean_markdown(html_content, url)
                    if "No readable main content extracted." not in markdown:
                        snapshot = self.snapshot_manager.save_snapshot(url, markdown, html_content)
                        snapshot["scraper_engine"] = "BrightData Web Unlocker"
                        return snapshot
                logger.warning(
                    "BrightData returned HTTP %s or a page without readable content for %s",
                    response.status_code,
                    url,
                )
            except Exception as e:
                logger.warning(f"BrightData API error for {url}: {e}. Falling back to standard scraper.")

        # 2. Direct HTTP scraper fallback
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) WebScraper/1.0"}
            response = httpx.get(url, headers=headers, timeout=5.0, follow_redirects=True)
            response.raise_for_status()
            if response.status_code == 200:
                html_content = response.text
                markdown = self.snapshot_manager.html_to_clean_markdown(html_content, url)
                if "No readable main content extracted." not in markdown:
                    snapshot = self.snapshot_manager.save_snapshot(url, markdown, html_content)
                    snapshot["scraper_engine"] = "HTTP Direct Scraper + SnapshotManager"
                    return snapshot
                logger.warning("Direct scrape returned no readable content for %s", url)
        except Exception as e:
            logger.warning(f"Direct scraping failed for {url}: {e}")

        return None

scraper_tool = BrightDataScraper()
