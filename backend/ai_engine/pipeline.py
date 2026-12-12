"""High-level async/sync orchestration entrypoints for Omul 3 (orchestrator.py) and CLI.

Runs Photo Culling and Video Highlighting concurrently via asyncio.gather + to_thread,
then generates brand-aligned copy grounded in the chosen visuals.
"""

from __future__ import annotations

import asyncio
from typing import Sequence

from google import genai

from .client import get_gemini_client
from .copywriter import generate_copy
from .photo_culler import cull_photos
from .schemas import (
    AIPackage,
    BrandProfileInput,
    CarouselSelection,
    MediaAssetInput,
    ReelEDL,
)
from .video_highlighter import highlight_videos


async def run_photo_branch(
    photos: Sequence[MediaAssetInput],
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> CarouselSelection:
    return await asyncio.to_thread(
        cull_photos,
        photos,
        brand,
        artist_name,
        stage_name,
        client=client,
        model=model,
    )


async def run_video_branch(
    videos: Sequence[MediaAssetInput],
    brand: BrandProfileInput,
    artist_name: str,
    stage_name: str,
    *,
    client: genai.Client | None = None,
    model: str | None = None,
) -> ReelEDL:
    return await asyncio.to_thread(
        highlight_videos,
        videos,
        brand,
        artist_name,
        stage_name,
        client=client,
        model=model,
    )


async def run_ai_pipeline_async(
    *,
    moment_id: str,
    artist_name: str,
    stage_name: str,
    brand: BrandProfileInput,
    assets: Sequence[MediaAssetInput],
    client: genai.Client | None = None,
    model: str | None = None,
) -> AIPackage:
    """Runs Photo Culler + Video Highlighter in parallel, then Copywriter -> AIPackage."""
    active_client = client or get_gemini_client()
    photos = [a for a in assets if a.media_type == "photo"]
    videos = [a for a in assets if a.media_type == "video"]

    carousel, reel_edl = await asyncio.gather(
        run_photo_branch(
            photos,
            brand,
            artist_name,
            stage_name,
            client=active_client,
            model=model,
        ),
        run_video_branch(
            videos,
            brand,
            artist_name,
            stage_name,
            client=active_client,
            model=model,
        ),
    )

    cover_headline, copy_pkg = await asyncio.to_thread(
        generate_copy,
        brand,
        artist_name,
        stage_name,
        carousel=carousel,
        reel_edl=reel_edl,
        client=active_client,
        model=model,
    )
    carousel.cover_headline = cover_headline

    return AIPackage(
        moment_id=moment_id,
        artist_name=artist_name,
        stage_name=stage_name,
        carousel=carousel,
        reel_edl=reel_edl,
        copy=copy_pkg,
    )


def run_ai_pipeline(
    *,
    moment_id: str,
    artist_name: str,
    stage_name: str,
    brand: BrandProfileInput,
    assets: Sequence[MediaAssetInput],
    client: genai.Client | None = None,
    model: str | None = None,
) -> AIPackage:
    """Synchronous convenience wrapper around run_ai_pipeline_async."""
    return asyncio.run(
        run_ai_pipeline_async(
            moment_id=moment_id,
            artist_name=artist_name,
            stage_name=stage_name,
            brand=brand,
            assets=assets,
            client=client,
            model=model,
        )
    )
