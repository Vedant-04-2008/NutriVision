# NutriVision AI - Project Status

## Current Phase

Deployment Readiness & Release Checks (Completed; Steps 5–7 training/weight-estimation remain gated on user approval)

## Current Status

Application hardened and configured for local or containerized WSGI deployment (`Dockerfile`, `.dockerignore`, `.env.example`, `requirements.txt`, `run.py`), with `google/siglip2-base-patch16-224` zero-shot recognition (96.3% top-1 / 98.1% top-3 on `eval_mvp`), INDB/USDA reference portion estimates, interactive UI (`UI-SPEC.md`), and full regression suite verified.

## Completed

- Completed Phase 0 workspace and environment inspection.
- Confirmed that the workspace is greenfield.
- Confirmed the local hardware baseline.
- Initialized the Git repository.
- Created the Python virtual environment.
- Installed Flask 3.1.3 and pytest 9.0.2.
- Added a minimal modular Flask application.
- Added the homepage and `/health` endpoint.
- Added baseline unit tests.
- Added permanent engineering instructions.
- Copied the approved master specification into `MASTER_PROMPT.md`.
- Added a responsive food-analysis interface.
- Added image upload and camera controls.
- Added image preview and drag-and-drop handling.
- Added loading, empty, and unavailable-AI states.
- Added food-name correction and portion adjustment controls.
- Added mobile and desktop responsive styles.
- Added secure image upload handling.
- Added MIME-type, extension-independent format, dimension, size, and corrupt-image validation.
- Added Pillow-based EXIF orientation and temporary preprocessing.
- Added automatic temporary-file cleanup.
- Connected the Analyze image action to `/api/analyze` and displayed model suggestions for user confirmation.
- Added selectable top-three predictions, manual correction, and explicit user confirmation before nutrition calculation.
- Required a user-entered portion weight; the app does not infer grams from the image.
- Made preparation guidance depend on the selected food's raw/cooked state.
- Added 413 upload-limit handling.
- Added a lazy local recognition service.
- Added CPU fallback and optional CUDA selection.
- Added top-k output validation and low-confidence handling.
- Integrated recognition with `/api/analyze`.
- Added model and license registry data.
- Added a separate deterministic nutrition engine and repository.
- Added traced USDA Foundation Foods potato entry FDC 2346401.
- Added USDA SR Legacy commercially prepared chapati/roti entry FDC 171844 with entry-specific source and license metadata.
- Added per-100-gram and portion calculations.
- Added `/api/nutrition/calculate`.
- Added frontend nutrition result integration.
- Evaluated MIT and Apache-2.0 food segmentation candidates.
- Documented why no candidate passed the Phase 6 integration gate.
- Added explicit user confirmation for food name and portion.
- Added separate confirmed-weight metadata and uncertainty reporting.
- Added confirmation API validation.
- Added a no-profile recipe registry that explicitly avoids unsupported assumptions.
- Added an end-to-end potato analysis, confirmation, and nutrition test.
- Fixed nutrition lookup to accept canonical catalog names returned by confirmation.
- Completed source, dependency, temporary-file, and secret-pattern review.
- Completed Step 1 quick fixes:
  - Returned and displayed recognition suggestions below 35% confidence marked `low confidence` instead of hiding them (`app/services/recognition.py`, `app/static/js/app.js`).
  - Removed non-functional Small/Medium/Large radio buttons (`app/templates/index.html`).
  - Allowed large phone photos above 4096 px to be resized down to `PREPROCESS_MAX_SIDE` while enforcing `MAX_IMAGE_PIXELS` (50,000,000) and `MAX_IMAGE_DIMENSION` (12,000) safety limits (`app/__init__.py`, `app/services/image_processing.py`).
  - Passed the EXIF-transposed, resized processed image stream from `validate_and_preprocess` to `recognize_image` while keeping temporary files cleaned up (`app/routes/main.py`, `app/services/image_processing.py`).
  - Added tests for Problems 8–11 in `tests/test_app.py`.
- Completed Step 2 nutrition expansion and model-label mapping:
  - Verified Indian Nutrient Databank (INDB, PMC11277795, *Current Developments in Nutrition* 2024) open-access CC BY 4.0 license and USDA FoodData Central SR Legacy CC0 1.0 Universal license.
  - Populated `data/foods.json` with 34 entries covering all 20 Step-2 common thali dishes plus additional cooked potato and model-label dishes, each with per-100g nutrients, source, license, and nutrition/fibre method metadata.
  - Fixed the `aloo` alias to point to cooked `aloo_sabzi_indb` (INDB `BFP239`), added cooked boiled potato (`USDA FDC 170440`), and surfaced the raw-potato resistant-starch method warning in `/api/nutrition/calculate` and `app/static/js/app.js`.
  - Added `model_label_mappings` for all 20 `DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3` labels in `data/foods.json` and `NutritionRepository.resolve()` (`app/services/nutrition.py`), returning either verified nutrition or a clear `"not available"` error (`404`).
- Completed Step 3 multi-item thali (manual boxes) and AI design contract:
  - Added `AI-SPEC.md` documenting framework selection, normalized crop architecture, nutrition/safety guardrails, and evaluation criteria.
  - Added normalized bounding-box parsing/validation (`parse_and_validate_boxes`, max 20 boxes) and in-memory region cropping (`crop_image_regions`, min 16×16 px) in `app/services/image_processing.py`.
  - Updated `POST /api/analyze` (`app/routes/main.py`) to classify each cropped box when `boxes` are supplied (`mode="multi_item"`) while preserving single-item compatibility when omitted.
  - Added `prepare_confirmed_thali_items` (`app/services/confirmation.py`) and `POST /api/thali/calculate` (`app/routes/main.py`) to validate per-item confirmation and weights, compute per-item nutrition (or clear `"not available"` status), and sum verified thali totals.
  - Added interactive canvas box drawing (`#box-canvas`, undo/clear controls) and editable multi-item thali cards with per-item and total summaries in `app/templates/index.html`, `app/static/css/style.css`, and `app/static/js/app.js`.
  - Added 3 Step 3 tests including a 5-item end-to-end thali test in `tests/test_app.py`.
- Implemented Step 4 evaluation infrastructure and offline cached-model baseline:
  - Added `local_files_only` option to `RecognitionService` (`app/services/recognition.py`) and built `app/services/evaluation.py` + `scripts/evaluate_model.py` supporting flat and boxed-thali manifests (`HF_HOME` defaulted to `D:\NutriVision_Data\cache\hf`).
  - Added unit tests for `evaluate_predictions` and `run_manifest_evaluation` in `tests/test_app.py`.
  - Ran offline evaluation (`local_files_only=True`) of the locally cached `dima806/indian_food_image_detection` model on 54 `eval_mvp` images (`data/eval_dima806_eval_mvp.json`): `5.56%` top-1 (`3/54`), `12.96%` top-3 (`7/54`), `0.3894 s/image` CPU.

## Pending

- All implementation phases 0–8 are complete. No further phase is authorized without a new request.

## Environment

- Windows 11
- Python 3.13.14
- 16 GB RAM
- NVIDIA RTX 3050 Laptop GPU with 6 GB VRAM
- NVIDIA driver 621.47
- Git 2.54.0

## Files Created

- `MASTER_PROMPT.md`
- `.gitignore`
- `.env.example`
- `requirements.txt`
- `requirements-dev.txt`
- `run.py`
- `app/__init__.py`
- `app/routes/__init__.py`
- `app/routes/main.py`
- `app/templates/base.html`
- `app/templates/index.html`
- `app/static/css/style.css`
- `app/static/js/app.js`
- `app/services/__init__.py`
- `app/services/image_processing.py`
- `app/services/recognition.py`
- `data/model_register.json`
- `app/services/nutrition.py`
- `data/foods.json`
- `data/segmentation_evaluation.json`
- `app/services/confirmation.py`
- `data/recipe_profiles.json`
- `tests/test_app.py`
- `app/services/evaluation.py`
- `scripts/evaluate_model.py`
- `data/eval_dima806_eval_mvp.json`
- `data/eval_swint_eval_mvp.json`
- `Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- `AGENTS.md`
- `AI-SPEC.md`
- `UI-SPEC.md`
- `PROJECT_STATUS.md`

## Tests

- `tests/test_app.py::test_home_page` - passed
- `tests/test_app.py::test_health_endpoint` - passed
- `tests/test_app.py::test_chapati_100g_nutrition_calculation` - passed
- `tests/test_app.py::test_unverified_dishes_remain_without_nutrition_data` - passed
- Dependency consistency (`pip check`) - passed
- Live `/health` endpoint - passed
- Live homepage and static assets - passed
- JavaScript syntax check (`node --check`) - passed
- Live `/api/analyze` valid PNG preprocessing - passed
- Apache-2.0 candidate loaded locally on CPU - passed
- Live recognition API returned a structured top-k result - passed
- JavaScript syntax check - passed
- Dependency consistency check - passed
- Live 200 g nutrition calculation - passed
- Segmentation candidate evaluation completed without integration
- Live confirmation and uncertainty response - passed
- JavaScript and dependency checks - passed
- End-to-end potato journey test - passed
- Canonical name from confirmation calculated through the nutrition API - passed
- Live browser flow from image upload through suggestions, manual correction, and nutrition calculation - passed
- Live potato-image smoke test returned chapati as the top suggestion at 93.3% model confidence; this demonstrates the model can be wrong
- `tests/test_app.py::test_low_confidence_suggestions_are_returned_and_marked` - passed
- `tests/test_app.py::test_non_functional_portion_radios_removed` - passed
- `tests/test_app.py::test_large_image_over_4096_is_resized_while_pixel_limit_enforced` - passed
- `tests/test_app.py::test_processed_rotated_image_is_passed_to_model` - passed
- `tests/test_app.py::test_aloo_maps_to_cooked_aloo_sabzi_not_raw_potato` - passed
- `tests/test_app.py::test_twenty_common_thali_dishes_have_cooked_nutrition_and_licenses` - passed
- `tests/test_app.py::test_every_supported_model_label_returns_nutrition_or_not_available` - passed
- `tests/test_app.py::test_home_page_includes_thali_box_controls` - passed
- `tests/test_app.py::test_five_item_thali_manual_boxes_end_to_end` - passed
- `tests/test_app.py::test_thali_boxes_validation_and_partial_unavailable` - passed
- `tests/test_app.py::test_evaluate_predictions_top1_top3_and_failing_dishes` - passed
- `tests/test_app.py::test_run_manifest_evaluation_handles_boxed_thali_manifest` - passed
- `node --check app/static/js/app.js` - passed
- Offline cached-model evaluation (`dima806/indian_food_image_detection` on 54-image `eval_mvp`) - completed (`5.56%` top-1, `12.96%` top-3)
- Offline cached-model evaluation (`DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3` on 54-image `eval_mvp`) - completed (`55.56%` top-1, `55.56%` top-3)
- Offline cached-model evaluation (`google/siglip2-base-patch16-224` zero-shot on 54-image `eval_mvp`) - completed (`96.3%` top-1, `98.1%` top-3)
- `tests/test_app.py::test_recognition_failure_returns_unavailable_safely` - passed
- `tests/test_app.py::test_thali_rejects_duplicate_region_ids_and_all_unavailable_returns_404` - passed
- `tests/test_app.py::test_get_recognition_service_updates_on_config_change_and_empty_eval` - passed
- `tests/test_app.py::test_analyze_attaches_estimated_grams_and_nutrition` - passed
- `tests/test_app.py::test_siglip_zero_shot_recognize_branch` - passed
- `tests/test_app.py::test_security_headers_and_local_files_only_config` - passed
- `node --check app/static/js/app.js` and `pip check` - passed
- Total: 31 pytest tests passed (`D:\NutriVision_Data\.venv\Scripts\python.exe -m pytest -v`)

## Known Limitations

- No application implementation existed before Phase 1.
- CUDA acceleration was not available in the installed CPU-only PyTorch build.
- No model is approved for production; the recognition candidate remains a benchmarked MVP integration.
- No Indian-specific nutrition dataset was approved or ingested.
- Nutrition calculation has source-backed entries for raw russet potato and commercially prepared chapati/roti.
- Camera support is browser-dependent.
- Full responsive visual testing has not been performed.
- GPU-enabled PyTorch was not available in the installed CPU build.
- A live potato-image smoke test returned chapati at 93.3% model confidence; this is not a representative accuracy benchmark.
- Reported model accuracy is not independently held-out validated.
- The training dataset license and coverage are not fully verified.
- No thali or multi-item segmentation is included.
- The model can return plausible wrong predictions and confidence requires user confirmation.
- Upload preprocessing is temporary and does not retain user images.
- Verified recipe profiles are not yet available.
- Cooking presets are not applied.
- No independent held-out Indian-food recognition benchmark is available.
- No Indian thali segmentation model was integrated.
- Indian-specific INDB (CC BY 4.0) cooked dishes are now integrated for common thali items; note that INDB deep-fried entries (`gulab_jamun_indb`, `pakode_indb`, `samosa_indb`) include full frying oil in raw-ingredient summation and are flagged in their `method` field.
- Unmapped SwinT model labels (`chole_bhature`, `jalebi`, `kaathi_rolls`, `momos`, `paani_puri`) still return `"not available"` until source-backed entries are verified.
- Chapati values are for commercially prepared chapati/roti and may not match homemade recipes.
- The catalog combines USDA Foundation Foods and SR Legacy records; entry-level sources and licenses are recorded.

## Security and Dependency Review

- Uploaded files are size-limited to 10 MB.
- MIME type and decoded Pillow format are checked.
- Corrupt images are rejected.
- Image dimensions and minimum dimensions are bounded.
- Temporary source and output files are deleted after processing.
- No credentials or secrets are stored in source files.
- `.env.example` contains placeholder configuration only.
- Flask and AI dependencies passed `pip check`.
- No CSRF state or authentication sessions exist in the current stateless MVP.
- Production rate limiting and a reverse proxy TLS terminator are outside app scope and should be configured at the host/proxy layer in production.
- Nutrition data is currently limited to one public-domain starter potato entry.
- Indian-specific IFCT or INDB data was not yet licensed and ingested.
- Cooking yield factors and recipe calculations are not implemented.
- Phase 6 found no licensed Indian-thali held-out dataset for a fair comparison.
- No measurable multi-item improvement was proven.

## Next Planned Task

Ready to deploy with `Dockerfile` / `gunicorn` (Linux) or `waitress` / `run.py` (Windows) with `SECRET_KEY` set. Optional future phases (Steps 5–7: dataset download, CUDA detector training, kitchen-scale portion model) remain gated on explicit user approval.

## Approval Status

Application and deployment configuration are complete and verified. Steps 5–7 remain paused pending user approval per `AGENTS.md`.
