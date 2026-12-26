from io import BytesIO

from flask import Blueprint, current_app, jsonify, render_template, request

from app.services.image_processing import (
    ImageProcessingError,
    ImageValidationError,
    crop_image_regions,
    parse_and_validate_boxes,
    validate_and_preprocess,
)
from app.services.recognition import (
    RecognitionOutputError,
    RecognitionUnavailableError,
    recognize_image,
)
from app.services.nutrition import (
    NutritionDataError,
    NutritionRepository,
    calculate_nutrients,
)
from app.services.confirmation import (
    prepare_confirmed_input,
    prepare_confirmed_thali_items,
)


bp = Blueprint("main", __name__)


def _get_nutrition_repository():
    data_path = current_app.config["NUTRITION_DATA_PATH"]
    cache = current_app.extensions.setdefault("nutrition_repositories", {})
    repo = cache.get(data_path)
    if repo is None:
        repo = NutritionRepository(data_path)
        cache[data_path] = repo
    return repo


def _serialize_food(entry):
    return {
        "id": entry["id"],
        "name": entry["name"],
        "state": entry["state"],
        "method": entry.get("method", "not_specified"),
        "fibre_includes_resistant_starch": bool(
            entry.get("fibre_includes_resistant_starch", False)
        ),
    }


def _estimate_nutrition_for_recognition(recognition):
    items = recognition.get("items") or []
    if not items:
        return None

    top_name = items[0].get("name")
    if not top_name:
        return None

    repository = _get_nutrition_repository()
    model_id = current_app.config.get("RECOGNITION_MODEL_ID")
    try:
        entry = repository.resolve(top_name, model_id=model_id)
    except NutritionDataError as exc:
        return {
            "status": "unavailable",
            "food_name": top_name,
            "message": str(exc),
        }

    default_grams = entry.get("default_serving_grams")
    if isinstance(default_grams, (int, float)) and default_grams > 0:
        grams = float(default_grams)
        serving_unit = entry.get("default_serving_unit") or "reference serving"
        portion_source = "reference_serving_estimate"
    else:
        grams = 100.0
        serving_unit = "100 g reference portion"
        portion_source = "reference_100g_fallback"

    nutrients = calculate_nutrients(entry, grams)
    return {
        "status": "estimated",
        "is_estimate": True,
        "portion_source": portion_source,
        "serving_unit": serving_unit,
        "grams": grams,
        "food": _serialize_food(entry),
        "nutrients": nutrients,
        "source": entry.get("source", repository.source),
        "data_version": entry.get("data_version", repository.version),
        "note": "Estimated from reference serving data (not measured from image). Edit grams if needed.",
    }


@bp.get("/")
def index():
    repo = _get_nutrition_repository()
    supported_foods = sorted(
        {
            item
            for entry in repo.entries.values()
            for item in [entry["name"], *entry.get("aliases", [])[:2]]
        }
    )
    return render_template("index.html", supported_foods=supported_foods)


@bp.get("/health")
def health():
    return jsonify(status="ok"), 200


@bp.post("/api/analyze")
def analyze():
    upload = request.files.get("food-image")

    try:
        boxes = parse_and_validate_boxes(request.form.get("boxes"))
    except ImageValidationError as exc:
        return jsonify(error=str(exc)), 400

    try:
        result, processed_bytes = validate_and_preprocess(
            upload,
            temp_folder=current_app.config["TEMP_FOLDER"],
            max_dimension=current_app.config["MAX_IMAGE_DIMENSION"],
            max_side=current_app.config["PREPROCESS_MAX_SIDE"],
            max_pixels=current_app.config["MAX_IMAGE_PIXELS"],
            return_bytes=True,
        )
    except ImageValidationError as exc:
        return jsonify(error=str(exc)), 400
    except ImageProcessingError as exc:
        return jsonify(error=str(exc)), 422

    if boxes:
        try:
            crops = crop_image_regions(processed_bytes, boxes)
        except ImageValidationError as exc:
            return jsonify(error=str(exc)), 400

        regions = []
        est_totals = {
            "calories_kcal": 0.0,
            "protein_g": 0.0,
            "carbohydrates_g": 0.0,
            "fat_g": 0.0,
            "fibre_g": 0.0,
        }
        est_grams = 0.0
        est_count = 0
        est_unavailable = 0

        for crop in crops:
            try:
                crop_recognition = recognize_image(
                    crop["stream"],
                    model_id=current_app.config["RECOGNITION_MODEL_ID"],
                    confidence_threshold=current_app.config[
                        "RECOGNITION_CONFIDENCE_THRESHOLD"
                    ],
                    local_files_only=current_app.config.get(
                        "RECOGNITION_LOCAL_FILES_ONLY", False
                    ),
                )
            except (RecognitionUnavailableError, RecognitionOutputError) as exc:
                crop_recognition = {
                    "items": [],
                    "status": "unavailable",
                    "message": str(exc),
                    "device": "unknown",
                }
            estimate = _estimate_nutrition_for_recognition(crop_recognition)
            if estimate and estimate.get("status") == "estimated":
                est_count += 1
                est_grams += estimate["grams"]
                for key in est_totals:
                    est_totals[key] += estimate["nutrients"].get(key, 0.0)
            elif estimate and estimate.get("status") == "unavailable":
                est_unavailable += 1

            regions.append(
                {
                    "region_id": crop["region_id"],
                    "box": crop["box"],
                    "crop": crop["crop"],
                    "recognition": crop_recognition,
                    "estimate": estimate,
                }
            )

        payload = {
            "status": "preprocessed",
            "mode": "multi_item",
            "image": result,
            "regions": regions,
            "message": f"Processed {len(regions)} selected items locally.",
        }
        if est_count > 0:
            payload["estimated_totals"] = {
                "is_estimate": True,
                "grams": round(est_grams, 6),
                "nutrients": {k: round(v, 6) for k, v in est_totals.items()},
                "calculated_count": est_count,
                "unavailable_count": est_unavailable,
            }
        return jsonify(payload), 200

    try:
        recognition = recognize_image(
            BytesIO(processed_bytes),
            model_id=current_app.config["RECOGNITION_MODEL_ID"],
            confidence_threshold=current_app.config["RECOGNITION_CONFIDENCE_THRESHOLD"],
            local_files_only=current_app.config.get(
                "RECOGNITION_LOCAL_FILES_ONLY", False
            ),
        )
    except (RecognitionUnavailableError, RecognitionOutputError) as exc:
        return jsonify(
            status="preprocessed",
            mode="single_item",
            image=result,
            recognition={
                "items": [],
                "status": "unavailable",
                "message": str(exc),
                "device": "unknown",
            },
        ), 200

    return jsonify(
        status="preprocessed",
        mode="single_item",
        image=result,
        recognition=recognition,
        estimate=_estimate_nutrition_for_recognition(recognition),
        message="The image was processed locally.",
    ), 200


@bp.post("/api/nutrition/calculate")
def calculate_nutrition():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON request body is required."), 400

    food_name = payload.get("food_name")
    grams = payload.get("grams")

    if not isinstance(food_name, str) or not food_name.strip():
        return jsonify(error="A food name is required."), 400

    if isinstance(grams, bool):
        return jsonify(error="Weight must be numeric."), 400
    try:
        grams = float(grams)
    except (TypeError, ValueError):
        return jsonify(error="Weight must be numeric."), 400

    try:
        repository = _get_nutrition_repository()
        entry = repository.resolve(
            food_name,
            model_id=current_app.config.get("RECOGNITION_MODEL_ID"),
        )
        nutrients = calculate_nutrients(entry, grams)
    except NutritionDataError as exc:
        return jsonify(error=str(exc)), 404

    return jsonify(
        status="calculated",
        food=_serialize_food(entry),
        grams=grams,
        nutrients=nutrients,
        source=entry.get("source", repository.source),
        data_version=entry.get("data_version", repository.version),
    ), 200


@bp.post("/api/confirmation/prepare")
def prepare_confirmation():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON request body is required."), 400

    food_name = payload.get("food_name")
    grams = payload.get("grams")
    confirmed = payload.get("confirmed") is True

    if not isinstance(food_name, str) or not food_name.strip():
        return jsonify(error="A food name is required."), 400
    if isinstance(grams, bool):
        return jsonify(error="Confirmed weight must be numeric."), 400
    try:
        grams = float(grams)
    except (TypeError, ValueError):
        return jsonify(error="Confirmed weight must be numeric."), 400

    try:
        repository = _get_nutrition_repository()
        confirmation = prepare_confirmed_input(
            repository=repository,
            food_name=food_name,
            grams=grams,
            confirmed=confirmed,
            model_id=current_app.config.get("RECOGNITION_MODEL_ID"),
        )
    except NutritionDataError as exc:
        return jsonify(error=str(exc)), 400

    return jsonify(status="confirmed", **confirmation), 200


@bp.post("/api/thali/calculate")
def calculate_thali():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A JSON request body is required."), 400

    raw_items = payload.get("items")
    repository = _get_nutrition_repository()
    model_id = current_app.config.get("RECOGNITION_MODEL_ID")

    try:
        prepared_items = prepare_confirmed_thali_items(
            repository=repository,
            items=raw_items,
            model_id=model_id,
        )
    except NutritionDataError as exc:
        return jsonify(error=str(exc)), 400

    results = []
    totals = {
        "calories_kcal": 0.0,
        "protein_g": 0.0,
        "carbohydrates_g": 0.0,
        "fat_g": 0.0,
        "fibre_g": 0.0,
    }
    total_grams = 0.0
    calculated_count = 0
    unavailable_count = 0

    for item in prepared_items:
        if item["status"] == "unavailable":
            unavailable_count += 1
            results.append(
                {
                    "region_id": item["region_id"],
                    "status": "unavailable",
                    "food_name": item["food_name"],
                    "grams": item["grams"],
                    "error": item["error"],
                }
            )
            continue

        entry = item["entry"]
        grams = item["grams"]
        nutrients = calculate_nutrients(entry, grams)
        calculated_count += 1
        total_grams += grams
        for key in totals:
            totals[key] += nutrients.get(key, 0.0)

        results.append(
            {
                "region_id": item["region_id"],
                "status": "calculated",
                "food": _serialize_food(entry),
                "grams": grams,
                "portion_source": "user_confirmed",
                "nutrients": nutrients,
                "source": entry.get("source", repository.source),
                "data_version": entry.get("data_version", repository.version),
            }
        )

    if calculated_count == 0:
        return jsonify(
            error="Nutrition data is not available for any selected thali item.",
            items=results,
        ), 404

    rounded_totals = {key: round(val, 6) for key, val in totals.items()}
    return jsonify(
        status="calculated",
        items=results,
        totals={
            "grams": round(total_grams, 6),
            "nutrients": rounded_totals,
        },
        calculated_count=calculated_count,
        unavailable_count=unavailable_count,
        partial=unavailable_count > 0,
        uncertainties=[
            "Hidden ingredients are unknown.",
            "Recipe variation is unknown.",
            "The estimate may not match a household or restaurant serving.",
        ],
    ), 200

