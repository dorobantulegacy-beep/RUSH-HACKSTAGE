"""Build the media result using URLs and the pipeline timing from the backend."""

import math
from collections.abc import Sequence
from typing import TypedDict
from urllib.parse import urlsplit


class RenderedPackage(TypedDict):
    moment_id: str
    processing_time_sec: float
    reel_url: str
    carousel_urls: list[str]
    download_zip_url: str


def build_rendered_package(
    *,
    moment_id: str,
    processing_time_sec: float,
    reel_url: str,
    carousel_urls: Sequence[str],
    download_zip_url: str,
) -> RenderedPackage:
    """Build the agreed result shape after the backend has published this version."""
    if not moment_id or not moment_id.strip():
        raise ValueError("A rendered package requires a moment ID")
    if not math.isfinite(processing_time_sec) or processing_time_sec < 0:
        raise ValueError("Processing time must be finite and non-negative")
    if isinstance(carousel_urls, str) or not 4 <= len(carousel_urls) <= 6:
        raise ValueError("A rendered package requires 4 to 6 carousel URLs")
    slides = list(carousel_urls)
    if len(set(slides)) != len(slides):
        raise ValueError("Carousel URLs must be unique")
    for url in (reel_url, *slides, download_zip_url):
        if not url.startswith("/") or url.startswith("//") or "\\" in url or any(ord(char) < 33 for char in url):
            raise ValueError("Use encoded URLs relative to the backend root")
        parts = urlsplit(url)
        if parts.scheme or parts.netloc or parts.path == "/" or parts.fragment:
            raise ValueError("Use an artifact URL relative to the backend root")
    return RenderedPackage(
        moment_id=moment_id,
        processing_time_sec=float(processing_time_sec),
        reel_url=reel_url,
        carousel_urls=slides,
        download_zip_url=download_zip_url,
    )
