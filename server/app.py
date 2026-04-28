from __future__ import annotations

import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import statistics
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename


SPEED_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = SPEED_ROOT / "web"
RESULT_ROOT = SPEED_ROOT / "result"
UPLOAD_ROOT = SPEED_ROOT / "uploads"
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".avi", ".m4v"}
EXPERIMENT_NAME_PATTERN = re.compile(r"^exp[1-9]\d*$")
DEFAULT_INPUT_FPS = 60.0
DEFAULT_TARGET_DISTANCE_M = 16.0
DEFAULT_RELEASE_EXTENSION_M = 1.5
DEFAULT_CAMERA_VIEW = "rear"
AUTO_DETECT_SAMPLE_WIDTH = 160
AUTO_DETECT_MAX_FRAMES = 900
CAMERA_VIEW_OPTIONS = (
    ("rear", "후면"),
    ("diagonal", "사선"),
    ("front", "정면"),
    ("side", "측면"),
    ("other", "기타"),
)
CAMERA_VIEW_LABELS = dict(CAMERA_VIEW_OPTIONS)
FFMPEG_BIN = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE_BIN = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"

app = Flask(
    __name__,
    template_folder=str(WEB_ROOT / "templates"),
    static_folder=str(WEB_ROOT / "static"),
)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024
app.config["SECRET_KEY"] = os.environ.get("SPEED_SECRET_KEY", "speed-lab-local")


def ensure_directories() -> None:
    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


def ensure_video_tools() -> None:
    if not Path(FFMPEG_BIN).exists():
        raise RuntimeError(f"ffmpeg를 찾을 수 없습니다: {FFMPEG_BIN}")
    if not Path(FFPROBE_BIN).exists():
        raise RuntimeError(f"ffprobe를 찾을 수 없습니다: {FFPROBE_BIN}")


def is_allowed_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def build_safe_upload_name(filename: str) -> str:
    source = Path(filename)
    safe_stem = secure_filename(source.stem) or "speed_input"
    safe_suffix = source.suffix.lower() if source.suffix.lower() in ALLOWED_EXTENSIONS else ".mp4"
    return f"{safe_stem}_{uuid4().hex[:8]}{safe_suffix}"


def create_next_experiment_dir() -> Path:
    ensure_directories()
    numbers: list[int] = []
    for child in RESULT_ROOT.iterdir():
        if child.is_dir() and child.name.startswith("exp") and child.name[3:].isdigit():
            numbers.append(int(child.name[3:]))
    exp_dir = RESULT_ROOT / f"exp{max(numbers, default=0) + 1}"
    exp_dir.mkdir(parents=True, exist_ok=False)
    return exp_dir


def resolve_experiment_dir(exp_name: str) -> Path:
    if not EXPERIMENT_NAME_PATTERN.fullmatch(exp_name):
        raise FileNotFoundError(exp_name)
    result_root = RESULT_ROOT.resolve()
    exp_dir = (result_root / exp_name).resolve()
    if exp_dir.parent != result_root:
        raise FileNotFoundError(exp_name)
    if not exp_dir.exists() or not exp_dir.is_dir():
        raise FileNotFoundError(exp_name)
    return exp_dir


def load_summary(exp_dir: Path) -> dict[str, object]:
    summary_path = exp_dir / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(summary_path)
    return json.loads(summary_path.read_text(encoding="utf-8"))


def write_summary(exp_dir: Path, payload: dict[str, object]) -> None:
    summary_path = exp_dir / "summary.json"
    summary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_fraction_to_float(raw_value: str | None) -> float:
    if not raw_value or raw_value == "0/0":
        return 0.0
    try:
        return float(Fraction(raw_value))
    except (ValueError, ZeroDivisionError):
        return 0.0


def parse_positive_float(raw_value: str | None, fallback: float) -> float:
    try:
        value = float(raw_value or "")
    except ValueError:
        return fallback
    if not math.isfinite(value) or value <= 0:
        return fallback
    return value


def parse_nonnegative_float(raw_value: str | None, fallback: float) -> float:
    try:
        value = float(raw_value or "")
    except ValueError:
        return fallback
    if not math.isfinite(value) or value < 0:
        return fallback
    return value


def run_video_command(command: list[str]) -> bytes:
    completed = subprocess.run(command, check=False, capture_output=True)
    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(stderr or "영상 처리 명령이 실패했습니다.")
    return completed.stdout


def inspect_video(video_path: Path) -> dict[str, object]:
    ensure_video_tools()
    probe_output = run_video_command(
        [
            FFPROBE_BIN,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,avg_frame_rate,r_frame_rate,nb_frames,duration",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ]
    )
    data = json.loads(probe_output.decode("utf-8"))
    streams = data.get("streams") or []
    if not streams:
        raise RuntimeError(f"영상 스트림을 찾을 수 없습니다: {video_path.name}")

    stream = streams[0]
    duration_sec = parse_positive_float(
        str(stream.get("duration") or (data.get("format") or {}).get("duration") or ""),
        0.0,
    )
    fps_detected = parse_fraction_to_float(str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or ""))
    frame_count = int(stream.get("nb_frames") or 0)
    if frame_count <= 0 and duration_sec > 0 and fps_detected > 0:
        frame_count = int(round(duration_sec * fps_detected))

    return {
        "frame_count": frame_count,
        "fps_detected": fps_detected,
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "duration_sec": duration_sec,
    }


def humanize_name(name: str) -> str:
    return name.replace("_", " ").strip() or name


def create_experiment(
    upload,
    input_fps: float,
    target_distance_m: float,
    release_extension_m: float,
    camera_view: str,
    note: str,
) -> Path:
    exp_dir = create_next_experiment_dir()
    try:
        safe_upload_name = build_safe_upload_name(upload.filename)
        stored_video_path = exp_dir / safe_upload_name
        upload.save(stored_video_path)

        metadata = inspect_video(stored_video_path)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        summary = {
            "experiment_id": exp_dir.name,
            "processed_at": now,
            "updated_at": now,
            "input_video_filename": upload.filename,
            "stored_video_filename": safe_upload_name,
            "display_title": humanize_name(Path(upload.filename).stem),
            "input_fps": input_fps,
            "target_distance_m": target_distance_m,
            "release_extension_m": release_extension_m,
            "camera_view": camera_view,
            "camera_view_label": CAMERA_VIEW_LABELS.get(camera_view, camera_view),
            "note": note.strip(),
            "frame_count": metadata["frame_count"],
            "fps_detected": metadata["fps_detected"],
            "width": metadata["width"],
            "height": metadata["height"],
            "duration_sec": metadata["duration_sec"],
            "tof_runs": [],
            "latest_tof_run": None,
        }
        write_summary(exp_dir, summary)
        return exp_dir
    except Exception:
        shutil.rmtree(exp_dir, ignore_errors=True)
        raise


def list_experiments(limit: int | None = None) -> list[dict[str, object]]:
    ensure_directories()
    summaries = sorted(RESULT_ROOT.glob("exp*/summary.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    items: list[dict[str, object]] = []
    for summary_path in summaries:
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue

        tof_runs = list(summary.get("tof_runs") or [])
        latest_tof_run = summary.get("latest_tof_run") or {}
        items.append(
            {
                "exp_name": summary.get("experiment_id") or summary_path.parent.name,
                "display_title": summary.get("display_title") or summary_path.parent.name,
                "camera_view_label": summary.get("camera_view_label") or "미지정",
                "updated_at": summary.get("updated_at") or summary.get("processed_at"),
                "tof_count": len(tof_runs),
                "latest_speed_kmh": latest_tof_run.get("speed_kmh") if latest_tof_run else None,
                "url": url_for("experiment_page", exp_name=summary.get("experiment_id") or summary_path.parent.name),
            }
        )
        if limit is not None and len(items) >= limit:
            break
    return items


def build_experiment_view_model(exp_dir: Path) -> dict[str, object]:
    summary = load_summary(exp_dir)
    frame_count = int(summary.get("frame_count") or 0)
    latest_frame_detection = summary.get("latest_frame_detection") or {}
    default_frame_a = int(latest_frame_detection.get("release_frame") or 0)
    default_frame_a = max(0, min(frame_count - 1, default_frame_a))
    default_frame_b = int(latest_frame_detection.get("arrival_frame") or default_frame_a + 24)
    default_frame_b = max(default_frame_a, min(frame_count - 1, default_frame_b))
    exp_name = str(summary.get("experiment_id") or exp_dir.name)
    return {
        "exp_name": exp_name,
        "display_title": summary.get("display_title") or exp_dir.name,
        "input_video_filename": summary.get("input_video_filename"),
        "camera_view_label": summary.get("camera_view_label") or "미지정",
        "note": summary.get("note") or "",
        "input_fps": float(summary.get("input_fps") or DEFAULT_INPUT_FPS),
        "target_distance_m": float(summary.get("target_distance_m") or DEFAULT_TARGET_DISTANCE_M),
        "release_extension_m": float(summary.get("release_extension_m") or DEFAULT_RELEASE_EXTENSION_M),
        "frame_count": frame_count,
        "fps_detected": float(summary.get("fps_detected") or 0.0),
        "width": int(summary.get("width") or 0),
        "height": int(summary.get("height") or 0),
        "duration_sec": float(summary.get("duration_sec") or 0.0),
        "latest_tof_run": summary.get("latest_tof_run"),
        "latest_frame_detection": latest_frame_detection,
        "tof_runs": summary.get("tof_runs") or [],
        "tof_count": len(summary.get("tof_runs") or []),
        "processed_at": summary.get("processed_at"),
        "updated_at": summary.get("updated_at"),
        "default_frame_a": default_frame_a,
        "default_frame_b": default_frame_b,
        "video_url": url_for("serve_experiment_video", exp_name=exp_name),
        "frame_url_template": url_for("serve_experiment_frame", exp_name=exp_name, frame_index=0).replace(
            "/0.jpg",
            "/__FRAME__.jpg",
        ),
    }


def load_video_path(exp_dir: Path, summary: dict[str, object]) -> Path:
    stored_filename = str(summary.get("stored_video_filename") or "").strip()
    if not stored_filename:
        raise FileNotFoundError("stored_video_filename")
    video_path = exp_dir / stored_filename
    if not video_path.exists():
        raise FileNotFoundError(video_path)
    return video_path


def build_frame_cache_path(exp_dir: Path, frame_index: int) -> Path:
    cache_dir = exp_dir / "frame_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"frame_{frame_index:06d}.jpg"


def extract_frame_bytes(video_path: Path, frame_index: int) -> bytes | None:
    ensure_video_tools()
    try:
        return run_video_command(
            [
                FFMPEG_BIN,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(video_path),
                "-vf",
                f"select=eq(n\\,{frame_index})",
                "-vsync",
                "0",
                "-frames:v",
                "1",
                "-q:v",
                "2",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "pipe:1",
            ]
        )
    except RuntimeError:
        return None


def smooth_signal(values: list[float], radius: int) -> list[float]:
    if not values:
        return []
    smoothed: list[float] = []
    for index in range(len(values)):
        start = max(0, index - radius)
        end = min(len(values), index + radius + 1)
        smoothed.append(sum(values[start:end]) / (end - start))
    return smoothed


def robust_z_scores(values: list[float]) -> list[float]:
    if not values:
        return []
    median = statistics.median(values)
    mad = statistics.median(abs(value - median) for value in values)
    scale = 1.4826 * mad if mad > 1e-6 else max(statistics.fmean(values), 1.0)
    return [(value - median) / scale for value in values]


def extract_gray_motion_signals(video_path: Path, summary: dict[str, object]) -> dict[str, object]:
    source_width = int(summary.get("width") or 0)
    source_height = int(summary.get("height") or 0)
    if source_width <= 0 or source_height <= 0:
        raise RuntimeError("영상 크기 정보를 찾을 수 없습니다.")

    sample_width = AUTO_DETECT_SAMPLE_WIDTH
    sample_height = max(60, round(source_height * sample_width / source_width))
    frame_count = int(summary.get("frame_count") or 0)
    max_frames = min(frame_count or AUTO_DETECT_MAX_FRAMES, AUTO_DETECT_MAX_FRAMES)
    command = [
        FFMPEG_BIN,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vf",
        f"scale={sample_width}:{sample_height}",
        "-frames:v",
        str(max_frames),
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    raw_frames = run_video_command(command)
    frame_size = sample_width * sample_height
    sample_count = len(raw_frames) // frame_size
    if sample_count < 12:
        raise ValueError("자동 탐지에 필요한 프레임 수가 부족합니다.")

    frames = [memoryview(raw_frames)[index * frame_size : (index + 1) * frame_size] for index in range(sample_count)]
    pitcher_scores: list[float] = []
    target_scores: list[float] = []
    full_scores: list[float] = []

    pitcher_x0 = int(sample_width * 0.05)
    pitcher_x1 = int(sample_width * 0.68)
    pitcher_y0 = int(sample_height * 0.18)
    pitcher_y1 = int(sample_height * 0.92)
    target_x0 = int(sample_width * 0.32)
    target_x1 = int(sample_width * 0.82)
    target_y0 = int(sample_height * 0.20)
    target_y1 = int(sample_height * 0.62)
    full_y0 = int(sample_height * 0.15)
    full_y1 = int(sample_height * 0.92)

    for frame_index in range(1, sample_count):
        previous_frame = frames[frame_index - 1]
        current_frame = frames[frame_index]
        pitcher_sum = 0
        pitcher_count = 0
        target_sum = 0
        target_count = 0
        full_sum = 0
        full_count = 0

        for y in range(full_y0, full_y1):
            row_offset = y * sample_width
            for x in range(sample_width):
                diff = abs(current_frame[row_offset + x] - previous_frame[row_offset + x])
                full_sum += diff
                full_count += 1
                if pitcher_x0 <= x < pitcher_x1 and pitcher_y0 <= y < pitcher_y1:
                    pitcher_sum += diff
                    pitcher_count += 1
                if target_x0 <= x < target_x1 and target_y0 <= y < target_y1:
                    target_sum += diff
                    target_count += 1

        pitcher_scores.append(pitcher_sum / max(1, pitcher_count))
        target_scores.append(target_sum / max(1, target_count))
        full_scores.append(full_sum / max(1, full_count))

    return {
        "sample_width": sample_width,
        "sample_height": sample_height,
        "sample_count": sample_count,
        "pitcher_scores": smooth_signal(pitcher_scores, 3),
        "target_scores": smooth_signal(target_scores, 2),
        "full_scores": smooth_signal(full_scores, 3),
    }


def detect_tof_frames(payload: dict[str, object], summary: dict[str, object], video_path: Path) -> dict[str, object]:
    motion = extract_gray_motion_signals(video_path, summary)
    pitcher_scores = list(motion["pitcher_scores"])
    target_scores = list(motion["target_scores"])
    full_scores = list(motion["full_scores"])
    signal_count = len(pitcher_scores)
    input_fps = parse_positive_float(
        str(payload.get("input_fps") or ""),
        float(summary.get("input_fps") or summary.get("fps_detected") or DEFAULT_INPUT_FPS),
    )
    target_distance_m = parse_positive_float(
        str(payload.get("target_distance_m") or ""),
        float(summary.get("target_distance_m") or DEFAULT_TARGET_DISTANCE_M),
    )
    release_extension_m = parse_nonnegative_float(
        str(payload.get("release_extension_m", "")),
        float(summary.get("release_extension_m") or DEFAULT_RELEASE_EXTENSION_M),
    )
    effective_distance_m = target_distance_m - release_extension_m
    if effective_distance_m <= 0:
        raise ValueError("실제 거리에서 릴리즈 보정값을 뺀 값이 0보다 커야 합니다.")

    pitcher_z = robust_z_scores(pitcher_scores)
    target_z = robust_z_scores(target_scores)
    full_z = robust_z_scores(full_scores)
    release_signal = [0.48 * pitcher_z[index] + 0.42 * target_z[index] + 0.10 * full_z[index] for index in range(signal_count)]
    arrival_signal = [0.78 * target_z[index] + 0.22 * full_z[index] for index in range(signal_count)]

    # Convert plausible baseball velocity bounds into plausible frame-gap bounds.
    min_gap = max(2, round(effective_distance_m / (180.0 / 3.6) * input_fps))
    max_gap = max(min_gap + 1, round(effective_distance_m / (35.0 / 3.6) * input_fps))
    max_gap = min(max_gap, max(min_gap + 1, signal_count - 2))

    ignore_tail = max(8, round(input_fps * 0.25))
    search_end = max(6, min(signal_count - 1, signal_count - ignore_tail))
    primary_start = min(max(1, int(signal_count * 0.10)), search_end - 1)
    primary_end = max(primary_start + 1, search_end - min_gap)
    primary_index = max(range(primary_start, primary_end), key=lambda index: pitcher_scores[index])

    release_start = primary_index + max(3, round(input_fps * 0.08))
    release_end = min(search_end - min_gap, primary_index + max(12, round(input_fps * 0.85)))
    if release_start >= release_end:
        release_start = primary_start
        release_end = max(primary_start + 1, search_end - min_gap)

    release_index = max(range(release_start, release_end + 1), key=lambda index: release_signal[index])
    arrival_start = min(search_end, release_index + min_gap)
    arrival_end = min(search_end, release_index + max_gap)
    if arrival_start >= arrival_end:
        arrival_index = min(search_end, release_index + min_gap)
    else:
        arrival_index = max(range(arrival_start, arrival_end + 1), key=lambda index: arrival_signal[index])

    release_frame = release_index + 1
    arrival_frame = max(release_frame + 1, arrival_index + 1)
    frame_delta = arrival_frame - release_frame
    confidence = "medium"
    warnings: list[str] = []
    release_strength = release_signal[release_index]
    arrival_strength = arrival_signal[arrival_index]
    if release_strength < 1.0:
        warnings.append("릴리즈 후보 변화량이 약합니다. 프레임을 직접 확인해 주세요.")
    if arrival_strength < 1.0:
        warnings.append("도착 후보 변화량이 약합니다. 공이 네트/포수에 닿는 프레임을 직접 확인해 주세요.")
    if frame_delta <= min_gap or frame_delta >= max_gap:
        warnings.append("비행 프레임이 예상 범위의 가장자리입니다.")
    if release_strength >= 1.6 and arrival_strength >= 1.4 and min_gap < frame_delta < max_gap:
        confidence = "high"
    if release_strength < 0.8 or arrival_strength < 0.8:
        confidence = "low"

    return {
        "id": f"frames_{uuid4().hex[:8]}",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "method": "motion_tof_frame_detect_v1",
        "release_frame": int(release_frame),
        "arrival_frame": int(arrival_frame),
        "frame_delta": int(frame_delta),
        "input_fps": input_fps,
        "target_distance_m": target_distance_m,
        "release_extension_m": release_extension_m,
        "effective_distance_m": effective_distance_m,
        "gap_min_frame": int(min_gap),
        "gap_max_frame": int(max_gap),
        "primary_motion_frame": int(primary_index + 1),
        "release_score": round(float(release_strength), 3),
        "arrival_score": round(float(arrival_strength), 3),
        "confidence": confidence,
        "warnings": warnings,
        "sample_width": motion["sample_width"],
        "sample_height": motion["sample_height"],
        "sample_count": motion["sample_count"],
    }


def parse_required_float(payload: dict[str, object], key: str) -> float:
    try:
        value = float(payload[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{key} 값이 올바르지 않습니다.") from exc
    if not math.isfinite(value):
        raise ValueError(f"{key} 값이 유한하지 않습니다.")
    return value


def parse_required_int(payload: dict[str, object], key: str) -> int:
    try:
        return int(payload[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{key} 값이 올바르지 않습니다.") from exc


def compute_tof_measurement(payload: dict[str, object], summary: dict[str, object]) -> dict[str, object]:
    release_frame = parse_required_int(payload, "release_frame")
    arrival_frame = parse_required_int(payload, "arrival_frame")
    if arrival_frame <= release_frame:
        raise ValueError("도착 프레임은 릴리즈 프레임보다 커야 합니다.")

    frame_count = int(summary.get("frame_count") or 0)
    if frame_count > 0 and (release_frame < 0 or arrival_frame >= frame_count):
        raise ValueError("프레임 번호가 영상 범위를 벗어났습니다.")

    target_distance_m = parse_required_float(payload, "target_distance_m")
    release_extension_m = parse_nonnegative_float(str(payload.get("release_extension_m", "")), DEFAULT_RELEASE_EXTENSION_M)
    input_fps = parse_positive_float(
        str(payload.get("input_fps") or ""),
        float(summary.get("input_fps") or summary.get("fps_detected") or DEFAULT_INPUT_FPS),
    )
    if target_distance_m <= 0:
        raise ValueError("실제 거리는 0보다 커야 합니다.")
    if release_extension_m < 0:
        raise ValueError("릴리즈 보정값은 0 이상이어야 합니다.")

    effective_distance_m = target_distance_m - release_extension_m
    if effective_distance_m <= 0:
        raise ValueError("실제 거리에서 릴리즈 보정값을 뺀 값이 0보다 커야 합니다.")

    frame_delta = arrival_frame - release_frame
    time_sec = frame_delta / input_fps
    speed_mps = effective_distance_m / time_sec
    speed_kmh = speed_mps * 3.6

    lower_speed_kmh = speed_kmh
    upper_speed_kmh = speed_kmh
    if frame_delta > 1:
        lower_time_sec = (frame_delta + 1) / input_fps
        upper_time_sec = (frame_delta - 1) / input_fps
        lower_speed_kmh = effective_distance_m / lower_time_sec * 3.6
        upper_speed_kmh = effective_distance_m / upper_time_sec * 3.6

    warnings: list[str] = []
    if input_fps < 50:
        warnings.append("FPS가 낮아 1프레임 오차 영향이 큽니다.")
    if frame_delta < 10:
        warnings.append("비행 프레임 수가 짧아 오차가 크게 커질 수 있습니다.")
    if target_distance_m <= 8:
        warnings.append("짧은 거리에서는 릴리즈/도착 프레임 오차 영향이 큽니다.")
    if str(summary.get("camera_view") or "") not in {"rear", "diagonal", "other"}:
        warnings.append("후방 TOF 모드는 실제 거리가 있는 후방/사선 영상에 더 적합합니다.")

    confidence = "medium"
    if input_fps >= 50 and frame_delta >= 18 and target_distance_m >= 10:
        confidence = "high"
    if input_fps < 40 or frame_delta < 12:
        confidence = "low"

    return {
        "id": f"tof_{uuid4().hex[:8]}",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "method": "rear_time_of_flight_v1",
        "release_frame": release_frame,
        "arrival_frame": arrival_frame,
        "frame_delta": frame_delta,
        "target_distance_m": target_distance_m,
        "release_extension_m": release_extension_m,
        "effective_distance_m": effective_distance_m,
        "input_fps": input_fps,
        "time_sec": time_sec,
        "speed_mps": speed_mps,
        "speed_kmh": speed_kmh,
        "speed_kmh_lower_1f": lower_speed_kmh,
        "speed_kmh_upper_1f": upper_speed_kmh,
        "confidence": confidence,
        "warnings": warnings,
        "note": str(payload.get("note") or "").strip(),
    }


def parse_experiment_settings(payload: dict[str, object]) -> dict[str, float]:
    input_fps = parse_required_float(payload, "input_fps")
    target_distance_m = parse_required_float(payload, "target_distance_m")
    release_extension_m = parse_required_float(payload, "release_extension_m")
    if input_fps <= 0:
        raise ValueError("FPS는 0보다 커야 합니다.")
    if target_distance_m <= 0:
        raise ValueError("실제 거리는 0보다 커야 합니다.")
    if release_extension_m < 0:
        raise ValueError("릴리즈 보정값은 0 이상이어야 합니다.")
    if target_distance_m - release_extension_m <= 0:
        raise ValueError("실제 거리에서 릴리즈 보정값을 뺀 값이 0보다 커야 합니다.")
    return {
        "input_fps": input_fps,
        "target_distance_m": target_distance_m,
        "release_extension_m": release_extension_m,
    }


@app.route("/", methods=["GET"])
def index():
    return render_template(
        "index.html",
        recent_experiments=list_experiments(limit=10),
        camera_view_options=CAMERA_VIEW_OPTIONS,
        default_camera_view=DEFAULT_CAMERA_VIEW,
        default_fps=DEFAULT_INPUT_FPS,
        default_target_distance_m=DEFAULT_TARGET_DISTANCE_M,
        default_release_extension_m=DEFAULT_RELEASE_EXTENSION_M,
    )


@app.route("/upload", methods=["POST"])
def upload_video():
    ensure_directories()
    upload = request.files.get("video_file")
    if upload is None or upload.filename == "":
        flash("구속 실험용 영상을 먼저 선택해 주세요.")
        return redirect(url_for("index"))

    if not is_allowed_video(upload.filename):
        flash("mp4, mov, avi, m4v 형식만 업로드할 수 있습니다.")
        return redirect(url_for("index"))

    input_fps = parse_positive_float(request.form.get("input_fps"), DEFAULT_INPUT_FPS)
    target_distance_m = parse_positive_float(request.form.get("target_distance_m"), DEFAULT_TARGET_DISTANCE_M)
    release_extension_m = parse_nonnegative_float(request.form.get("release_extension_m"), DEFAULT_RELEASE_EXTENSION_M)
    camera_view = (request.form.get("camera_view") or DEFAULT_CAMERA_VIEW).strip().lower()
    if camera_view not in CAMERA_VIEW_LABELS:
        camera_view = DEFAULT_CAMERA_VIEW
    note = request.form.get("note") or ""

    try:
        exp_dir = create_experiment(
            upload=upload,
            input_fps=input_fps,
            target_distance_m=target_distance_m,
            release_extension_m=release_extension_m,
            camera_view=camera_view,
            note=note,
        )
    except Exception as exc:  # noqa: BLE001
        flash(f"실험을 만들지 못했습니다: {exc}")
        return redirect(url_for("index"))

    return redirect(url_for("experiment_page", exp_name=exp_dir.name))


@app.route("/experiments/<exp_name>", methods=["GET"])
def experiment_page(exp_name: str):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
    except FileNotFoundError:
        abort(404)
    return render_template("experiment.html", experiment=build_experiment_view_model(exp_dir))


@app.route("/experiments/<exp_name>/video.mp4", methods=["GET"])
def serve_experiment_video(exp_name: str):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
        summary = load_summary(exp_dir)
        video_path = load_video_path(exp_dir, summary)
    except FileNotFoundError:
        abort(404)
    mimetype = mimetypes.guess_type(video_path.name)[0] or "video/mp4"
    return send_file(video_path, mimetype=mimetype, conditional=True)


@app.route("/experiments/<exp_name>/frame/<int:frame_index>.jpg", methods=["GET"])
def serve_experiment_frame(exp_name: str, frame_index: int):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
        summary = load_summary(exp_dir)
        video_path = load_video_path(exp_dir, summary)
    except FileNotFoundError:
        abort(404)

    frame_count = int(summary.get("frame_count") or 0)
    if frame_index < 0 or (frame_count > 0 and frame_index >= frame_count):
        abort(404)

    cache_path = build_frame_cache_path(exp_dir, frame_index)
    if not cache_path.exists():
        frame_bytes = extract_frame_bytes(video_path, frame_index)
        if frame_bytes is None:
            abort(404)
        cache_path.write_bytes(frame_bytes)
    return send_file(cache_path, mimetype="image/jpeg", conditional=True)


@app.route("/experiments/<exp_name>/settings", methods=["POST"])
def update_experiment_settings(exp_name: str):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
        summary = load_summary(exp_dir)
    except FileNotFoundError:
        abort(404)

    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        settings = parse_experiment_settings(payload)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    summary.update(settings)
    summary["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    write_summary(exp_dir, summary)

    return jsonify({"ok": True, "settings": settings, "updated_at": summary["updated_at"]})


@app.route("/experiments/<exp_name>/auto-frames", methods=["POST"])
def auto_detect_frames(exp_name: str):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
        summary = load_summary(exp_dir)
        video_path = load_video_path(exp_dir, summary)
    except FileNotFoundError:
        abort(404)

    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        detection = detect_tof_frames(payload, summary, video_path)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500

    detections = list(summary.get("frame_detections") or [])
    detections.append(detection)
    summary["frame_detections"] = detections
    summary["latest_frame_detection"] = detection
    summary["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    write_summary(exp_dir, summary)

    return jsonify({"ok": True, "detection": detection, "detection_count": len(detections)})


@app.route("/experiments/<exp_name>/tof-measurements", methods=["POST"])
def save_tof_measurement(exp_name: str):
    try:
        exp_dir = resolve_experiment_dir(exp_name)
        summary = load_summary(exp_dir)
    except FileNotFoundError:
        abort(404)

    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        tof_run = compute_tof_measurement(payload, summary)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    tof_runs = list(summary.get("tof_runs") or [])
    tof_runs.append(tof_run)
    summary["tof_runs"] = tof_runs
    summary["latest_tof_run"] = tof_run
    summary["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    write_summary(exp_dir, summary)

    return jsonify({"ok": True, "tof_run": tof_run, "tof_run_count": len(tof_runs)})


@app.route("/archive", methods=["GET"])
def archive_page():
    return render_template("archive.html", experiments=list_experiments())


if __name__ == "__main__":
    ensure_directories()
    ensure_video_tools()
    app.run(host="127.0.0.1", port=5010, debug=False)
