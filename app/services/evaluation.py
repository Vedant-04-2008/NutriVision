import json
import tempfile
import time
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path

from werkzeug.datastructures import FileStorage

from app.services.image_processing import (
    crop_image_regions,
    parse_and_validate_boxes,
    validate_and_preprocess,
)
from app.services.recognition import RecognitionService


def normalize_eval_label(label):
    return " ".join(str(label).strip().lower().replace("_", " ").replace("-", " ").split())


def evaluate_predictions(records, confidence_threshold=0.35):
    per_dish_acc = defaultdict(
        lambda: {
            "count": 0,
            "top1_correct": 0,
            "top3_correct": 0,
            "confidences": [],
            "confusions": Counter(),
        }
    )

    total = 0
    top1_correct = 0
    top3_correct = 0
    low_confidence_count = 0
    all_confidences = []
    latencies = []

    for record in records:
        expected = normalize_eval_label(record["expected_label"])
        preds = record.get("predictions") or []
        top_names = [normalize_eval_label(p["name"]) for p in preds if p.get("name")]
        top1_name = top_names[0] if top_names else "<none>"
        top1_conf = float(preds[0]["confidence"]) if preds else 0.0

        is_top1 = top1_name == expected
        is_top3 = expected in top_names[:3]

        total += 1
        top1_correct += int(is_top1)
        top3_correct += int(is_top3)
        if top1_conf < confidence_threshold:
            low_confidence_count += 1
        all_confidences.append(top1_conf)
        if "latency_seconds" in record and record["latency_seconds"] is not None:
            latencies.append(float(record["latency_seconds"]))

        dish = per_dish_acc[expected]
        dish["count"] += 1
        dish["top1_correct"] += int(is_top1)
        dish["top3_correct"] += int(is_top3)
        dish["confidences"].append(top1_conf)
        if not is_top1:
            dish["confusions"][top1_name] += 1

    per_dish = {}
    failing_dishes = []
    for dish_name in sorted(per_dish_acc):
        stats = per_dish_acc[dish_name]
        count = stats["count"]
        t1_acc = round(stats["top1_correct"] / count, 4) if count else 0.0
        t3_acc = round(stats["top3_correct"] / count, 4) if count else 0.0
        mean_conf = (
            round(sum(stats["confidences"]) / len(stats["confidences"]), 4)
            if stats["confidences"]
            else 0.0
        )
        entry = {
            "count": count,
            "top1_correct": stats["top1_correct"],
            "top3_correct": stats["top3_correct"],
            "top1_accuracy": t1_acc,
            "top3_accuracy": t3_acc,
            "mean_confidence": mean_conf,
            "top_confusions": dict(stats["confusions"].most_common(3)),
        }
        per_dish[dish_name] = entry
        if t1_acc < 1.0:
            failing_dishes.append(
                {
                    "dish": dish_name,
                    "top1_accuracy": t1_acc,
                    "top3_accuracy": t3_acc,
                    "count": count,
                    "top_confusions": entry["top_confusions"],
                }
            )

    failing_dishes.sort(key=lambda d: (d["top1_accuracy"], d["top3_accuracy"], d["dish"]))

    return {
        "total_items": total,
        "top1_correct": top1_correct,
        "top3_correct": top3_correct,
        "top1_accuracy": round(top1_correct / total, 4) if total else 0.0,
        "top3_accuracy": round(top3_correct / total, 4) if total else 0.0,
        "mean_top1_confidence": (
            round(sum(all_confidences) / len(all_confidences), 4)
            if all_confidences
            else 0.0
        ),
        "low_confidence_count": low_confidence_count,
        "mean_latency_seconds": (
            round(sum(latencies) / len(latencies), 4) if latencies else 0.0
        ),
        "per_dish": per_dish,
        "failing_dishes": failing_dishes,
    }


def _mime_for_path(path):
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def run_manifest_evaluation(
    manifest_path,
    model_id,
    confidence_threshold=0.35,
    local_files_only=True,
    categories=None,
    limit=None,
    service=None,
):
    manifest_file = Path(manifest_path)
    entries = json.loads(manifest_file.read_text(encoding="utf-8"))
    if categories:
        allowed = set(categories)
        entries = [e for e in entries if e.get("category") in allowed]
    if limit is not None:
        entries = entries[:limit]

    recognition_svc = service or RecognitionService(
        model_id=model_id,
        confidence_threshold=confidence_threshold,
        local_files_only=local_files_only,
    )

    records = []
    with tempfile.TemporaryDirectory(prefix="nutrivision-eval-") as temp_dir:
        for entry in entries:
            image_path = Path(entry["path"])
            mime = _mime_for_path(image_path)
            with image_path.open("rb") as fh:
                upload = FileStorage(
                    stream=BytesIO(fh.read()),
                    filename=image_path.name,
                    content_type=mime,
                )
            _, processed_bytes = validate_and_preprocess(
                upload,
                temp_folder=temp_dir,
                return_bytes=True,
            )

            regions = entry.get("regions")
            if isinstance(regions, list) and regions:
                boxes = parse_and_validate_boxes([r["box"] for r in regions])
                crops = crop_image_regions(processed_bytes, boxes)
                for region_meta, crop in zip(regions, crops):
                    started = time.perf_counter()
                    res = recognition_svc.recognize(crop["stream"])
                    elapsed = time.perf_counter() - started
                    records.append(
                        {
                            "path": str(image_path),
                            "expected_label": region_meta["label"],
                            "predictions": res.get("items", []),
                            "latency_seconds": elapsed,
                        }
                    )
            else:
                started = time.perf_counter()
                res = recognition_svc.recognize(BytesIO(processed_bytes))
                elapsed = time.perf_counter() - started
                records.append(
                    {
                        "path": str(image_path),
                        "expected_label": entry["label"],
                        "predictions": res.get("items", []),
                        "latency_seconds": elapsed,
                    }
                )

    summary = evaluate_predictions(
        records,
        confidence_threshold=confidence_threshold,
    )
    summary["model_id"] = model_id
    summary["manifest_path"] = str(manifest_file)
    summary["local_files_only"] = local_files_only
    return summary
