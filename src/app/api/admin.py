from typing import Any, Optional, Sequence
from uuid import UUID

import nh3
from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import desc, select

from src.app.core.context import get_request_user_id
from src.app.core.deps import CurrentUser, SessionDep, get_current_editor
from src.app.modules.ai.schemas import LinkSuggestion, SEOAnalysisResult, TagSuggestion
from src.app.modules.ai.service import AgentService
from src.app.modules.authors.models import Author
from src.app.modules.links import PostAuthorLink, PostTermLink
from src.app.modules.posts.blocks import ContentBlock
from src.app.modules.posts.embedding_service import (
    update_post_embedding,
    update_term_embedding,
)
from src.app.modules.posts.models import Post, PostRevision
from src.app.modules.posts.schemas import (
    PostCreate,
    PostPublic,
    PostRevisionPublic,
    PostUpdate,
)
from src.app.modules.posts.service import PostQueryService
from src.app.modules.taxonomy.models import Term
from src.app.modules.webhooks.service import get_subscribers, trigger_webhook

router = APIRouter(dependencies=[Depends(get_current_editor)])
ai_agent = AgentService()
query_service = PostQueryService()


def sanitize_blocks(blocks: list[ContentBlock]) -> list[dict[str, Any]]:
    """
    Iterate through blocks and sanitize text fields using Rust (nh3).
    """
    cleaned_blocks = []
    for block in blocks:
        b_dict = block.model_dump()

        if block.type in ["paragraph", "quote"]:
            if "text" in b_dict and b_dict["text"]:
                b_dict["text"] = nh3.clean(
                    b_dict["text"],
                    tags={"b", "i", "strong", "em", "a", "span"},
                    attributes={"a": {"href", "target"}},
                )

        cleaned_blocks.append(b_dict)
    return cleaned_blocks


async def run_term_embedding_task(term_id: UUID) -> None:
    from src.app.core.db import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        await update_term_embedding(term_id, session)


async def run_post_embedding_task(post_id: UUID) -> None:
    from src.app.core.db import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        await update_post_embedding(post_id, session)


@router.post("/terms", response_model=Term)
async def create_term(
    session: SessionDep, term: Term, background_tasks: BackgroundTasks
) -> Term:
    session.add(term)
    await session.commit()
    await session.refresh(term)
    background_tasks.add_task(run_term_embedding_task, term.id)
    return term


@router.patch("/terms/{term_id}", response_model=Term)
async def update_term(
    term_id: UUID,
    session: SessionDep,
    term_in: Term,
    background_tasks: BackgroundTasks,
) -> Term:
    db_term: Term | None = await session.get(Term, term_id)
    if not db_term:
        raise HTTPException(404, "Term not found")
    term_data = term_in.model_dump(exclude_unset=True)
    db_term.sqlmodel_update(term_data)
    session.add(db_term)
    await session.commit()
    await session.refresh(db_term)
    background_tasks.add_task(run_term_embedding_task, db_term.id)
    return db_term


@router.delete("/terms/{term_id}")
async def delete_term(term_id: UUID, session: SessionDep) -> dict[str, bool]:
    db_term: Term | None = await session.get(Term, term_id)
    if not db_term:
        raise HTTPException(404, "Term not found")
    await session.delete(db_term)
    await session.commit()
    return {"ok": True}


@router.post("/authors", response_model=Author)
async def create_author(
    session: SessionDep, author: Author, current_user: CurrentUser
) -> Author:
    author.user_id = current_user.id
    session.add(author)
    await session.commit()
    await session.refresh(author)
    return author


@router.post("/posts", response_model=PostPublic)
async def create_post(
    session: SessionDep,
    post_in: PostCreate,
    background_tasks: BackgroundTasks,
    author_ids: list[UUID] = Body(..., min_items=1),
    term_ids: list[UUID] = Body(default=[]),
) -> Post:
    generated_guid: str = f"https://studentstruggle.in/p/{post_in.slug}"
    generated_permalink: str = f"/posts/{post_in.slug}"
    clean_content = sanitize_blocks(post_in.content)
    post_data = post_in.model_dump()
    post_data["content"] = clean_content

    post = Post(
        **post_data,
        guid=generated_guid,
        permalink=generated_permalink,
    )

    session.add(post)
    await session.commit()

    for a_id in author_ids:
        session.add(PostAuthorLink(post_id=post.id, author_id=a_id))

    if term_ids:
        for t_id in term_ids:
            session.add(PostTermLink(post_id=post.id, term_id=t_id))

    await session.commit()

    # SOTA Fix: Eager load ALL relationships to prevent MissingGreenlet in Pydantic
    stmt = (
        select(Post)
        .where(Post.id == post.id)
        .options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
    )
    result = await session.execute(stmt)
    final_post: Post = result.scalars().one()

    payload = PostPublic.model_validate(final_post).model_dump(mode="json")
    subscribers = await get_subscribers(session, "post.created")
    for sub in subscribers:
        background_tasks.add_task(
            trigger_webhook,
            url=sub.url,
            secret=sub.secret,
            event="post.created",
            data=payload,
        )

    background_tasks.add_task(run_post_embedding_task, final_post.id)
    return final_post


@router.patch("/posts/{post_id}", response_model=PostPublic)
async def update_post(
    post_id: UUID,
    session: SessionDep,
    post_update: PostUpdate,
    background_tasks: BackgroundTasks,
    term_ids: list[UUID] | None = None,
) -> Post:
    db_post: Post | None = await session.get(Post, post_id)
    if not db_post:
        raise HTTPException(404, "Post not found")

    revision = PostRevision(
        post_id=db_post.id,
        title=db_post.title,
        slug=db_post.slug,
        content=db_post.content,
        excerpt=db_post.excerpt,
        meta_title=db_post.meta_title,
        meta_description=db_post.meta_description,
        revision_author_id=get_request_user_id(),
    )
    session.add(revision)

    update_data = post_update.model_dump(exclude_unset=True)
    if "content" in update_data and post_update.content:
        update_data["content"] = sanitize_blocks(post_update.content)

    db_post.sqlmodel_update(update_data)

    if term_ids is not None:
        statement = select(PostTermLink).where(PostTermLink.post_id == post_id)
        results = await session.execute(statement)
        existing_links: Sequence[PostTermLink] = results.scalars().all()
        for link in existing_links:
            await session.delete(link)
        for t_id in term_ids:
            session.add(PostTermLink(post_id=post_id, term_id=t_id))

    session.add(db_post)
    await session.commit()

    # SOTA Fix: Eager load ALL relationships
    stmt = (
        select(Post)
        .where(Post.id == post_id)
        .options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
    )
    result = await session.execute(stmt)
    final_post: Post = result.scalars().one()

    background_tasks.add_task(run_post_embedding_task, final_post.id)
    return final_post


@router.delete("/posts/{post_id}")
async def delete_post(post_id: UUID, session: SessionDep) -> dict[str, bool]:
    db_post: Post | None = await session.get(Post, post_id)
    if not db_post:
        raise HTTPException(404, "Post not found")

    stmt = select(PostTermLink).where(PostTermLink.post_id == post_id)
    results = await session.execute(stmt)
    links = results.scalars().all()
    for link in links:
        await session.delete(link)

    await session.delete(db_post)
    await session.commit()
    return {"ok": True}


@router.get("/posts/{post_id}/revisions", response_model=list[PostRevisionPublic])
async def list_post_revisions(
    post_id: UUID, session: SessionDep
) -> Sequence[PostRevision]:
    stmt = (
        select(PostRevision)
        .where(PostRevision.post_id == post_id)
        .order_by(desc(PostRevision.created_at))
    )
    result = await session.execute(stmt)
    return result.scalars().all()


@router.post(
    "/posts/{post_id}/revisions/{revision_id}/revert", response_model=PostPublic
)
async def revert_post_revision(
    post_id: UUID,
    revision_id: UUID,
    session: SessionDep,
    background_tasks: BackgroundTasks,
) -> Post:
    db_post: Post | None = await session.get(Post, post_id)
    target_revision: PostRevision | None = await session.get(PostRevision, revision_id)

    if not db_post or not target_revision:
        raise HTTPException(404, "Post or Revision not found")

    if target_revision.post_id != post_id:
        raise HTTPException(400, "Revision does not belong to this post")

    current_snapshot = PostRevision(
        post_id=db_post.id,
        title=db_post.title,
        slug=db_post.slug,
        content=db_post.content,
        excerpt=db_post.excerpt,
        meta_title=db_post.meta_title,
        meta_description=db_post.meta_description,
        revision_author_id=get_request_user_id(),
    )
    session.add(current_snapshot)

    db_post.title = target_revision.title
    db_post.slug = target_revision.slug
    db_post.content = target_revision.content
    db_post.excerpt = target_revision.excerpt
    db_post.meta_title = target_revision.meta_title
    db_post.meta_description = target_revision.meta_description

    session.add(db_post)
    await session.commit()

    # SOTA Fix: Eager load ALL relationships
    stmt = (
        select(Post)
        .where(Post.id == post_id)
        .options(
            selectinload(Post.authors),
            selectinload(Post.terms),
            selectinload(Post.featured_media),
        )
    )
    result = await session.execute(stmt)
    final_post: Post = result.scalars().one()

    background_tasks.add_task(run_post_embedding_task, final_post.id)
    return final_post


@router.get("/posts/search/blocks", response_model=list[PostPublic])
async def search_posts_by_block_content(
    session: SessionDep, type: str, q: Optional[str] = None, limit: int = 10
) -> Sequence[Post]:
    return await query_service.search_posts_by_block(
        session, block_type=type, content_query=q, limit=limit
    )


@router.get("/stats/blocks")
async def get_content_stats(session: SessionDep) -> list[dict[str, Any]]:
    return await query_service.get_stats_by_block_type(session)


@router.get("/posts/{post_id}/agents/tags", response_model=list[TagSuggestion])
async def agent_suggest_tags(post_id: UUID, session: SessionDep) -> list[TagSuggestion]:
    return await ai_agent.suggest_tags(session, post_id)


@router.get("/posts/{post_id}/agents/links", response_model=list[LinkSuggestion])
async def agent_suggest_links(
    post_id: UUID, session: SessionDep
) -> list[LinkSuggestion]:
    return await ai_agent.suggest_links(session, post_id)


@router.get("/posts/{post_id}/agents/seo", response_model=SEOAnalysisResult)
async def agent_analyze_seo(post_id: UUID, session: SessionDep) -> SEOAnalysisResult:
    return await ai_agent.analyze_seo(session, post_id)
