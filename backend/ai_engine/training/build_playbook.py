"""Fit the lightweight Beach, Please! calibrations from local dataset folders."""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ..data_artifacts import DATA_DIR
from ..media_tools import VIDEO_SUFFIXES, executable, probe_duration, run_ffmpeg
from ..photo_features import FEATURE_NAMES, IMAGE_SUFFIXES, inspect_photo

HASHTAG = re.compile(r"(?<!\w)#[\w]+", re.UNICODE)
MENTION = re.compile(r"(?<!\w)@[\w.]+", re.UNICODE)
WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*", re.UNICODE)
SCENE_TIME = re.compile(rb"pts_time:([-\d.eE+]+)")
SCENE_FPS = 8
SCENE_THRESHOLD = 0.30
GRADING_FEATURES = ("exposure", "contrast", "saturation", "warmth", "tint", "sharpness")


def _files(root: Path, suffixes: set[str]) -> list[Path]:
    if not root.is_dir():
        raise ValueError(f"Folder inexistent: {root}")
    return sorted(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in suffixes)


def _photo_samples(root: Path, executor: ThreadPoolExecutor) -> tuple[list[Path], np.ndarray]:
    paths = _files(root, IMAGE_SUFFIXES)
    if not paths:
        raise ValueError(f"Nu există imagini în {root}")
    return paths, np.asarray([row.values for row in executor.map(inspect_photo, paths)], dtype=np.float64)


def _fit_logistic(samples: np.ndarray, selected: np.ndarray) -> dict:
    positives = int(selected.sum())
    negatives = len(selected) - positives
    if not positives or not negatives:
        raise ValueError("Antrenamentul cere exemple din ambele clase.")
    mean = samples.mean(axis=0)
    scale = samples.std(axis=0)
    scale[scale < 1e-8] = 1.0
    design = (samples - mean) / scale
    balance = np.where(selected, 0.5 / positives, 0.5 / negatives)
    weights = np.zeros(design.shape[1])
    intercept = 0.0
    for _ in range(500):
        predicted = 1.0 / (1.0 + np.exp(-np.clip(design @ weights + intercept, -40, 40)))
        error = balance * (predicted - selected)
        weights -= 0.25 * (design.T @ error + 0.04 * weights)
        intercept -= 0.25 * error.sum()
    return {
        "version": 1, "features": list(FEATURE_NAMES), "algorithm": "regularized_logistic_numpy",
        "mean": mean.tolist(), "scale": scale.tolist(), "coefficient": weights.tolist(),
        "intercept": float(intercept), "fit_examples": {"positive": positives, "comparison": negatives},
    }


def _labelled_raw(
    csv_path: Path, root: Path, raw_files: list[Path], raw_samples: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    available = {path.relative_to(root).as_posix().casefold(): i for i, path in enumerate(raw_files)}
    labels: dict[int, int] = {}
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"path", "selected"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV-ul de selecție trebuie să aibă coloanele path și selected.")
        for row in reader:
            index = available.get(row["path"].replace("\\", "/").casefold())
            label = row["selected"].strip()
            if index is None or label not in ("0", "1") or index in labels:
                raise ValueError(f"Etichetă RAW invalidă sau repetată: {row}")
            labels[index] = int(label)
    indexes = sorted(labels)
    return raw_samples[indexes], np.asarray([labels[i] for i in indexes], dtype=np.float64)


def _grading(raw: np.ndarray, edited: np.ndarray) -> dict:
    result = {}
    for key in GRADING_FEATURES:
        index = FEATURE_NAMES.index(key)
        raw_median, edited_median = float(np.median(raw[:, index])), float(np.median(edited[:, index]))
        raw_mean, edited_mean = float(raw[:, index].mean()), float(edited[:, index].mean())
        result[key] = {
            "raw_median": round(raw_median, 6), "edited_median": round(edited_median, 6),
            "delta_median": round(edited_median - raw_median, 6),
            "raw_mean": round(raw_mean, 6), "edited_mean": round(edited_mean, 6),
            "delta_mean": round(edited_mean - raw_mean, 6),
        }
    return result


def _captions(root: Path, names: tuple[str, ...]) -> list[dict]:
    examples = []
    priorities = {name: index for index, name in enumerate(names)}
    by_folder: dict[Path, Path] = {}
    for path in _files(root, {".json", ".txt"}):
        name = path.name.casefold()
        if name in priorities:
            current = by_folder.get(path.parent)
            if current is None or priorities[name] < priorities[current.name.casefold()]:
                by_folder[path.parent] = path
    for folder, path in sorted(by_folder.items()):
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix.casefold() == ".json":
            text = str(json.loads(text).get("caption") or "")
        lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
        if lines:
            examples.append({"caption": "\n".join(lines), "example_id": folder.relative_to(root).as_posix()})
    return examples


def _caption_stats(examples: list[dict]) -> dict:
    text = [example["caption"] for example in examples]
    tags = Counter(tag.casefold() for item in text for tag in HASHTAG.findall(item))
    words = [len(WORD.findall(HASHTAG.sub("", MENTION.sub("", item)))) for item in text]
    return {
        "count": len(text), "mean_chars": round(statistics.fmean(map(len, text)), 2) if text else 0,
        "mean_words": round(statistics.fmean(words), 2) if text else 0,
        "median_words": statistics.median(words) if text else 0,
        "multiline": sum("\n" in item for item in text), "questions": sum("?" in item for item in text),
        "with_mentions": sum(bool(MENTION.search(item)) for item in text),
        "hashtag_frequency": dict(tags.most_common()),
    }


def _scene_metrics(path: Path) -> tuple[float, int]:
    duration = probe_duration(path)
    scene_filter = (
        f"setpts=PTS-STARTPTS,fps={SCENE_FPS},scale=160:-2:flags=fast_bilinear,"
        f"select=gt(scene\\,{SCENE_THRESHOLD}),metadata=mode=print:file=-"
    )
    output = run_ffmpeg(
        [
            "-threads", "1", "-i", str(path.resolve()), "-map", "0:v:0", "-an", "-sn", "-dn",
            "-filter_threads", "1", "-vf", scene_filter, "-f", "null", "-",
        ],
        timeout=max(60, duration * 4),
    )
    last_cut = 0.0
    cuts = 0
    for match in SCENE_TIME.finditer(output):
        seconds = float(match.group(1))
        if last_cut + 0.3 <= seconds <= duration - 0.15:
            cuts += 1
            last_cut = seconds
    return duration, cuts


def _write_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False,
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        except Exception:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def build(args: argparse.Namespace) -> None:
    executable("ffmpeg")
    executable("ffprobe")
    raw_root = args.raw_photos
    videos = _files(args.edited_reels, VIDEO_SUFFIXES)
    if not videos:
        raise ValueError("Folderul de reels trebuie să conțină fișiere video.")
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        raw_paths, raw = _photo_samples(raw_root, executor)
        edited_paths, edited = _photo_samples(args.edited_posts, executor)
        photo_examples = _captions(args.edited_posts, ("descriere-instagram.txt", "caption.txt", "descriere.txt"))
        video_examples = _captions(args.edited_reels, ("descriere.txt", "caption.txt", "sursa.json"))
        if args.selection_labels:
            training_samples, positives = _labelled_raw(args.selection_labels, raw_root, raw_paths, raw)
            kind = "editor_labels"
        else:
            training_samples = np.concatenate((raw, edited), axis=0)
            positives = np.concatenate((np.zeros(len(raw)), np.ones(len(edited))))
            kind = "published_style_proxy"
        scorer = _fit_logistic(training_samples, positives)
        scorer["label_source"] = kind
        scorer["raw_source"] = "embedded_jpeg" if args.raw_previews else "local_assets"
        scorer["interpretation"] = (
            "Scor logistic în lotul cu selecții editoriale etichetate."
            if args.selection_labels else
            "Apropiere de distribuția fotografiilor publicate. RAW-urile sunt exemple neetichetate."
        )
        print(f"Foto {len(raw_paths)} RAW, {len(edited_paths)} publicate, {len(photo_examples)} descrieri.", flush=True)
        durations_and_cuts = []
        for number, row in enumerate(executor.map(_scene_metrics, videos), 1):
            durations_and_cuts.append(row)
            if number % 15 == 0 or number == len(videos):
                print(f"Detectare scene {number}/{len(videos)}", flush=True)

    durations, cuts = zip(*durations_and_cuts)
    total_seconds = sum(durations)
    total_cuts = sum(cuts)
    playbook = {
        "version": 1,
        "festival_id": "beach-please",
        "dataset": {
            "raw_photos": len(raw), "edited_photos": len(edited), "edited_reels": len(videos),
            "photo_captions": len(photo_examples), "video_captions": len(video_examples),
            "raw_source": scorer["raw_source"],
        },
        "color_grading": {
            "measurement": "Diferențe agregate între colecții. Claritatea este log1p din varianța Laplacianului.",
            "features": _grading(raw, edited),
        },
        "photo_caption_examples": photo_examples,
        "photo_caption_stats": _caption_stats(photo_examples),
        "video_playbook": {
            "mean_reel_duration_sec": round(statistics.fmean(durations), 3),
            "median_reel_duration_sec": round(statistics.median(durations), 3),
            "mean_shot_duration_sec": round(total_seconds / (total_cuts + len(videos)), 3),
            "mean_cuts_per_reel": round(statistics.fmean(cuts), 3),
            "detected_cuts": total_cuts,
            "scene_detection": {"fps": SCENE_FPS, "score_threshold": SCENE_THRESHOLD, "min_gap_sec": 0.3},
            "caption_examples": video_examples,
            "caption_stats": _caption_stats(video_examples),
        },
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(args.output_dir / "photo_scorer.json", scorer)
    _write_json(args.output_dir / "beach_please_playbook.json", playbook)
    print(f"Artefacte salvate în {args.output_dir}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-photos", type=Path, required=True)
    parser.add_argument("--edited-posts", type=Path, required=True)
    parser.add_argument("--edited-reels", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--raw-previews", action="store_true", help="Intrările RAW sunt preview-uri extrase din cameră.")
    parser.add_argument("--selection-labels", type=Path, help="CSV opțional cu path,selected pentru RAW-uri.")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers trebuie să fie pozitiv.")
    try:
        build(args)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
