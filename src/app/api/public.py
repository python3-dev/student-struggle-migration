from typing import Optional, Sequence

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy.orm import selectinload
from sqlmodel import col, func, select
from sqlmodel.sql._expression_select_cls import SelectOfScalar

from src.app.core.config import settings
from src.app.core.deps import SessionDep
from src.app.core.security import verify_preview_token
from src.app.modules.authors.models import Author
from src.app.modules.posts.models import Post
from src.app.modules.posts.schemas import PostList, PostPublic, PostSearchResults

router = APIRouter()


@router.get("/system/analytics-config")
async def get_analytics_config() -> dict[str, Optional[str]]:
    return {
        "ga_measurement_id": settings.ANALYTICS_GA_ID,
        "chartbeat_uid": settings.ANALYTICS_CHARTBEAT_UID,
        "parsely_apikey": settings.ANALYTICS_PARSELY_APIKEY,
    }


async def get_paginated_posts(
    session: SessionDep, base_query: SelectOfScalar[Post], skip: int, limit: int
) -> PostList:
    """
    Execute a pagination query and return formatted results.
    """
    count_q: SelectOfScalar[int] = select(func.count()).select_from(
        base_query.subquery()
    )
    total: int = (await session.execute(count_q)).scalar_one()

    # SOTA Fix: Added selectinload(Post.featured_media)
    data_q = (
        base_query.options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
        .offset(skip)
        .limit(limit)
        .order_by(col(Post.published_at).desc())
    )
    posts: Sequence[Post] = (await session.execute(data_q)).scalars().all()
    return PostList(data=list(posts), count=total)


@router.get("/authors/{slug}", response_model=Author)
async def get_author_profile(
    slug: str,
    session: SessionDep,
    response: Response,
) -> Author:
    stmt = select(Author).where(Author.slug == slug)
    author: Author | None = (await session.execute(stmt)).scalars().first()
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")

    response.headers["Surrogate-Key"] = f"author-{author.id}"
    return author


@router.get("/authors/{slug}/posts", response_model=PostList)
async def get_posts_by_author(
    slug: str,
    session: SessionDep,
    response: Response,
    skip: int = 0,
    limit: int = 10,
) -> PostList:
    author_stmt = select(Author.id).where(Author.slug == slug)
    author_id = (await session.execute(author_stmt)).scalars().first()
    if not author_id:
        raise HTTPException(status_code=404, detail="Author not found")

    response.headers["Surrogate-Key"] = f"author-posts-{author_id}"

    query = (
        select(Post)
        .where(Post.authors.any(Author.id == author_id))
        .where(Post.status == "publish")
    )
    return await get_paginated_posts(session, query, skip, limit)


@router.get("/posts", response_model=PostList)
async def get_public_posts(
    session: SessionDep,
    response: Response,
    language: Optional[str] = None,
    skip: int = 0,
    limit: int = 10,
) -> PostList:
    response.headers["Surrogate-Key"] = "posts-feed"

    query = select(Post).where(Post.status == "publish")
    if language:
        query = query.where(Post.language == language)

    return await get_paginated_posts(session, query, skip, limit)


@router.get("/posts/{slug}", response_model=PostPublic)
async def get_post_detail(
    slug: str,
    session: SessionDep,
    response: Response,
    preview_token: Optional[str] = Query(default=None),
) -> Post:
    stmt = (
        select(Post)
        .where(Post.slug == slug)
        .options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
    )
    result = await session.execute(stmt)
    post = result.scalars().first()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    if post.status != "publish":
        if not preview_token:
            raise HTTPException(status_code=404, detail="Post not found")

        is_valid = verify_preview_token(preview_token, post.id)
        if not is_valid:
            raise HTTPException(
                status_code=403, detail="Invalid or expired preview token"
            )
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Surrogate-Key"] = f"post-{post.id}"

    return post


@router.get("/posts/{slug}/related", response_model=PostList)
async def get_related_posts(slug: str, session: SessionDep, limit: int = 3) -> PostList:
    stmt = select(Post).where(Post.slug == slug)
    result = await session.execute(stmt)
    post = result.scalars().first()

    if not post or post.embedding is None:
        fallback_q = (
            select(Post)
            .where(Post.status == "publish")
            .where(Post.id != (post.id if post else None))
            .order_by(col(Post.published_at).desc())
            .limit(limit)
        )
        return await get_paginated_posts(session, fallback_q, 0, limit)

    query = (
        select(Post)
        .where(Post.status == "publish")
        .where(Post.id != post.id)
        .order_by(Post.embedding.cosine_distance(post.embedding))
        .limit(limit)
    )
    return await get_paginated_posts(session, query, 0, limit)


@router.get("/search", response_model=PostSearchResults)
async def search_posts(
    session: SessionDep,
    q: str = Query(..., min_length=3, description="Search query"),
    language: str = "simple",
    skip: int = 0,
    limit: int = 10,
) -> PostSearchResults:
    ts_query = func.websearch_to_tsquery(language, q)

    rank_col = func.ts_rank_cd(Post.search_vector, ts_query).label("rank")

    headline_col = func.ts_headline(
        language,
        func.concat(Post.title, " ... ", func.coalesce(Post.excerpt, "")),
        ts_query,
        "StartSel=<b>, StopSel=</b>, MaxWords=35, MinWords=15",
    ).label("headline")

    stmt = (
        select(Post, rank_col, headline_col)
        .where(Post.status == "publish")
        .where(Post.search_vector.op("@@")(ts_query))
        .options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
        .order_by(rank_col.desc())
        .offset(skip)
        .limit(limit)
    )

    result = await session.execute(stmt)
    rows = result.all()

    count_stmt = (
        select(func.count())
        .select_from(Post)
        .where(Post.status == "publish")
        .where(Post.search_vector.op("@@")(ts_query))
    )
    total = (await session.execute(count_stmt)).scalar_one()

    results = []
    for post, rank, headline in rows:
        post_data = PostPublic.model_validate(post)
        hit = {**post_data.model_dump(), "rank": rank, "headline": headline}
        results.append(hit)

    return PostSearchResults(data=results, count=total, query=q)
