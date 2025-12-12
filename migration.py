import asyncio
import hashlib
import os
import random
import string
import sys
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import ParseResult, unquote, urlparse

import aiofiles
import httpx
from selectolax.lexbor import LexborHTMLParser
from sqlalchemy import ScalarResult, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.ext.asyncio.engine import AsyncEngine
from sqlmodel import SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel.sql._expression_select_cls import SelectOfScalar

from models import Media, Post, Term, User

DATABASE_URL = "sqlite+aiosqlite:///wordpress_cache.db"
WP_BASE_URL = "https://studentstruggle.in/wp-json/wp/v2"
SITE_DOMAIN = "studentstruggle.in"
MEDIA_ROOT = Path("media")
PER_PAGE = 50
MAX_CONCURRENT_DOWNLOADS = 5

HTTP_HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://studentstruggle.in/",
}

engine: AsyncEngine = create_async_engine(DATABASE_URL, echo=False)


class AssetManager:
    """
    Handles downloading, deduplicating, and saving media assets.
    """

    def __init__(self, client: httpx.AsyncClient, session: AsyncSession) -> None:
        """
        Initialize the Asset Manager.

        Parameters
        ----------
        client : httpx.AsyncClient
            The HTTP client for downloads.
        session : AsyncSession
            The DB session for tracking assets.
        """
        self.client: httpx.AsyncClient = client
        self.session: AsyncSession = session
        self.semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)
        self.cache: dict[str, str] = {}
        MEDIA_ROOT.mkdir(exist_ok=True)

    async def get_or_download_media(
        self,
        url: str,
        wp_id: int | None = None,
        alt_text: str | None = None,
        date_ref: datetime | None = None,
    ) -> Media | None:
        """
        Process a media URL: check DB, download if new, save metadata.

        Parameters
        ----------
        url : str
            The remote URL.
        wp_id : int | None
            The WordPress Media ID if known.
        alt_text : str | None
            Alternative text.
        date_ref : datetime | None
            Date to organize directory structure (YYYY/MM).

        Returns
        -------
        Media | None
            The Media object or None if failure.
        """
        if not url:
            return None

        clean_url: str = url.split("?")[0]

        if clean_url in self.cache:
            return await self.session.get(Media, int(self.cache[clean_url]))

        stmt: SelectOfScalar[Media] = select(Media).where(Media.source_url == clean_url)
        result: ScalarResult[Media] = await self.session.exec(stmt)
        existing_media: Media | None = result.first()
        if existing_media:
            if wp_id and existing_media.id != wp_id:
                existing_media.id = wp_id
                self.session.add(existing_media)
            return existing_media

        async with self.semaphore:
            try:
                content, mime_type = await self._download_file(url)
            except Exception as e:
                print(f"    [!] Failed to download {url}: {e}")
                return None

        if not content:
            return None

        file_hash: str = hashlib.md5(content).hexdigest()  # noqa: S324

        if date_ref:
            sub_dir: Path = MEDIA_ROOT / f"{date_ref.year}" / f"{date_ref.month:02d}"
        else:
            sub_dir = MEDIA_ROOT / "misc"

        sub_dir.mkdir(parents=True, exist_ok=True)

        parsed: ParseResult = urlparse(clean_url)
        filename: str = os.path.basename(unquote(parsed.path))
        if not filename or "." not in filename:
            ext = ".jpg"
            if mime_type == "image/png":
                ext = ".png"
            elif mime_type == "application/pdf":
                ext = ".pdf"
            filename = f"{file_hash}{ext}"

        local_filepath: Path = sub_dir / filename

        async with aiofiles.open(local_filepath, "wb") as file_:
            await file_.write(content)

        media_obj = Media(
            id=wp_id,
            source_url=clean_url,
            local_path=str(local_filepath),
            mime_type=mime_type,
            file_hash=file_hash,
            alt_text=alt_text,
        )

        if wp_id:
            existing_id_check = await self.session.get(Media, wp_id)
            if existing_id_check:
                existing_id_check.source_url = clean_url
                existing_id_check.local_path = str(local_filepath)
                return existing_id_check

        self.session.add(media_obj)
        await self.session.flush()

        if media_obj.id:
            self.cache[clean_url] = str(media_obj.id)

        return media_obj

    async def _download_file(self, url: str) -> tuple[bytes, str]:
        """
        Helper to download bytes and get mime type.

        Parameters
        ----------
        url : str
            The URL to download.

        Returns
        -------
        tuple[bytes, str]
            File content and MIME type.
        """
        response = await self.client.get(url)
        response.raise_for_status()
        return response.content, response.headers.get("Content-Type", "")


async def init_db() -> None:
    """Creates tables if they do not exist."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


def map_wp_date(wp_date_str: str) -> datetime:
    """
    Parse WP ISO strings into datetime objects.

    Parameters
    ----------
    wp_date_str : str
        ISO 8601 date string.

    Returns
    -------
    datetime
        Parsed datetime object.
    """
    if not wp_date_str:
        return datetime.now(UTC)
    return datetime.fromisoformat(wp_date_str.replace("Z", "+00:00"))


def generate_suffix(k: int = 4) -> str:
    """
    Generates a random suffix for collision resolution.

    Parameters
    ----------
    k : int
        Length of the suffix.

    Returns
    -------
    str
        Random alphanumeric string.
    """
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=k))  # noqa: S311


def extract_permalink(link: str) -> str:
    """
    Extracts the relative path from a full URL to preserve structure.

    Parameters
    ----------
    link : str
        Full URL.

    Returns
    -------
    str
        Relative path.
    """
    if not link:
        return ""
    parsed: ParseResult = urlparse(link)
    return parsed.path


async def fetch_wp_endpoint(
    client: httpx.AsyncClient, endpoint: str, params: dict[str, Any]
) -> list[Any]:
    """
    Fetch all data from a paginated WordPress API endpoint.

    Parameters
    ----------
    client : httpx.AsyncClient
        HTTP client.
    endpoint : str
        API Endpoint.
    params : dict[str, Any]
        Query parameters.

    Returns
    -------
    list[Any]
        List of fetched items.
    """
    all_results = []
    page = 1

    try:
        response: httpx.Response = await client.get(
            endpoint, params={**params, "page": page}
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 400:
            return []
        raise e

    total_pages = int(response.headers.get("X-WP-TotalPages", 0))
    if total_pages == 0:
        return response.json() if isinstance(response.json(), list) else []

    all_results.extend(response.json())

    if total_pages == 1:
        return all_results

    tasks = []
    for p in range(2, total_pages + 1):
        tasks.append(client.get(endpoint, params={**params, "page": p}))

    if tasks:
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        for res in responses:
            if isinstance(res, httpx.Response) and res.status_code == 200:
                all_results.extend(res.json())

    return all_results


async def check_collisions(
    session: AsyncSession,
    model: Any,
    items: list[dict[str, Any]],
    unique_fields: list[str],
) -> dict[str, dict[Any, set[int]]]:
    """
    Checks for unique constraint violations against the DB.

    Parameters
    ----------
    session : AsyncSession
        DB Session.
    model : Any
        SQLModel class.
    items : list[dict]
        Batch of items.
    unique_fields : list[str]
        Fields to check.

    Returns
    -------
    dict[str, dict[Any, set[int]]]
        Map of collisions.
    """
    collision_map: dict[str, dict[Any, set[int]]] = {f: {} for f in unique_fields}

    for field in unique_fields:
        values = []
        for item in items:
            val = item.get(field)
            if isinstance(val, dict):
                val = val.get("rendered")
            if val:
                values.append(val)

        if not values:
            continue

        col_attr = getattr(model, field)
        stmt = select(model.id, col_attr).where(col_attr.in_(values))
        results = await session.exec(stmt)

        for row in results.all():
            existing_id, existing_val = row
            if existing_val not in collision_map[field]:
                collision_map[field][existing_val] = set()
            collision_map[field][existing_val].add(existing_id)

    return collision_map


async def safe_merge_user(
    session: AsyncSession,
    user_data: dict[str, Any],
    collision_map: dict[str, Any],
) -> None:
    """
    Attempts to merge a user with retry logic for integrity errors.

    Parameters
    ----------
    session : AsyncSession
        DB Session.
    user_data : dict
        User data dictionary.
    collision_map : dict
        Pre-calculated collision map.
    """
    uid = user_data["id"]
    login = user_data["slug"]
    nicename = user_data["slug"]
    email = user_data.get("email", f"{user_data['slug']}@example.com")
    name = user_data["name"]

    if login in collision_map["user_login"]:
        other_ids = collision_map["user_login"][login] - {uid}
        if other_ids:
            login = f"{login}-{uid}"

    if nicename in collision_map["user_nicename"]:
        other_ids = collision_map["user_nicename"][nicename] - {uid}
        if other_ids:
            nicename = f"{nicename}-{uid}"

    if login not in collision_map["user_login"]:
        collision_map["user_login"][login] = set()
    collision_map["user_login"][login].add(uid)

    if nicename not in collision_map["user_nicename"]:
        collision_map["user_nicename"][nicename] = set()
    collision_map["user_nicename"][nicename].add(uid)

    for _ in range(3):
        try:
            async with session.begin_nested():
                user = User(
                    id=uid,
                    user_login=login,
                    display_name=name,
                    user_nicename=nicename,
                    user_email=email,
                )
                await session.merge(user)
                return
        except IntegrityError:
            suffix = generate_suffix()
            nicename = f"{nicename}-{suffix}"
            login = f"{login}-{suffix}"


async def sync_users(client: httpx.AsyncClient) -> set[int]:
    """
    Syncs Users and returns a set of valid IDs.

    Parameters
    ----------
    client : httpx.AsyncClient
        HTTP Client.

    Returns
    -------
    set[int]
        Set of valid user IDs.
    """
    print("Syncing Users...")
    users = await fetch_wp_endpoint(client, f"{WP_BASE_URL}/users", {"per_page": 100})
    valid_ids: set[int] = set()

    async with AsyncSession(engine) as session:
        ghost_user = User(
            id=0,
            user_login="unknown-author",
            display_name="Unknown Author",
            user_nicename="unknown-author",
            user_email="unknown@example.com",
        )
        await session.merge(ghost_user)
        valid_ids.add(0)

        collision_data = await check_collisions(
            session, User, users, ["user_login", "user_nicename"]
        )

        for u in users:
            await safe_merge_user(session, u, collision_data)
            valid_ids.add(u["id"])

        await session.commit()
    print(f"  -> Synced {len(users)} Users.")
    return valid_ids


async def sync_terms(client: httpx.AsyncClient) -> None:
    """
    Syncs Taxonomies (Categories and Tags).

    Parameters
    ----------
    client : httpx.AsyncClient
        HTTP Client.
    """
    print("Syncing Taxonomies...")
    cats_task = fetch_wp_endpoint(
        client, f"{WP_BASE_URL}/categories", {"per_page": 100}
    )
    tags_task = fetch_wp_endpoint(client, f"{WP_BASE_URL}/tags", {"per_page": 100})
    cats, tags = await asyncio.gather(cats_task, tags_task)

    all_items = []
    for c in cats:
        c["_tax"] = "category"
        all_items.append(c)
    for t in tags:
        t["_tax"] = "post_tag"
        all_items.append(t)

    async with AsyncSession(engine) as session:
        collision_data = await check_collisions(session, Term, all_items, ["slug"])

        for item in all_items:
            tid = item["id"]
            slug = item["slug"]

            if slug in collision_data["slug"]:
                other_ids = collision_data["slug"][slug] - {tid}
                if other_ids:
                    slug = f"{slug}-{tid}"

            if slug not in collision_data["slug"]:
                collision_data["slug"][slug] = set()
            collision_data["slug"][slug].add(tid)

            t = Term(
                id=tid,
                name=item["name"],
                slug=slug,
                taxonomy=item["_tax"],
                description=item.get("description", ""),
                count=item.get("count", 0),
            )
            await session.merge(t)
        await session.commit()
    print(f"  -> Synced {len(cats)} Categories and {len(tags)} Tags.")


async def sync_media_library(client: httpx.AsyncClient) -> None:
    """
    Syncs the official Media Library metadata and files.

    Parameters
    ----------
    client : httpx.AsyncClient
        HTTP Client.
    """
    print("Syncing Media Library Metadata...")
    media_items = await fetch_wp_endpoint(
        client, f"{WP_BASE_URL}/media", {"per_page": 100}
    )

    async with AsyncSession(engine) as session:
        asset_mgr = AssetManager(client, session)

        for item in media_items:
            source_url = item.get("source_url")
            if not source_url:
                continue

            date_ref = map_wp_date(item.get("date"))
            alt = item.get("alt_text")

            await asset_mgr.get_or_download_media(
                url=source_url, wp_id=item["id"], alt_text=alt, date_ref=date_ref
            )

        await session.commit()
    print(f"  -> Processed {len(media_items)} Media Library items.")


async def process_content_html(
    html_content: str, asset_mgr: AssetManager, date_ref: datetime
) -> str:
    """
    Parses HTML, downloads images, and rewrites srcs to local paths.

    Parameters
    ----------
    html_content : str
        Raw HTML content.
    asset_mgr : AssetManager
        Instance of AssetManager.
    date_ref : datetime
        Reference date for file organization.

    Returns
    -------
    str
        Modified HTML content.
    """
    if not html_content:
        return ""

    parser = LexborHTMLParser(html_content)
    modified = False

    for img in parser.css("img"):
        src: str | None = img.attributes.get("src")
        if not src:
            continue

        if SITE_DOMAIN not in src:
            continue

        media_obj: Media | None = await asset_mgr.get_or_download_media(
            url=src,
            date_ref=date_ref,
        )

        if media_obj:
            img.attributes["src"] = f"/{media_obj.local_path}"
            if "srcset" in img.attributes:
                del img.attributes["srcset"]
            modified = True

    return (parser.html or "") if modified else html_content


async def sync_content(
    client: httpx.AsyncClient,
    last_modified: datetime,
    is_initial: bool,
    valid_user_ids: set[int],
) -> None:
    """
    Syncs content, rewrites HTML, links assets.

    Parameters
    ----------
    client : httpx.AsyncClient
        HTTP Client.
    last_modified : datetime
        Incremental sync timestamp.
    is_initial : bool
        Is initial sync flag.
    valid_user_ids : set[int]
        Set of valid user IDs for ghost author handling.
    """
    params = {
        "per_page": PER_PAGE,
        "status": "publish",
        "_embed": 1,
        "orderby": "modified",
        "order": "asc",
    }
    if not is_initial:
        params["modified_after"] = last_modified.strftime("%Y-%m-%dT%H:%M:%S")

    print("\nSyncing Content...")
    task_posts = fetch_wp_endpoint(client, f"{WP_BASE_URL}/posts", params)
    task_pages = fetch_wp_endpoint(client, f"{WP_BASE_URL}/pages", params)
    raw_posts, raw_pages = await asyncio.gather(task_posts, task_pages)
    all_items = raw_posts + raw_pages

    if not all_items:
        print("  -> No new content found.")
        return

    print(f"  -> Processing {len(all_items)} items...")

    async with AsyncSession(engine) as session:
        asset_mgr = AssetManager(client, session)

        all_referenced_term_ids: set[int] = set()
        for item in all_items:
            all_referenced_term_ids.update(item.get("categories", []))
            all_referenced_term_ids.update(item.get("tags", []))

        term_map: dict[int, Term] = {}
        if all_referenced_term_ids:
            stmt: SelectOfScalar[Term] = select(Term).where(
                col(Term.id).in_(list(all_referenced_term_ids))
            )
            result: ScalarResult[Term] = await session.exec(stmt)
            for term in result.all():
                if term.id is not None:
                    term_map[term.id] = term

        collision_data: dict[str, dict[Any, set[int]]] = await check_collisions(
            session, Post, all_items, ["slug", "guid"]
        )

        for item in all_items:
            pid = item["id"]
            raw_guid = item.get("guid", {}).get("rendered", "")
            raw_slug = item.get("slug", "")
            if not raw_guid:
                continue

            wp_author_id = item.get("author")
            final_author_id = wp_author_id if wp_author_id in valid_user_ids else 0

            raw_link = item.get("link", "")
            permalink: str = extract_permalink(raw_link)

            pub_date: datetime = map_wp_date(item.get("date", ""))
            raw_content = item.get("content", {}).get("rendered", "")

            rewritten_content: str = await process_content_html(
                raw_content, asset_mgr, pub_date
            )

            featured_media_id = item.get("featured_media")
            if featured_media_id == 0:
                featured_media_id = None
            else:
                exists: Media | None = await session.get(Media, featured_media_id)
                if not exists:
                    featured_media_id = None

            if raw_guid in collision_data["guid"]:
                other_ids = collision_data["guid"][raw_guid] - {pid}
                if other_ids:
                    raw_guid = f"{raw_guid}?collision={pid}"

            if raw_slug in collision_data["slug"]:
                other_ids = collision_data["slug"][raw_slug] - {pid}
                if other_ids:
                    raw_slug = f"{raw_slug}-{pid}"

            if raw_guid not in collision_data["guid"]:
                collision_data["guid"][raw_guid] = set()
            collision_data["guid"][raw_guid].add(pid)

            if raw_slug not in collision_data["slug"]:
                collision_data["slug"][raw_slug] = set()
            collision_data["slug"][raw_slug].add(pid)

            post = Post(
                id=pid,
                guid=raw_guid,
                title=item.get("title", {}).get("rendered", ""),
                slug=raw_slug,
                permalink=permalink,
                content=rewritten_content,
                excerpt=item.get("excerpt", {}).get("rendered", ""),
                author_id=final_author_id,
                featured_media_id=featured_media_id,
                parent_id=item.get("parent") if item.get("parent") != 0 else None,
                status=item.get("status"),
                post_type=item.get("type"),
                menu_order=item.get("menu_order", 0),
                published_at=pub_date,
                published_gmt=map_wp_date(item.get("date_gmt", "")),
                modified_at=map_wp_date(item.get("modified", "")),
            )

            linked_terms = []
            item_term_ids = set(item.get("categories", []) + item.get("tags", []))
            for tid in item_term_ids:
                if tid in term_map:
                    linked_terms.append(term_map[tid])

            try:
                async with session.begin_nested():
                    local_post: Post = await session.merge(post)
                local_post.terms = linked_terms
            except IntegrityError:
                post.slug = f"{post.slug}-{generate_suffix()}"
                async with session.begin_nested():
                    local_post = await session.merge(post)
                local_post.terms = linked_terms

        await session.commit()
        print("  -> Database updated successfully.")


async def get_last_modified() -> tuple[datetime, bool]:
    """
    Get the watermark for incremental sync.

    Returns
    -------
    tuple[datetime, bool]
        Last modified timestamp and is_initial flag.
    """
    async with AsyncSession(engine) as session:
        stmt: SelectOfScalar[datetime] = select(Post.modified_at).order_by(
            desc(Post.modified_at)  # type: ignore
        )
        res: ScalarResult[datetime] = await session.exec(stmt)
        last: datetime | None = res.first()
        if last:
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            return last + timedelta(seconds=1), False
        return datetime.now(UTC) - timedelta(days=365 * 20), True


async def run_migration() -> None:
    """Main entry point."""
    print("--- WordPress to SQLModel Advanced Migration ---\n")
    await init_db()
    async with httpx.AsyncClient(
        timeout=60.0,
        follow_redirects=True,
        verify=False,  # noqa: S501
        headers=HTTP_HEADERS,
    ) as client:
        valid_user_ids: set[int] = await sync_users(client)
        await sync_terms(client)

        await sync_media_library(client)

        last_mod, is_init = await get_last_modified()
        msg: str = (
            f"Initial Sync ({last_mod.year})"
            if is_init
            else f"Incremental Sync ({last_mod})"
        )
        print(f"Detected {msg}...")

        await sync_content(client, last_mod, is_init, valid_user_ids)

    print("\n--- Migration Completed Successfully ---")


if __name__ == "__main__":
    try:
        asyncio.run(run_migration())
    except Exception:
        traceback.print_exc(file=sys.stderr)
