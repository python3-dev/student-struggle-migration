from datetime import datetime, timedelta

from fastapi import APIRouter, Response
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from src.app.core.config import settings
from src.app.core.deps import SessionDep
from src.app.modules.posts.feed_service import FeedGenerator
from src.app.modules.posts.models import Post

router = APIRouter()
feed_gen = FeedGenerator(base_url=f"https://{settings.URL}")


@router.get("/rss", response_class=Response)
async def get_rss_feed(session: SessionDep) -> Response:
    """
    Serve the RSS 2.0 feed for the website.
    Limits to the latest 50 published posts.
    """
    stmt = (
        select(Post)
        .where(Post.status == "publish")
        .options(selectinload(Post.authors))
        .order_by(col(Post.published_at).desc())
        .limit(50)
    )
    result = await session.execute(stmt)
    posts = result.scalars().all()

    xml_content = feed_gen.generate_rss(posts)
    return Response(content=xml_content, media_type="application/xml")


@router.get("/sitemap-news.xml", response_class=Response)
async def get_google_news_sitemap(session: SessionDep) -> Response:
    """
    Serve the Google News Sitemap.
    Strictly limits to posts published in the last 48 hours as per Google specs.
    """
    # Google News only accepts articles from the last 2 days
    cutoff_date = datetime.utcnow() - timedelta(days=2)

    stmt = (
        select(Post)
        .where(Post.status == "publish")
        .where(Post.published_at >= cutoff_date)
        .order_by(col(Post.published_at).desc())
        .limit(1000)
    )
    result = await session.execute(stmt)
    posts = result.scalars().all()

    xml_content = feed_gen.generate_sitemap_news(posts)
    return Response(content=xml_content, media_type="application/xml")
