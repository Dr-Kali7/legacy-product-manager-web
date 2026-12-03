"""
Helpers for storing blog content as plain text while generating HTML when needed.
"""

import html
import re


def normalize_blog_content(content: str | None) -> str:
    """Normalize editor-entered blog content into a clean plain-text value."""
    if not content:
        return ""

    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def html_to_plain_text(content_html: str | None) -> str:
    """Convert simple HTML blog content into readable plain text."""
    if not content_html:
        return ""

    content = re.sub(r"<\s*br\s*/?\s*>", "\n", content_html, flags=re.IGNORECASE)
    content = re.sub(r"<\s*/p\s*>", "\n\n", content, flags=re.IGNORECASE)
    content = re.sub(r"<\s*/h[1-6]\s*>", "\n\n", content, flags=re.IGNORECASE)
    content = re.sub(r"<[^>]+>", "", content)
    content = html.unescape(content)
    return normalize_blog_content(content)


def plain_text_to_html(content: str | None) -> str:
    """Convert plain-text blog content into basic HTML paragraphs."""
    normalized = normalize_blog_content(content)
    if not normalized:
        return ""

    paragraphs = []
    for paragraph in normalized.split("\n\n"):
        escaped_paragraph = html.escape(paragraph).replace("\n", "<br>")
        paragraphs.append(f"<p>{escaped_paragraph}</p>")
    return "".join(paragraphs)
