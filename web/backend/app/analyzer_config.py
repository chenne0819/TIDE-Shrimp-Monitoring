"""Create an isolated TOML configuration for each background analysis job."""
import json
from pathlib import Path, PureWindowsPath
import tomllib


MODULES = {"general": "general_track.run_track", "head_tail": "general_track.run_track"}
RETIRED_MODE_MESSAGE = "此分析模式已停用，請重新上傳影片。"


def _toml_value(value):
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if type(value) not in (str, bool, int, float):
        raise ValueError(f"Unsupported analyzer setting type: {type(value).__name__}")
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def write_job_config(analyzer_root: Path, source: Path, output: Path, destination: Path,
                     *, water_policy: str, max_frames: int | None):
    template = analyzer_root / "general_track/config.toml"
    with template.open("rb") as file:
        settings = tomllib.load(file)
    # Relative assets belong to the template, not the per-job output directory.
    for name in ("obb_model", "classifier_model", "water_model", "biometrics_model_dir", "tracker"):
        value = settings.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Analyzer config requires {name}")
        if name == "tracker" and value in ("bytetrack.yaml", "botsort.yaml"):
            continue
        path = Path(value).expanduser()
        settings[name] = str((path if path.is_absolute() else template.parent / path).resolve())
    settings.update(video=str(source.resolve()), output_root=str(output.resolve()),
                    water_quality=True, biometrics=True, water_policy=water_policy,
                    preview=False, preview_only=False, debug=False, save_crops=False, smooth_video=True)
    settings.pop("max_frames", None)
    if max_frames is not None:
        settings["max_frames"] = max_frames
    destination.write_text("\n".join(f"{json.dumps(key)} = {_toml_value(value)}"
                                      for key, value in settings.items()) + "\n", encoding="utf-8")
    analysis_settings = {name: settings[name] for name in (
        "conf", "iou", "imgsz", "smooth_video", "weight_mode", "pixels_per_mm", "measurement_reference_size",
    )}
    analysis_settings["cnn_threshold"] = settings.get("cnn_threshold")
    for name in ("obb_model", "classifier_model", "tracker"):
        # Strip both slash styles before publishing an asset name.
        analysis_settings[name] = PureWindowsPath(settings[name]).name
    return destination, analysis_settings
