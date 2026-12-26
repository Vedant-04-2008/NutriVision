from app.services.nutrition import (
    NutritionDataError,
    NutritionRepository,
)


def prepare_confirmed_input(repository, food_name, grams, confirmed=False, model_id=None):
    if not confirmed:
        raise NutritionDataError(
            "You must confirm the food name and portion before calculation."
        )

    entry = repository.resolve(food_name, model_id=model_id)

    if not isinstance(grams, (int, float)):
        raise NutritionDataError("Confirmed weight must be numeric.")
    if grams <= 0 or grams > 5000:
        raise NutritionDataError(
            "Confirmed weight must be between 1 and 5000 grams."
        )

    return {
        "food": {
            "id": entry["id"],
            "name": entry["name"],
            "state": entry["state"],
        },
        "portion": {
            "source": "user_confirmed",
            "grams": float(grams),
        },
        "assumptions": {
            "hidden_ingredients": "unknown",
            "recipe_profile": "not_available",
            "cooking_preset": "not_applied",
        },
        "uncertainties": [
            "Hidden ingredients are unknown.",
            "Recipe variation is unknown.",
            "The estimate may not match a household or restaurant serving.",
        ],
    }


def prepare_confirmed_thali_items(repository, items, model_id=None, max_items=20):
    if not isinstance(items, list) or not items:
        raise NutritionDataError("At least one thali item is required.")
    if len(items) > max_items:
        raise NutritionDataError(
            f"At most {max_items} thali items are supported per calculation."
        )

    prepared = []
    seen_region_ids = set()
    for index, raw_item in enumerate(items, start=1):
        if not isinstance(raw_item, dict):
            raise NutritionDataError("Each thali item must be an object.")

        region_id = raw_item.get("region_id", index)
        if region_id in seen_region_ids:
            raise NutritionDataError(f"Duplicate region_id: {region_id}")
        seen_region_ids.add(region_id)
        food_name = raw_item.get("food_name")
        grams = raw_item.get("grams")
        confirmed = raw_item.get("confirmed") is True

        if not confirmed:
            raise NutritionDataError(
                f"You must confirm item #{region_id} before calculation."
            )
        if not isinstance(food_name, str) or not food_name.strip():
            raise NutritionDataError(
                f"A food name is required for item #{region_id}."
            )
        if isinstance(grams, bool):
            raise NutritionDataError(
                f"Confirmed weight for item #{region_id} must be numeric."
            )
        try:
            numeric_grams = float(grams)
        except (TypeError, ValueError) as exc:
            raise NutritionDataError(
                f"Confirmed weight for item #{region_id} must be numeric."
            ) from exc

        if numeric_grams <= 0 or numeric_grams > 5000:
            raise NutritionDataError(
                f"Confirmed weight for item #{region_id} must be between 1 and 5000 grams."
            )

        try:
            entry = repository.resolve(food_name, model_id=model_id)
            prepared.append(
                {
                    "region_id": region_id,
                    "status": "resolved",
                    "entry": entry,
                    "grams": numeric_grams,
                }
            )
        except NutritionDataError as exc:
            prepared.append(
                {
                    "region_id": region_id,
                    "status": "unavailable",
                    "food_name": food_name.strip(),
                    "grams": numeric_grams,
                    "error": str(exc),
                }
            )

    return prepared
