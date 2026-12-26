from app import create_app
import json
from io import BytesIO
from pathlib import Path

import torch
from PIL import Image
from app.routes import main as main_routes
from app.services.nutrition import (
    NutritionDataError,
    NutritionRepository,
    calculate_nutrients,
)
from app.services.recognition import (
    RecognitionOutputError,
    RecognitionService,
    RecognitionUnavailableError,
    get_recognition_service,
)
from app.services.evaluation import evaluate_predictions, run_manifest_evaluation


def test_home_page():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.get("/")

    assert response.status_code == 200
    assert b"NutriVision AI" in response.data
    assert b"Add a food image" in response.data
    assert b"Upload image" in response.data
    assert b"Use camera" in response.data
    assert b'id="analyze-image-button" type="submit"' in response.data
    assert b'id="recognition-suggestions"' in response.data
    assert b"Portion size" in response.data


def test_health_endpoint():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_missing_upload_is_rejected():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post("/api/analyze", data={}, content_type="multipart/form-data")

    assert response.status_code == 400
    assert "image file" in response.get_json()["error"].lower()


def test_valid_image_is_preprocessed(monkeypatch):
    app = create_app({
        "TESTING": True,
        "MAX_CONTENT_LENGTH": 10 * 1024 * 1024,
        "TEMP_FOLDER": "instance/test-tmp",
        "MAX_IMAGE_DIMENSION": 4096,
        "PREPROCESS_MAX_SIDE": 1024,
    })

    image_bytes = BytesIO()
    Image.new("RGB", (64, 64), color="green").save(image_bytes, format="PNG")
    image_bytes.seek(0)

    monkeypatch.setattr(
        main_routes,
        "recognize_image",
        lambda *_args, **_kwargs: {
            "items": [
                {
                    "name": "dal",
                    "category": "recognized_food",
                    "confidence": 0.42,
                }
            ],
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": "cpu",
        },
    )

    with app.test_client() as client:
        response = client.post(
            "/api/analyze",
            data={"food-image": (image_bytes, "test.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "preprocessed"
    assert payload["recognition"]["status"] == "recognized"
    assert payload["recognition"]["items"][0]["name"] == "dal"
    assert payload["image"]["width"] == 64
    assert payload["image"]["height"] == 64


def test_corrupt_image_is_rejected():
    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": "instance/test-tmp",
        "MAX_CONTENT_LENGTH": 10 * 1024 * 1024,
        "MAX_IMAGE_DIMENSION": 4096,
        "PREPROCESS_MAX_SIDE": 1024,
    })

    corrupt_image = BytesIO(b"not an image")

    with app.test_client() as client:
        response = client.post(
            "/api/analyze",
            data={"food-image": (corrupt_image, "broken.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert response.status_code == 400
    assert "corrupt" in response.get_json()["error"].lower()


def test_potato_100g_nutrition_calculation():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post(
            "/api/nutrition/calculate",
            json={"food_name": "potato", "grams": 100},
        )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "calculated"
    assert payload["nutrients"]["calories_kcal"] == 80.952363
    assert payload["nutrients"]["protein_g"] == 2.27375
    assert payload["food"]["fibre_includes_resistant_starch"] is True
    assert "resistant starch" in payload["food"]["method"].lower()
    assert payload["data_version"] == "starter-2"


def test_chapati_100g_nutrition_calculation():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post(
            "/api/nutrition/calculate",
            json={"food_name": "chapatti", "grams": 100},
        )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["food"]["id"] == "chapati_commercial_prepared"
    assert payload["nutrients"] == {
        "calories_kcal": 297.0,
        "protein_g": 11.25,
        "carbohydrates_g": 46.36,
        "fat_g": 7.45,
        "fibre_g": 4.9,
    }
    assert payload["source"]["name"] == "USDA FoodData Central SR Legacy"
    assert payload["source"]["license"] == "CC0 1.0 Universal"
    assert payload["data_version"] == "SR Legacy (FDC published 2019-04-01)"


def test_potato_200g_nutrition_calculation():
    app = create_app({"TESTING": True})
    repository = NutritionRepository(app.config["NUTRITION_DATA_PATH"])
    entry = repository.resolve("potato")

    nutrients = calculate_nutrients(entry, 200)

    assert nutrients["calories_kcal"] == 161.904725
    assert nutrients["protein_g"] == 4.5475
    assert nutrients["carbohydrates_g"] == 35.5425


def test_aloo_maps_to_cooked_aloo_sabzi_not_raw_potato():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        aloo_resp = client.post(
            "/api/nutrition/calculate",
            json={"food_name": "aloo", "grams": 100},
        )
        boiled_resp = client.post(
            "/api/nutrition/calculate",
            json={"food_name": "boiled potato", "grams": 100},
        )

    assert aloo_resp.status_code == 200
    aloo_payload = aloo_resp.get_json()
    assert aloo_payload["food"]["id"] == "aloo_sabzi_indb"
    assert aloo_payload["food"]["state"] == "cooked"
    assert aloo_payload["food"]["fibre_includes_resistant_starch"] is False
    assert aloo_payload["nutrients"]["fibre_g"] == 2.4221

    assert boiled_resp.status_code == 200
    boiled_payload = boiled_resp.get_json()
    assert boiled_payload["food"]["id"] == "potato_boiled_without_skin_usda"
    assert boiled_payload["food"]["state"] == "cooked"
    assert boiled_payload["food"]["fibre_includes_resistant_starch"] is False
    assert boiled_payload["nutrients"]["fibre_g"] == 1.8


def test_missing_nutrition_data_is_reported():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post(
            "/api/nutrition/calculate",
            json={"food_name": "unknown dish", "grams": 150},
        )

    assert response.status_code == 404
    assert "unavailable" in response.get_json()["error"].lower()


def test_unverified_dishes_remain_without_nutrition_data():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        for food_name in ("chole_bhature", "jalebi", "kaathi_rolls", "momos", "paani_puri"):
            response = client.post(
                "/api/nutrition/calculate",
                json={"food_name": food_name, "grams": 100},
            )

            assert response.status_code == 404
            error_text = response.get_json()["error"].lower()
            assert "not available" in error_text
            assert "unavailable" in error_text


def test_user_confirmation_is_required():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post(
            "/api/confirmation/prepare",
            json={"food_name": "potato", "grams": 150, "confirmed": False},
        )

    assert response.status_code == 400
    assert "confirm" in response.get_json()["error"].lower()


def test_confirmed_portion_records_uncertainty():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.post(
            "/api/confirmation/prepare",
            json={"food_name": "aloo", "grams": 150, "confirmed": True},
        )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "confirmed"
    assert payload["food"]["id"] == "aloo_sabzi_indb"
    assert payload["food"]["state"] == "cooked"
    assert payload["portion"]["source"] == "user_confirmed"
    assert payload["portion"]["grams"] == 150.0
    assert payload["assumptions"]["hidden_ingredients"] == "unknown"
    assert payload["assumptions"]["recipe_profile"] == "not_available"


def test_end_to_end_potato_journey(monkeypatch):
    app = create_app({"TESTING": True})

    monkeypatch.setattr(
        main_routes,
        "recognize_image",
        lambda *_args, **_kwargs: {
            "items": [
                {
                    "name": "potato",
                    "category": "recognized_food",
                    "confidence": 0.42,
                }
            ],
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": "cpu",
        },
    )

    image_bytes = BytesIO()
    Image.new("RGB", (64, 64), color="green").save(image_bytes, format="PNG")
    image_bytes.seek(0)

    with app.test_client() as client:
        analysis_response = client.post(
            "/api/analyze",
            data={"food-image": (image_bytes, "potato.png", "image/png")},
            content_type="multipart/form-data",
        )
        confirmation_response = client.post(
            "/api/confirmation/prepare",
            json={"food_name": "potato", "grams": 200, "confirmed": True},
        )
        confirmation = confirmation_response.get_json()
        nutrition_response = client.post(
            "/api/nutrition/calculate",
            json={
                "food_name": confirmation["food"]["name"],
                "grams": confirmation["portion"]["grams"],
            },
        )

    assert analysis_response.status_code == 200
    assert analysis_response.get_json()["recognition"]["items"][0]["name"] == "potato"
    assert confirmation_response.status_code == 200
    assert confirmation_response.get_json()["portion"]["source"] == "user_confirmed"
    assert nutrition_response.status_code == 200
    assert nutrition_response.get_json()["nutrients"]["calories_kcal"] == 161.904725


def test_low_confidence_suggestions_are_returned_and_marked():
    class FakeProcessor:
        def __call__(self, images, return_tensors):
            return {"pixel_values": torch.zeros((1, 3, 224, 224))}

    class FakeModel:
        class config:
            id2label = {0: "dal", 1: "rice", 2: "chapati", 3: "raita"}

        def __call__(self, **_inputs):
            class Output:
                # Softmax gives ~0.28, ~0.26, ~0.24, ~0.22 (all < 0.35)
                logits = torch.tensor([[0.25, 0.17, 0.09, 0.0]])

            return Output()

    service = RecognitionService(model_id="unused", confidence_threshold=0.35)
    service._processor = FakeProcessor()
    service._model = FakeModel()
    service._device = torch.device("cpu")

    image_bytes = BytesIO()
    Image.new("RGB", (64, 64), color="orange").save(image_bytes, format="PNG")
    image_bytes.seek(0)

    result = service.recognize(image_bytes)

    assert result["status"] == "uncertain"
    assert len(result["items"]) == 3
    assert all(item["low_confidence"] is True for item in result["items"])
    assert result["items"][0]["confidence"] < 0.35
    assert "low confidence" in result["message"].lower()


def test_non_functional_portion_radios_removed():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.get("/")

    assert response.status_code == 200
    assert b'name="portion"' not in response.data
    assert b'id="portion-grams"' in response.data
    assert b"Portion size" in response.data


def test_large_image_over_4096_is_resized_while_pixel_limit_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(
        main_routes,
        "recognize_image",
        lambda *_args, **_kwargs: {
            "items": [],
            "status": "uncertain",
            "message": "No model output.",
            "device": "cpu",
        },
    )

    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(tmp_path / "tmp"),
        "PREPROCESS_MAX_SIDE": 1024,
    })

    # 4600x3200 (> 4096 px on a side, 14.72 MP < 50 MP safety limit)
    large_image = BytesIO()
    Image.new("RGB", (4600, 3200), color="beige").save(large_image, format="PNG")
    large_image.seek(0)

    with app.test_client() as client:
        ok_response = client.post(
            "/api/analyze",
            data={"food-image": (large_image, "phone.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert ok_response.status_code == 200
    payload = ok_response.get_json()
    assert payload["image"]["width"] == 1024
    assert payload["image"]["height"] == 712

    # Enforce safe pixel limit when exceeded
    restricted_app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(tmp_path / "tmp2"),
        "MAX_IMAGE_PIXELS": 100_000,
    })
    too_many_pixels = BytesIO()
    Image.new("RGB", (500, 500), color="blue").save(too_many_pixels, format="PNG")
    too_many_pixels.seek(0)

    with restricted_app.test_client() as client:
        rejected_response = client.post(
            "/api/analyze",
            data={"food-image": (too_many_pixels, "huge.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert rejected_response.status_code == 400
    assert "pixel" in rejected_response.get_json()["error"].lower()


def test_processed_rotated_image_is_passed_to_model(tmp_path, monkeypatch):
    captured = {}

    def fake_recognize_image(upload, **_kwargs):
        upload.seek(0)
        with Image.open(upload) as img:
            captured["size"] = img.size
            captured["format"] = img.format
        return {
            "items": [{"name": "chapati", "category": "recognized_food", "confidence": 0.8}],
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": "cpu",
        }

    monkeypatch.setattr(main_routes, "recognize_image", fake_recognize_image)

    temp_dir = tmp_path / "tmp"
    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(temp_dir),
        "PREPROCESS_MAX_SIDE": 1024,
    })

    # 2000x1000 JPEG with EXIF orientation=6 (90 deg rotation -> 1000x2000 -> resized to 512x1024)
    img = Image.new("RGB", (2000, 1000), color="brown")
    exif = img.getexif()
    exif[274] = 6  # Orientation tag: Rotate 90 CW / 270 CCW
    image_bytes = BytesIO()
    img.save(image_bytes, format="JPEG", exif=exif.tobytes())
    image_bytes.seek(0)

    with app.test_client() as client:
        response = client.post(
            "/api/analyze",
            data={"food-image": (image_bytes, "rotated.jpg", "image/jpeg")},
            content_type="multipart/form-data",
        )

    assert response.status_code == 200
    assert captured["format"] == "JPEG"
    assert captured["size"] == (512, 1024)
    assert list(Path(temp_dir).iterdir()) == []


def test_twenty_common_thali_dishes_have_cooked_nutrition_and_licenses():
    app = create_app({"TESTING": True})
    thali_dishes = [
        "chapati",
        "rice",
        "dal",
        "sambar",
        "rasam",
        "curd",
        "raita",
        "paneer curry",
        "chana",
        "rajma",
        "aloo sabzi",
        "bhindi",
        "mixed veg",
        "poha",
        "idli",
        "dosa",
        "papad",
        "pickle",
        "salad",
        "gulab jamun",
    ]

    with app.test_client() as client:
        for dish in thali_dishes:
            response = client.post(
                "/api/nutrition/calculate",
                json={"food_name": dish, "grams": 100},
            )
            assert response.status_code == 200, f"Failed for {dish}: {response.get_json()}"
            payload = response.get_json()
            assert payload["food"]["state"] in {"cooked", "prepared"}
            assert payload["food"]["fibre_includes_resistant_starch"] is False
            assert payload["food"]["method"]
            assert payload["source"]["license"] in {"CC BY 4.0", "CC0 1.0 Universal"}
            for key in ("calories_kcal", "protein_g", "carbohydrates_g", "fat_g", "fibre_g"):
                assert payload["nutrients"][key] >= 0


def test_every_supported_model_label_returns_nutrition_or_not_available():
    app = create_app({"TESTING": True})
    repository = NutritionRepository(app.config["NUTRITION_DATA_PATH"])

    # Verify both the active SigLIP2 model and the legacy SwinT model mappings
    assert app.config["RECOGNITION_MODEL_ID"] == "google/siglip2-base-patch16-224"
    swint_id = "DrishtiSharma/finetuned-SwinT-Indian-Food-Classification-v3"
    swint_expected = {
        "burger",
        "butter_naan",
        "chai",
        "chapati",
        "chole_bhature",
        "dal_makhani",
        "dhokla",
        "fried_rice",
        "idli",
        "jalebi",
        "kaathi_rolls",
        "kadai_paneer",
        "kulfi",
        "masala_dosa",
        "momos",
        "paani_puri",
        "pakode",
        "pav_bhaji",
        "pizza",
        "samosa",
    }

    swint_mapping = repository.get_model_label_mapping(swint_id)
    assert set(swint_mapping.keys()) == swint_expected

    siglip_mapping = repository.get_model_label_mapping("google/siglip2-base-patch16-224")
    assert len(siglip_mapping) == 40
    assert siglip_mapping["boiled rice"] == "boiled_rice_indb"
    assert siglip_mapping["plain dosa"] == "plain_dosa_indb"

    with app.test_client() as client:
        for label in sorted(siglip_mapping):
            response = client.post(
                "/api/nutrition/calculate",
                json={"food_name": label, "grams": 100},
            )
            if siglip_mapping[label] is not None:
                assert response.status_code == 200, f"Expected 200 for {label}"
                payload = response.get_json()
                assert payload["food"]["id"] == siglip_mapping[label]
                assert payload["source"]["license"] in {"CC BY 4.0", "CC0 1.0 Universal"}
            else:
                assert response.status_code == 404, f"Expected 404 for {label}"
                assert "not available" in response.get_json()["error"].lower()


def test_home_page_includes_thali_box_controls():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        response = client.get("/")

    assert response.status_code == 200
    for marker in (
        b'id="box-canvas"',
        b'id="undo-box-button"',
        b'id="clear-boxes-button"',
        b'id="thali-content"',
        b'id="calculate-thali-button"',
        b'id="thali-totals"',
        b'id="suggestion-chips"',
        b'id="supported-foods-list"',
        b'id="grams-minus-btn"',
        b'id="grams-plus-btn"',
        b'id="confirmed-result"',
    ):
        assert marker in response.data


def test_five_item_thali_manual_boxes_end_to_end(tmp_path, monkeypatch):
    predicted_dishes = ["chapati", "dal", "rice", "aloo", "curd"]
    captured_sizes = []

    def fake_recognize_crop(upload, **_kwargs):
        upload.seek(0)
        with Image.open(upload) as crop_img:
            captured_sizes.append(crop_img.size)
        dish = predicted_dishes[len(captured_sizes) - 1]
        return {
            "items": [
                {
                    "name": dish,
                    "category": "recognized_food",
                    "confidence": 0.78,
                    "low_confidence": False,
                }
            ],
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": "cpu",
        }

    monkeypatch.setattr(main_routes, "recognize_image", fake_recognize_crop)

    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(tmp_path / "tmp"),
        "PREPROCESS_MAX_SIDE": 1024,
    })

    plate = Image.new("RGB", (1000, 800), color="white")
    image_bytes = BytesIO()
    plate.save(image_bytes, format="JPEG")
    image_bytes.seek(0)

    boxes = [
        {"x": 0.05, "y": 0.05, "width": 0.25, "height": 0.35},
        {"x": 0.35, "y": 0.05, "width": 0.25, "height": 0.35},
        {"x": 0.65, "y": 0.05, "width": 0.30, "height": 0.35},
        {"x": 0.10, "y": 0.50, "width": 0.35, "height": 0.40},
        {"x": 0.55, "y": 0.50, "width": 0.35, "height": 0.40},
    ]

    with app.test_client() as client:
        analyze_resp = client.post(
            "/api/analyze",
            data={
                "food-image": (image_bytes, "thali.jpg", "image/jpeg"),
                "boxes": json.dumps(boxes),
            },
            content_type="multipart/form-data",
        )
        assert analyze_resp.status_code == 200
        analyze_payload = analyze_resp.get_json()
        assert analyze_payload["mode"] == "multi_item"
        regions = analyze_payload["regions"]
        assert len(regions) == 5
        assert [r["region_id"] for r in regions] == [1, 2, 3, 4, 5]
        assert [r["recognition"]["items"][0]["name"] for r in regions] == predicted_dishes
        assert captured_sizes == [
            (250, 280),
            (250, 280),
            (300, 280),
            (350, 320),
            (350, 320),
        ]

        confirmed_items = [
            {"region_id": 1, "food_name": "chapati", "grams": 80, "confirmed": True},
            {"region_id": 2, "food_name": "dal", "grams": 150, "confirmed": True},
            {"region_id": 3, "food_name": "rice", "grams": 180, "confirmed": True},
            {"region_id": 4, "food_name": "aloo sabzi", "grams": 120, "confirmed": True},
            {"region_id": 5, "food_name": "curd", "grams": 100, "confirmed": True},
        ]
        thali_resp = client.post(
            "/api/thali/calculate",
            json={"items": confirmed_items},
        )

    assert thali_resp.status_code == 200
    thali_payload = thali_resp.get_json()
    assert thali_payload["status"] == "calculated"
    assert thali_payload["calculated_count"] == 5
    assert thali_payload["unavailable_count"] == 0
    assert thali_payload["partial"] is False
    assert len(thali_payload["items"]) == 5
    assert thali_payload["totals"]["grams"] == 630.0

    for nutrient in ("calories_kcal", "protein_g", "carbohydrates_g", "fat_g", "fibre_g"):
        expected_sum = round(
            sum(item["nutrients"][nutrient] for item in thali_payload["items"]), 6
        )
        assert thali_payload["totals"]["nutrients"][nutrient] == expected_sum


def test_thali_boxes_validation_and_partial_unavailable(tmp_path):
    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(tmp_path / "tmp"),
    })

    plate = Image.new("RGB", (400, 400), color="tan")

    def make_upload():
        buf = BytesIO()
        plate.save(buf, format="PNG")
        buf.seek(0)
        return buf

    with app.test_client() as client:
        bad_json = client.post(
            "/api/analyze",
            data={"food-image": (make_upload(), "p.png", "image/png"), "boxes": "{bad"},
            content_type="multipart/form-data",
        )
        assert bad_json.status_code == 400

        out_of_bounds = client.post(
            "/api/analyze",
            data={
                "food-image": (make_upload(), "p.png", "image/png"),
                "boxes": json.dumps([{"x": 0.8, "y": 0.1, "width": 0.5, "height": 0.2}]),
            },
            content_type="multipart/form-data",
        )
        assert out_of_bounds.status_code == 400

        tiny_crop = client.post(
            "/api/analyze",
            data={
                "food-image": (make_upload(), "p.png", "image/png"),
                "boxes": json.dumps([{"x": 0.1, "y": 0.1, "width": 0.01, "height": 0.01}]),
            },
            content_type="multipart/form-data",
        )
        assert tiny_crop.status_code == 400

        unconfirmed = client.post(
            "/api/thali/calculate",
            json={
                "items": [
                    {"region_id": 1, "food_name": "idli", "grams": 100, "confirmed": False}
                ]
            },
        )
        assert unconfirmed.status_code == 400

        partial_resp = client.post(
            "/api/thali/calculate",
            json={
                "items": [
                    {"region_id": 1, "food_name": "idli", "grams": 100, "confirmed": True},
                    {"region_id": 2, "food_name": "jalebi", "grams": 50, "confirmed": True},
                ]
            },
        )

    assert partial_resp.status_code == 200
    partial_payload = partial_resp.get_json()
    assert partial_payload["calculated_count"] == 1
    assert partial_payload["unavailable_count"] == 1
    assert partial_payload["partial"] is True
    assert partial_payload["items"][0]["status"] == "calculated"
    assert partial_payload["items"][1]["status"] == "unavailable"
    assert "not available" in partial_payload["items"][1]["error"].lower()
    assert partial_payload["totals"]["grams"] == 100.0


def test_evaluate_predictions_top1_top3_and_failing_dishes():
    records = [
        {
            "expected_label": "dal_makhani",
            "predictions": [
                {"name": "dal makhani", "confidence": 0.8},
                {"name": "rajma", "confidence": 0.1},
                {"name": "chana", "confidence": 0.05},
            ],
            "latency_seconds": 0.2,
        },
        {
            "expected_label": "kadai_paneer",
            "predictions": [
                {"name": "butter_chicken", "confidence": 0.45},
                {"name": "kadai paneer", "confidence": 0.30},
                {"name": "paneer_butter_masala", "confidence": 0.15},
            ],
            "latency_seconds": 0.3,
        },
        {
            "expected_label": "idli",
            "predictions": [
                {"name": "dhokla", "confidence": 0.25},
                {"name": "samosa", "confidence": 0.20},
                {"name": "pakode", "confidence": 0.15},
            ],
            "latency_seconds": 0.4,
        },
    ]

    summary = evaluate_predictions(records, confidence_threshold=0.35)

    assert summary["total_items"] == 3
    assert summary["top1_correct"] == 1
    assert summary["top3_correct"] == 2
    assert summary["top1_accuracy"] == 0.3333
    assert summary["top3_accuracy"] == 0.6667
    assert summary["low_confidence_count"] == 1
    assert summary["per_dish"]["kadai paneer"]["top1_accuracy"] == 0.0
    assert summary["per_dish"]["kadai paneer"]["top3_accuracy"] == 1.0
    assert [d["dish"] for d in summary["failing_dishes"]] == ["idli", "kadai paneer"]


def test_run_manifest_evaluation_handles_boxed_thali_manifest(tmp_path):
    img_path = tmp_path / "plate.jpg"
    Image.new("RGB", (400, 300), color="ivory").save(img_path, format="JPEG")

    manifest_path = tmp_path / "thali_manifest.json"
    manifest_path.write_text(
        json.dumps(
            [
                {
                    "path": str(img_path),
                    "category": "thali",
                    "regions": [
                        {
                            "box": {"x": 0.05, "y": 0.1, "width": 0.4, "height": 0.4},
                            "label": "chapati",
                        },
                        {
                            "box": {"x": 0.55, "y": 0.1, "width": 0.4, "height": 0.4},
                            "label": "dal_makhani",
                        },
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )

    class FakeService:
        def __init__(self):
            self.calls = 0

        def recognize(self, _stream):
            self.calls += 1
            if self.calls == 1:
                return {"items": [{"name": "chapati", "confidence": 0.9}]}
            return {
                "items": [
                    {"name": "rajma", "confidence": 0.5},
                    {"name": "dal_makhani", "confidence": 0.3},
                ]
            }

    report = run_manifest_evaluation(
        manifest_path=manifest_path,
        model_id="fake-model",
        service=FakeService(),
    )

    assert report["total_items"] == 2
    assert report["top1_accuracy"] == 0.5
    assert report["top3_accuracy"] == 1.0
    assert report["per_dish"]["chapati"]["top1_accuracy"] == 1.0
    assert report["per_dish"]["dal makhani"]["top3_accuracy"] == 1.0


def test_recognition_failure_returns_unavailable_safely(tmp_path, monkeypatch):
    app = create_app({"TESTING": True, "TEMP_FOLDER": str(tmp_path / "tmp")})
    plate = Image.new("RGB", (200, 200), color="gray")

    def make_upload():
        buf = BytesIO()
        plate.save(buf, format="PNG")
        buf.seek(0)
        return buf

    def fail_unavailable(*_args, **_kwargs):
        raise RecognitionUnavailableError("offline")

    monkeypatch.setattr(main_routes, "recognize_image", fail_unavailable)
    with app.test_client() as client:
        single_resp = client.post(
            "/api/analyze",
            data={"food-image": (make_upload(), "s.png", "image/png")},
            content_type="multipart/form-data",
        )
        assert single_resp.status_code == 200
        assert single_resp.get_json()["recognition"]["status"] == "unavailable"

    def fail_output(*_args, **_kwargs):
        raise RecognitionOutputError("bad logits")

    monkeypatch.setattr(main_routes, "recognize_image", fail_output)
    with app.test_client() as client:
        multi_resp = client.post(
            "/api/analyze",
            data={
                "food-image": (make_upload(), "m.png", "image/png"),
                "boxes": json.dumps([
                    {"x": 0.05, "y": 0.05, "width": 0.4, "height": 0.4},
                    {"x": 0.5, "y": 0.5, "width": 0.4, "height": 0.4},
                ]),
            },
            content_type="multipart/form-data",
        )
        assert multi_resp.status_code == 200
        regions = multi_resp.get_json()["regions"]
        assert len(regions) == 2
        assert all(r["recognition"]["status"] == "unavailable" for r in regions)


def test_thali_rejects_duplicate_region_ids_and_all_unavailable_returns_404():
    app = create_app({"TESTING": True})

    with app.test_client() as client:
        dup_resp = client.post(
            "/api/thali/calculate",
            json={
                "items": [
                    {"region_id": 1, "food_name": "idli", "grams": 100, "confirmed": True},
                    {"region_id": 1, "food_name": "dal", "grams": 100, "confirmed": True},
                ]
            },
        )
        assert dup_resp.status_code == 400
        assert "duplicate" in dup_resp.get_json()["error"].lower()

        none_resp = client.post(
            "/api/thali/calculate",
            json={
                "items": [
                    {"region_id": 1, "food_name": "jalebi", "grams": 50, "confirmed": True},
                    {"region_id": 2, "food_name": "momos", "grams": 80, "confirmed": True},
                ]
            },
        )
        assert none_resp.status_code == 404
        assert "not available" in none_resp.get_json()["error"].lower()


def test_get_recognition_service_updates_on_config_change_and_empty_eval():
    svc1 = get_recognition_service("model-a", 0.35)
    svc2 = get_recognition_service("model-a", 0.35)
    svc3 = get_recognition_service("model-b", 0.5)

    assert svc1 is svc2
    assert svc3 is not svc1
    assert svc3.model_id == "model-b"
    assert svc3.confidence_threshold == 0.5

    empty = evaluate_predictions([])
    assert empty["total_items"] == 0
    assert empty["top1_accuracy"] == 0.0
    assert empty["failing_dishes"] == []


def test_analyze_attaches_estimated_grams_and_nutrition(tmp_path, monkeypatch):
    app = create_app({"TESTING": True, "TEMP_FOLDER": str(tmp_path / "tmp")})
    img_buf = BytesIO()
    Image.new("RGB", (200, 200), color="white").save(img_buf, format="PNG")
    img_buf.seek(0)

    monkeypatch.setattr(
        main_routes,
        "recognize_image",
        lambda *_args, **_kwargs: {
            "items": [
                {
                    "name": "boiled rice",
                    "category": "recognized_food",
                    "confidence": 0.91,
                    "low_confidence": False,
                }
            ],
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": "cpu",
        },
    )

    with app.test_client() as client:
        resp = client.post(
            "/api/analyze",
            data={"food-image": (img_buf, "rice.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert resp.status_code == 200
    payload = resp.get_json()
    est = payload["estimate"]
    assert est["status"] == "estimated"
    assert est["is_estimate"] is True
    assert est["portion_source"] == "reference_serving_estimate"
    assert est["grams"] == 300.0
    assert est["food"]["id"] == "boiled_rice_indb"
    assert est["nutrients"]["calories_kcal"] > 0


def test_siglip_zero_shot_recognize_branch():
    from app.services.recognition import SIGLIP_CANDIDATES

    class FakeSiglipProcessor:
        def __call__(self, images, return_tensors):
            return {"pixel_values": torch.zeros((1, 3, 224, 224))}

    class FakeSiglipModel:
        logit_scale = torch.tensor(0.0)
        logit_bias = torch.tensor(0.0)

        def get_image_features(self, **_inputs):
            v = torch.zeros((1, 4))
            v[0, 1] = 1.0
            return v

    svc = RecognitionService(model_id="google/siglip2-base-patch16-224", confidence_threshold=0.05)
    svc._processor = FakeSiglipProcessor()
    svc._model = FakeSiglipModel()
    svc._device = torch.device("cpu")
    svc._is_zero_shot = True
    text_emb = torch.zeros((len(SIGLIP_CANDIDATES), 4))
    text_emb[:, 0] = 1.0
    # Boost index 1 ("boiled rice")
    text_emb[1, 0] = 0.0
    text_emb[1, 1] = 1.0
    svc._text_embeddings = text_emb

    buf = BytesIO()
    Image.new("RGB", (64, 64), color="white").save(buf, format="PNG")
    buf.seek(0)

    res = svc.recognize(buf)
    assert res["items"][0]["name"] == "boiled rice"
    assert len(res["items"]) == 3


def test_security_headers_and_local_files_only_config(tmp_path, monkeypatch):
    app = create_app({
        "TESTING": True,
        "TEMP_FOLDER": str(tmp_path / "tmp"),
        "RECOGNITION_LOCAL_FILES_ONLY": True,
    })
    assert isinstance(app.config["SECRET_KEY"], (str, bytes))
    assert app.config["SECRET_KEY"] != "development-only-secret"

    captured = {}

    def fake_recognize(upload, **kwargs):
        captured["local_files_only"] = kwargs.get("local_files_only")
        return {
            "items": [],
            "status": "uncertain",
            "message": "No model output.",
            "device": "cpu",
        }

    monkeypatch.setattr(main_routes, "recognize_image", fake_recognize)

    img_buf = BytesIO()
    Image.new("RGB", (64, 64), color="green").save(img_buf, format="PNG")
    img_buf.seek(0)

    with app.test_client() as client:
        health_resp = client.get("/health")
        assert health_resp.headers["X-Content-Type-Options"] == "nosniff"
        assert health_resp.headers["X-Frame-Options"] == "SAMEORIGIN"
        assert health_resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

        analyze_resp = client.post(
            "/api/analyze",
            data={"food-image": (img_buf, "test.png", "image/png")},
            content_type="multipart/form-data",
        )
        assert analyze_resp.status_code == 200
        assert captured["local_files_only"] is True
