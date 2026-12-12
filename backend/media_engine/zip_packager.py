"""Export an already-rendered RUSH media snapshot to a verified ZIP."""

import re
import shutil
from collections.abc import Sequence
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from .preprocessor import _destination_path, _source_path, _staged_output


_MOMENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")


class MediaExportError(RuntimeError):
    """A download archive could not be published."""


def export_zip(
    moment_id: str,
    reel: Path,
    slides: Sequence[Path],
    caption: str,
    hashtags: Sequence[str],
    destination_dir: Path | str,
) -> Path:
    """Write the ZIP for a coherent snapshot in its caller-selected directory.

    The caller authorizes the input files and serializes competing revisions or
    uses a separate destination directory for each published snapshot.
    """
    if _MOMENT_ID.fullmatch(moment_id) is None:
        raise ValueError("Invalid moment ID for ZIP naming")
    ordered = tuple(slides)
    if not 4 <= len(ordered) <= 6:
        raise ValueError("A media export requires 4 to 6 slides")
    slide_names = tuple(f"slide_{index:02}.jpg" for index in range(1, len(ordered) + 1))
    if tuple(path.name for path in ordered) != slide_names:
        raise ValueError("Slides must have consecutive names matching their carousel order")
    if reel.name != "reel_final.mp4":
        raise ValueError("The export video must be named reel_final.mp4")
    if isinstance(hashtags, str):
        raise ValueError("Pass hashtags as a sequence of strings")

    destination = Path(destination_dir).absolute() / f"rush_pack_{moment_id}.zip"
    members = tuple(zip(("reel_final.mp4", *slide_names), (reel, *ordered), strict=True))
    text = "\n\n".join(part for part in (caption.strip(), " ".join(tag.strip() for tag in hashtags).strip()) if part)
    caption_bytes = (text + "\n").encode("utf-8")
    expected_names = ["reel_final.mp4", *slide_names, "caption.txt"]

    try:
        resolved_members = tuple((name, _source_path(path)) for name, path in members)
        for _, source in resolved_members:
            _destination_path(source, destination)
        with _staged_output(destination) as staged:
            with ZipFile(staged, "w", compression=ZIP_STORED) as archive:
                for name, source in resolved_members:
                    entry = ZipInfo(name)
                    entry.file_size = source.stat().st_size
                    if not entry.file_size:
                        raise MediaExportError(f"Media artifact is empty: {name}")
                    with source.open("rb") as media, archive.open(entry, "w") as member:
                        shutil.copyfileobj(media, member)
                archive.writestr(ZipInfo("caption.txt"), caption_bytes)
            with ZipFile(staged) as archive:
                if (
                    archive.namelist() != expected_names
                    or archive.testzip() is not None
                    or archive.read("caption.txt") != caption_bytes
                ):
                    raise MediaExportError(f"ZIP verification failed for {destination.name}")
    except (OSError, BadZipFile) as exc:
        raise MediaExportError(f"Could not export {destination.name}: {exc}") from exc
    return destination
