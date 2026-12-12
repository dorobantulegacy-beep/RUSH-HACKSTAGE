"""Repeatable local media checks with generated fixtures."""

import math
import shutil
import struct
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image

from backend.media_engine.contracts import build_rendered_package
from backend.media_engine.photo_renderer import CarouselPhoto, PhotoRenderError, render_carousel, rerender_carousel
from backend.media_engine.preprocessor import get_video_metadata, make_photo_thumb, make_video_proxy
from backend.media_engine.reel_renderer import ReelSegment, render_reel
from backend.media_engine.zip_packager import MediaExportError, export_zip


def _photos(root: Path, count: int) -> list[CarouselPhoto]:
    result = []
    for index in range(count):
        path = root / f"photo-{index}.jpg"
        Image.new("RGB", (480, 320), (index * 40, 35, 185)).save(path)
        result.append(CarouselPhoto(path))
    return result


def _ffmpeg(*args: str | Path) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)],
        check=True,
        stdout=subprocess.PIPE,
        timeout=30,
    ).stdout


class PhotoTests(unittest.TestCase):
    def test_exif_thumbnail_keeps_original(self) -> None:
        with TemporaryDirectory() as workdir:
            root = Path(workdir)
            source = root / "rotated.jpg"
            exif = Image.Exif()
            exif[274] = 6
            Image.new("RGB", (1600, 800), "red").save(source, exif=exif)
            before = source.read_bytes()
            thumb = make_photo_thumb(source, root / "thumb.jpg")
            with Image.open(thumb) as image:
                self.assertEqual(image.size, (512, 1024))
                self.assertIsNone(image.getexif().get(274))
            self.assertEqual(source.read_bytes(), before)

    def test_reorder_and_failed_render_preserve_published_version(self) -> None:
        with TemporaryDirectory() as workdir:
            root = Path(workdir)
            photos = _photos(root, 5)
            initial = render_carousel(photos, root / "initial")
            old = [path.read_bytes() for path in initial]
            updated = rerender_carousel(photos[:4][::-1], root / "updated")
            self.assertEqual(updated[0].read_bytes(), old[3])
            self.assertEqual(len(updated), 4)
            with Image.open(updated[0]) as image:
                self.assertEqual(image.size, (1080, 1350))
            invalid = root / "corrupt.jpg"
            invalid.write_bytes(b"bad photo")
            with self.assertRaises(PhotoRenderError):
                rerender_carousel([*photos[:3], CarouselPhoto(invalid)], root / "failed")
            self.assertFalse((root / "failed").exists())
            self.assertFalse(list(root.glob(".rush-carousel-*")))
            self.assertEqual([path.read_bytes() for path in initial], old)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
class VideoAndExportTests(unittest.TestCase):
    def test_short_audio_in_original_and_reel_zip_roundtrip(self) -> None:
        with TemporaryDirectory(prefix="rush test - ") as workdir:
            root = Path(workdir)
            landscape = root / "sunet scurt.mp4"
            _ffmpeg(
                "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=25",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=0.4",
                "-t", "5.5", "-c:v", "libx264", "-c:a", "aac", landscape,
            )
            portrait = root / "vertical.mp4"
            _ffmpeg(
                "-f", "lavfi", "-i", "testsrc2=size=270x480:rate=24",
                "-f", "lavfi", "-i", "sine=frequency=660",
                "-t", "5.5", "-c:v", "libx264", "-c:a", "aac", portrait,
            )
            proxy = make_video_proxy(portrait, root / "proxy.mp4")
            self.assertEqual(get_video_metadata(proxy)["height"], 480)
            cuts = [
                ReelSegment(landscape, 1, 5),
                ReelSegment(portrait, 0.32, 4.32),
                ReelSegment(landscape, 1.25, 5.25),
                ReelSegment(portrait, 0.5, 4.5),
            ]
            reel = render_reel(cuts, root / "reel_final.mp4", resolution=(720, 1280))
            result = get_video_metadata(reel)
            self.assertAlmostEqual(result["duration_sec"], 16, places=2)
            self.assertEqual((result["width"], result["height"], result["fps"]), (720, 1280, 30))
            self.assertEqual((result["audio_codec"], result["audio_channels"]), ("aac", 2))
            _ffmpeg("-xerror", "-i", reel, "-f", "null", "-")
            self.assertLess(self._rms_at(reel, "2"), 20)
            self.assertGreater(self._rms_at(reel, "6"), 400)

            slides = render_carousel(_photos(root, 4), root / "rendered")
            exported = export_zip("moment_demo", reel, slides, "Muzică pe scenă", ["#RUSH"], root / "exports")
            before = exported.read_bytes()
            with ZipFile(exported) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.namelist(), [reel.name, *(slide.name for slide in slides), "caption.txt"])
                self.assertEqual(archive.read("caption.txt").decode("utf-8"), "Muzică pe scenă\n\n#RUSH\n")
            slides[-1].write_bytes(b"")
            with self.assertRaises(MediaExportError):
                export_zip("moment_demo", reel, slides, "Editat", [], exported.parent)
            self.assertEqual(exported.read_bytes(), before)
            self.assertFalse(list(exported.parent.glob(".rush-*")))

    def _rms_at(self, reel: Path, second: str) -> float:
        data = _ffmpeg("-ss", second, "-i", reel, "-t", "0.15", "-vn", "-ac", "1", "-f", "s16le", "-")
        samples = [value for (value,) in struct.iter_unpack("<h", data)]
        return math.sqrt(sum(value**2 for value in samples) / len(samples))


class ContractTests(unittest.TestCase):
    def test_result_uses_backend_urls_and_timing(self) -> None:
        urls = [f"/storage/rendered/slide_{index:02}.jpg" for index in range(1, 5)]
        args = dict(
            moment_id="moment_demo",
            processing_time_sec=19.5,
            carousel_urls=urls,
            download_zip_url="/storage/exports/rush_pack_moment_demo.zip",
        )
        result = build_rendered_package(**args, reel_url="/storage/rendered/reel_final.mp4")
        self.assertEqual(result["processing_time_sec"], 19.5)
        self.assertEqual(result["carousel_urls"], urls)
        with self.assertRaises(ValueError):
            build_rendered_package(**args, reel_url="//other.example/reel_final.mp4")
