from datetime import datetime
from typing import Sequence

from lxml import etree

from src.app.core.config import settings
from src.app.modules.posts.models import Post


class FeedGenerator:
    """
    Service for generating XML feeds (RSS 2.0 and Google News Sitemaps).
    """

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.namespaces = {
            "news": "http://www.google.com/schemas/sitemap-news/0.9",
            "image": "http://www.google.com/schemas/sitemap-image/1.1",
        }

    def generate_rss(self, posts: Sequence[Post]) -> bytes:
        """
        Generate an RSS 2.0 XML feed.

        Parameters
        ----------
        posts : Sequence[Post]
            List of published posts to include in the feed.

        Returns
        -------
        bytes
            The raw XML byte string.
        """
        root = etree.Element("rss", version="2.0")
        channel = etree.SubElement(root, "channel")

        etree.SubElement(channel, "title").text = settings.PROJECT_NAME
        etree.SubElement(channel, "link").text = self.base_url
        etree.SubElement(
            channel, "description"
        ).text = f"Latest updates from {settings.PROJECT_NAME}"
        etree.SubElement(channel, "lastBuildDate").text = datetime.utcnow().strftime(
            "%a, %d %b %Y %H:%M:%S GMT"
        )
        etree.SubElement(channel, "language").text = "en-us"

        for post in posts:
            item = etree.SubElement(channel, "item")
            etree.SubElement(item, "title").text = post.title

            # Construct absolute URL
            link = f"{self.base_url}{post.permalink}"
            etree.SubElement(item, "link").text = link
            etree.SubElement(item, "guid", isPermaLink="true").text = link

            # PubDate
            if post.published_at:
                pub_date = post.published_at.strftime("%a, %d %b %Y %H:%M:%S GMT")
                etree.SubElement(item, "pubDate").text = pub_date

            # Description (Excerpt)
            if post.excerpt:
                etree.SubElement(item, "description").text = post.excerpt

            # Author (RSS <author> technically requires email, using dc:creator style if strictly 2.0)
            # We map the first author if available
            if post.authors:
                etree.SubElement(item, "author").text = (
                    post.authors[0].email or "noreply@studentstruggle.in"
                )

        return etree.tostring(
            root, pretty_print=True, xml_declaration=True, encoding="UTF-8"
        )

    def generate_sitemap_news(self, posts: Sequence[Post]) -> bytes:
        """
        Generate a Google News compatible Sitemap XML.

        Parameters
        ----------
        posts : Sequence[Post]
            List of posts published in the last 48 hours (Google News requirement).

        Returns
        -------
        bytes
            The raw XML byte string.
        """
        # Google News Sitemaps use the urlset root
        root = etree.Element(
            "urlset",
            xmlns="http://www.sitemaps.org/schemas/sitemap/0.9",
            nsmap=self.namespaces,
        )

        for post in posts:
            url_node = etree.SubElement(root, "url")

            # Location
            loc = f"{self.base_url}{post.permalink}"
            etree.SubElement(url_node, "loc").text = loc

            # News Metadata
            news_node = etree.SubElement(
                url_node, "{http://www.google.com/schemas/sitemap-news/0.9}news"
            )

            # Publication
            pub_node = etree.SubElement(
                news_node, "{http://www.google.com/schemas/sitemap-news/0.9}publication"
            )
            etree.SubElement(
                pub_node, "{http://www.google.com/schemas/sitemap-news/0.9}name"
            ).text = settings.PROJECT_NAME
            etree.SubElement(
                pub_node, "{http://www.google.com/schemas/sitemap-news/0.9}language"
            ).text = post.language or "en"

            # Publication Date
            if post.published_at:
                etree.SubElement(
                    news_node,
                    "{http://www.google.com/schemas/sitemap-news/0.9}publication_date",
                ).text = post.published_at.isoformat()

            # Title
            etree.SubElement(
                news_node, "{http://www.google.com/schemas/sitemap-news/0.9}title"
            ).text = post.title

        return etree.tostring(
            root, pretty_print=True, xml_declaration=True, encoding="UTF-8"
        )
