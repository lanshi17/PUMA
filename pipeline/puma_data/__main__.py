"""Run ``python -m puma_data --help`` for reproducible data operations."""

import argparse
import json
import os
from pathlib import Path

from .catalog import SOURCES
from .download import download_sources, source_status


def main():
    parser = argparse.ArgumentParser(description="Download and prepare auditable PUMA datasets")
    parser.add_argument("command", choices=["catalog", "download", "prepare", "bootstrap", "measure-hc18"])
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("PUMA_DATA_DIR", Path(__file__).resolve().parents[2] / "data")),
    )
    parser.add_argument("--sources", nargs="*", choices=[source["id"] for source in SOURCES], default=[])
    parser.add_argument(
        "--include-large", action="store_true", help="Also download the 2.09 GB FETAL_PLANES_DB archive"
    )
    parser.add_argument(
        "--pmc-max-articles",
        type=int,
        default=500,
        help="Audited caption-fetch budget; pending candidates remain excluded",
    )
    parser.add_argument("--splits", nargs="*", default=["train"], help="measure-hc18 评测分区")
    parser.add_argument("--limit", type=int, default=0, help="measure-hc18 最多处理图像数（0 = 全部）")
    args = parser.parse_args()
    root = args.data_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if args.command == "catalog":
        print(json.dumps(source_status(root), ensure_ascii=False, indent=2))
        return
    if args.command == "measure-hc18":
        from .measure import measure_hc18

        out = root / "analysis/hc18-measurement"
        out.mkdir(parents=True, exist_ok=True)
        rows, report = measure_hc18(root, splits=tuple(args.splits), limit=args.limit)
        with (out / "per_image.jsonl").open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report["splits"], ensure_ascii=False, indent=2))
        return
    errors = []
    if args.command in {"download", "bootstrap"}:
        errors = download_sources(root, args.sources, args.include_large)
    if args.command in {"prepare", "bootstrap"}:
        from .prepare import prepare

        manifest = prepare(root, max_articles=args.pmc_max_articles)
        print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))
    if errors:
        print(json.dumps({"incomplete_downloads": errors}, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
