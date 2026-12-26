# NutriVision AI — Step 3 AI Integration Design Contract (`AI-SPEC.md`)

**Phase:** Execution Plan Step 3 — Multi-Item Thali (Manual Boxes)  
**Architecture Baseline:** Local-first Flask web app + Hugging Face `transformers` / PyTorch classification + deterministic JSON nutrition engine (`INDB` CC BY 4.0 & `USDA` CC0 1.0)

---

## 1. Framework & Model Selection

- **Inference Stack:** `torch` + `transformers` (`AutoImageProcessor`, `AutoModelForImageClassification`) managed by `RecognitionService` in `app/services/recognition.py`.
- **Active Classification Model:** `DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3` (Apache-2.0 card metadata; 20 food classes; CPU inference supported with CUDA optional).
- **Concurrency & Memory Policy:**
  - Single lazy-loaded model instance protected by `threading.Lock` (`_load`), keeping only one active heavy AI model in memory.
  - Sequential crop inference under `torch.inference_mode()` with a hard cap of `MAX_THALI_BOXES = 20` regions per upload to bound latency and RAM/VRAM.
- **Deterministic Boundary:** The AI model produces *only* ranked label suggestions (`top-3`) with confidence scores and `low_confidence` flags. All nutrition math remains strictly deterministic inside `app/services/nutrition.py` and `app/services/confirmation.py`.

---

## 2. Step 3 Implementation Guidance

1. **Resolution-Independent Normalized Boxes:**
   - The frontend captures bounding boxes in normalized `[0.0, 1.0]` coordinates (`x`, `y`, `width`, `height`) relative to the displayed image.
   - Normalized coordinates remain valid across browser EXIF auto-orientation and backend preprocessing (`ImageOps.exif_transpose` + `thumbnail` resize to `PREPROCESS_MAX_SIDE = 1024`).
2. **Crop Validation & Safe Failure:**
   - Reject malformed JSON, negative/out-of-bounds boxes, > 20 boxes, or crops smaller than `16x16` px after scaling (`400`).
   - Preprocess and rotate the uploaded image once, crop each region in memory, and classify each crop.
   - If the recognition model is unavailable, return `status: "unavailable"` per region while still allowing manual food-name entry and gram confirmation for every box.
3. **Per-Item Confirmation & Thali Totaling:**
   - Each region produces an independent editable card (model suggestions including `low_confidence` options, food name input, gram weight `1..5000`, confirmation checkbox).
   - `POST /api/thali/calculate` requires `confirmed: true` and valid grams for every item, resolves each item against `data/foods.json` (including `model_label_mappings`), returns per-item nutrition (or clear `"not available"` status for unverified items), and sums verified items into thali totals.

---

## 3. Domain & Safety Guardrails

- **No AI Nutrition Authority:** Never infer portion weight in grams or nutrient totals from the model.
- **Provenance & Method Transparency:** Every calculated item reports `source`, `data_version`, `state` (`raw`, `cooked`, `prepared`), `method`, and `fibre_includes_resistant_starch`.
- **Uncertainties Preserved:** Hidden ingredients (oil, ghee, cream, spices) and recipe differences remain explicitly marked `"unknown"` / `"not_available"`.
- **Zero Persistent Image Storage:** Temporary upload files are deleted immediately in `finally` blocks after preprocessing.

---

## 4. Evaluation Strategy & Acceptance Criteria

### Step 3 Acceptance Gates (Automated Tests)
- Single-item flow (no boxes) preserves backward compatibility.
- A 5-item thali upload with 5 bounding boxes yields 5 separate crop classifications with distinct `region_id`s and editable outputs.
- Invalid boxes (out-of-bounds, zero-area, tiny crop, > 20 boxes) fail safely with `400`.
- Unconfirmed thali items are rejected (`400`).
- A confirmed 5-item thali calculates 5 per-item breakdowns and exact summed totals, while gracefully marking any unverified item `"not available"` without crashing.

### Upcoming Benchmark Targets (Steps 4–6)
- **Step 4 Evaluation Harness (`app/services/evaluation.py`, `scripts/evaluate_model.py`):**
  - Supports both flat single-item manifests (`path`, `label`) and boxed thali manifests (`path`, `regions: [{box, label}]`) routed through `validate_and_preprocess` and `crop_image_regions`.
  - Records overall and per-dish `top1_accuracy`, `top3_accuracy`, `mean_top1_confidence`, `low_confidence_count`, `mean_latency_seconds`, `top_confusions`, and sorted `failing_dishes`.
  - Local offline baseline run (`dima806/indian_food_image_detection` on 54-image `eval_mvp`, `local_files_only=True`): `5.56%` top-1 (`3/54`), `12.96%` top-3 (`7/54`), `0.3894 s/image` CPU (`data/eval_dima806_eval_mvp.json`).
  - Measuring the active app model (`DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3`, `347.7 MB` `pytorch_model.bin`) on `D:\NutriVision_Data\cache\hf` and evaluating 100+ user-labeled thali photos remain gated on download/data approval.
- **Hardware Target:** Keep per-crop CPU inference usable (`< 1 s` per crop) and prepare CUDA PyTorch verification on the local RTX 3050 (6 GB VRAM) before Step 6 detector training.
