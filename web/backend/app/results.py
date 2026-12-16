"""Read the existing analyzer's exported per-individual summaries, never sum frames."""
import csv
import json
import math
from pathlib import Path

from .measurements import DIMENSIONS, averages, measurement


class InvalidExport(RuntimeError):
    """The producer wrote an incompatible or incomplete analysis."""


def rows(path: Path | None):
    if path is None or not path.is_file() or not path.stat().st_size:
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else None
    except (ValueError, TypeError):
        return None


def find_one(root: Path, names: tuple[str, ...]):
    for name in names:
        matches = list(root.rglob(name))
        if len(matches) > 1:
            raise RuntimeError(f"Unexpected duplicate analyzer export: {name}")
        if matches:
            return matches[0]
    return None


def read_metadata(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise InvalidExport("Malformed monitoring.json") from exc
    if not isinstance(data, dict) or data.get("status") not in ("completed", "skipped_turbid"):
        raise InvalidExport("Missing or unsuccessful analysis status")
    if "schema_version" in data:
        version = data["schema_version"]
        if type(version) is not int or version != 1:
            raise InvalidExport("Unsupported monitoring schema version")
        count = data.get("summary_rows")
        if type(count) is not int or count < 0:
            raise InvalidExport("Invalid or missing summary_rows")
    return data


def read_tracks(path: Path, metadata: dict) -> list[dict]:
    versioned = "schema_version" in metadata
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        fields = reader.fieldnames
        if fields is None and not versioned:
            return []  # Historical zero-track runs produced an empty file.
        if not fields or len(fields) != len(set(fields)):
            raise InvalidExport("Missing or duplicate summary columns")
        if versioned or "track_id" in fields:
            id_key, count_key, label_key = "track_id", "observations", "final_label"
        else:
            id_key, count_key, label_key = "Shrimp_ID", "Total_Seen", "Final_Label"
        required = {id_key, count_key}
        if versioned:
            required.add(label_key)
            if metadata.get("biometrics_enabled"):
                required.update(f"mean_{field}" for field in DIMENSIONS)
        missing = required.difference(fields)
        if missing:
            raise InvalidExport(f"Missing summary columns: {sorted(missing)}")

        tracks = []
        seen = set()
        for row in reader:
            if None in row or None in row.values():
                raise InvalidExport(f"Malformed summary row {reader.line_num}")
            track_id = row[id_key].strip()
            count = number(row[count_key])
            if count is None or not count.is_integer() or count > 2_147_483_647:
                raise InvalidExport(f"Invalid observation count at row {reader.line_num}")
            if count == 0 and not versioned:
                continue
            if not track_id or len(track_id) > 80 or not count or track_id in seen:
                raise InvalidExport(f"Invalid or duplicate track at row {reader.line_num}")
            seen.add(track_id)
            label = row.get(label_key, "unknown").strip().lower()
            tracks.append({
                "track_id": track_id,
                "label": {"m": "Male", "male": "Male", "f": "Female", "female": "Female"}.get(label, "Unknown"),
                "observations": int(count),
                **{key: measurement(row.get(f"mean_{key}")) for key in DIMENSIONS},
            })
    if versioned and len(tracks) != metadata["summary_rows"]:
        raise InvalidExport("Summary row count does not match monitoring.json")
    return tracks


def read_results(root: Path):
    monitoring_path = find_one(root, ("monitoring.json",))
    if monitoring_path is None:
        raise InvalidExport("Missing monitoring.json")
    metadata = read_metadata(monitoring_path)
    # The public metadata describes methods without exposing machine-specific model paths.
    metadata = {key: value for key, value in metadata.items() if key not in {"water_model", "biometrics_model_dir"}}
    metadata["count_note"] = "同一影片內的個體 ID 數，不代表跨影片去重後的池內族群數。"
    metadata["measurement_note"] = "沿用原攝影校正；長度、重量為估計值，寬度為 OBB 代理值，需驗證新攝影條件。"
    tracks_path = find_one(root, ("per_shrimp.csv", "per_shrimp_summary.csv"))
    water_path = find_one(root, ("water_quality.csv",))
    summary_path = find_one(root, ("bucket_summary.csv", "video_info.csv"))
    detections_path = find_one(root, ("detections.csv",))
    stopped = metadata.get("status") == "skipped_turbid"
    if tracks_path is None and (not stopped or "schema_version" in metadata):
        raise InvalidExport("Analyzer did not export a per-individual summary")
    try:
        tracks = read_tracks(tracks_path, metadata) if tracks_path else []
    except (csv.Error, UnicodeError) as exc:
        raise InvalidExport("Malformed per-individual CSV") from exc
    if stopped and tracks:
        raise InvalidExport("Stopped analysis cannot have tracks")
    water = next(iter(rows(water_path)), {})
    label = water.get("water_label")
    summary = next(iter(rows(summary_path)), {})
    artifacts = {key: value for key, value in {"tracks": tracks_path, "water": water_path,
                 "summary": summary_path, "detections": detections_path}.items() if value is not None}
    return {
        "status": "stopped" if stopped else "completed", "tracks": tracks, "metadata": metadata,
        "water_label": label if label in {"clear", "turbid"} else None,
        "water_confidence": number(water.get("water_confidence")), "artifacts": artifacts,
        "processed_frames": int(number(summary.get("Processed_Source_Frames")) or 0),
        "video": find_one(root, ("result.mp4", "result_video.mp4")),
        **averages(tracks),
    }
