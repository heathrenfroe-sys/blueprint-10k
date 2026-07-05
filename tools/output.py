"""
Output and delivery tools — webhook delivery, public copy validation, audit archiving.
mcp_make_webhook requires Make.com webhook URLs set in environment variables.
"""
import re
import csv
import pathlib
from datetime import datetime, timezone
from mcp.server.fastmcp import FastMCP

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"\bguaranteed?\b",
    r"\bsure\s+thing\b",
    r"\bstrong\s+buy\b",
    r"\bstrong\s+sell\b",
    r"\bact\s+now\b",
    r"\bdon'?t\s+miss\b",
    r"\bto\s+the\s+moon\b",
    r"\bmoonshot\b",
    r"\bget\s+rich\b",
    r"\b100\s*%\s+(?:guaranteed?|sure|certain)\b",
    r"\bbefore\s+earnings\b",
    r"\bload\s+up\b",
    r"\ball\s+in\b",
    r"\byolo\b",
]

DISCLAIMER_PHRASES = [
    "not investment advice",
    "not a registered investment advisor",
    "educational only",
    "research only",
]

_WEBHOOK_URLS: dict[str, str] = {
    "internal": "",   # set MAKE_WEBHOOK_INTERNAL env var
    "public": "",     # set MAKE_WEBHOOK_PUBLIC env var
}

ARCHIVE_PATH = pathlib.Path("output_archive/posts.csv")
ARCHIVE_FIELDS = ["archived_at", "platform", "posted_at", "post_url", "content_hash"]


def _load_webhook_urls() -> None:
    import os
    _WEBHOOK_URLS["internal"] = os.environ.get("MAKE_WEBHOOK_INTERNAL", "")
    _WEBHOOK_URLS["public"] = os.environ.get("MAKE_WEBHOOK_PUBLIC", "")


def send_webhook(channel: str, payload: dict) -> dict:
    import requests
    _load_webhook_urls()
    url = _WEBHOOK_URLS.get(channel)
    if not url:
        return {
            "success": False,
            "error": f"Webhook URL for channel '{channel}' not configured. "
                     f"Set MAKE_WEBHOOK_{channel.upper()} environment variable.",
            "channel": channel,
        }
    r = requests.post(url, json=payload, timeout=30)
    return {
        "success": r.ok,
        "status_code": r.status_code,
        "channel": channel,
        "response": r.text[:500],
    }


def validate_copy(text: str) -> dict:
    hits = []
    for pattern in BANNED_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            hits.append(pattern.replace(r"\b", "").replace("\\", ""))
    has_disclaimer = any(phrase in text.lower() for phrase in DISCLAIMER_PHRASES)
    return {
        "is_safe": not hits and has_disclaimer,
        "banned_phrases_found": hits,
        "has_disclaimer": has_disclaimer,
        "disclaimer_required": DISCLAIMER_PHRASES[0],
    }


def archive_post(platform: str, content: str, posted_at: str, post_url: str) -> dict:
    ARCHIVE_PATH.parent.mkdir(exist_ok=True)
    write_header = not ARCHIVE_PATH.exists()
    content_hash = __import__("hashlib").sha256(content.encode()).hexdigest()[:12]
    with open(ARCHIVE_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ARCHIVE_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow({
            "archived_at": datetime.now(timezone.utc).isoformat(),
            "platform": platform,
            "posted_at": posted_at,
            "post_url": post_url,
            "content_hash": content_hash,
        })
    return {
        "archived": True,
        "platform": platform,
        "archive_path": str(ARCHIVE_PATH),
        "content_hash": content_hash,
    }


def register_output_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_make_webhook(channel: str, payload: dict) -> dict:
        """
        Fire a Make.com webhook. channel: 'internal' | 'public'.
        Requires MAKE_WEBHOOK_INTERNAL or MAKE_WEBHOOK_PUBLIC env var.
        Internal webhook fans out to Obsidian + Sheets + Slack.
        Public webhook fans out to LinkedIn + Twitter + Instagram + dashboard refresh.
        """
        return send_webhook(channel, payload)

    @mcp.tool()
    def mcp_validate_public_copy(text: str) -> dict:
        """
        Regex-check public-facing copy for banned phrases and required disclaimer.
        Returns {is_safe, banned_phrases_found, has_disclaimer}.
        Must return is_safe=True before any content is published.
        """
        return validate_copy(text)

    @mcp.tool()
    def mcp_archive_public_post(
        platform: str, content: str, posted_at: str, post_url: str
    ) -> dict:
        """
        Append a compliance audit record for every public post.
        Stores: platform, posted_at, post_url, content hash (not full text).
        Archive location: output_archive/posts.csv.
        """
        return archive_post(platform, content, posted_at, post_url)
