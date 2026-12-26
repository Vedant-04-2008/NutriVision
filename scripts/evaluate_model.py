import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Keep Hugging Face cache on D: when NutriVision_Data cache exists so C: stays free.
DEFAULT_HF_HOME = Path(r"D:\NutriVision_Data\cache\hf")
if DEFAULT_HF_HOME.exists() and "HF_HOME" not in os.environ:
    os.environ["HF_HOME"] = str(DEFAULT_HF_HOME)

from app.services.evaluation import run_manifest_evaluation


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate a food classification model on a held-out manifest."
    )
    parser.add_argument("--manifest", required=True, help="Path to manifest JSON.")
    parser.add_argument(
        "--model-id",
        default="DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3",
        help="Hugging Face model ID or local path.",
    )
    parser.add_argument(
        "--category",
        action="append",
        dest="categories",
        help="Optional manifest category filter (repeatable).",
    )
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Allow downloading model files if not already cached.",
    )
    parser.add_argument("--output", help="Optional JSON path for evaluation report.")
    args = parser.parse_args()

    report = run_manifest_evaluation(
        manifest_path=args.manifest,
        model_id=args.model_id,
        local_files_only=not args.allow_download,
        categories=args.categories,
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
