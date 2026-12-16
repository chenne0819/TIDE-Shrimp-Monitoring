"""Only replace the private model invocation. Run in an isolated analyzer directory."""
import argparse
import json
from pathlib import Path
import shutil
import tomllib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    config = tomllib.loads(args.config.read_text(encoding="utf-8"))
    assert config["water_quality"] and config["biometrics"]
    assert config["smooth_video"] and not config["preview"]
    output = Path(config["output_root"]) / "original" / "test-run"
    output.mkdir(parents=True)
    stopped = config["water_policy"] == "stop"
    if not stopped:
        shutil.copyfile(config["video"], output / "result.mp4")
    (output / "monitoring.json").write_text(json.dumps({
        "status": "skipped_turbid" if stopped else "completed",
        "schema_version": 1, "summary_rows": 0 if stopped else 2, "biometrics_enabled": True,
    }), encoding="utf-8")
    header = "track_id,final_label,observations,mean_length_mm,mean_width_mm,mean_weight_g\n"
    if Path("malformed").exists():
        header = header.replace("track_id", "entity_id")
    records = "" if stopped else "1,male,4,80,12,4\n2,female,1,0,10,3\n"
    (output / "per_shrimp.csv").write_text(header + records, encoding="utf-8-sig")
    water = "turbid" if stopped else "clear"
    (output / "water_quality.csv").write_text(f"water_label,water_confidence\n{water},0.95\n", encoding="utf-8")


if __name__ == "__main__":
    main()
