import json
from pathlib import Path


class NutritionDataError(ValueError):
    pass


class NutritionRepository:
    def __init__(self, data_path):
        self.data_path = Path(data_path)
        self.version = None
        self.source = None
        self.entries = {}
        self.aliases = {}
        self.model_label_mappings = {}
        self.model_labels = {}
        self.reload()

    def reload(self):
        with self.data_path.open("r", encoding="utf-8") as source_file:
            document = json.load(source_file)

        self.version = document["version"]
        self.source = document["source"]

        entries = {}
        aliases = {}
        for entry in document["foods"]:
            food_id = entry["id"]
            if food_id in entries:
                raise NutritionDataError(f"Duplicate nutrition food id: {food_id}")

            entries[food_id] = entry
            for name in [entry["name"], *entry.get("aliases", [])]:
                normalized = self.normalize_name(name)
                if normalized in aliases:
                    raise NutritionDataError(
                        f"Duplicate nutrition name: {normalized}"
                    )
                aliases[normalized] = food_id

        model_label_mappings = {}
        model_labels = {}
        for model_id, mapping in document.get("model_label_mappings", {}).items():
            if not isinstance(mapping, dict):
                raise NutritionDataError(
                    f"Invalid model label mapping for {model_id}"
                )
            normalized_map = {}
            for raw_label, target_id in mapping.items():
                norm_label = self.normalize_name(raw_label)
                if target_id is not None and target_id not in entries:
                    raise NutritionDataError(
                        f"Model label '{raw_label}' references unknown food id: {target_id}"
                    )
                normalized_map[norm_label] = target_id
                if norm_label not in model_labels:
                    model_labels[norm_label] = target_id
            model_label_mappings[model_id] = normalized_map

        self.entries = entries
        self.aliases = aliases
        self.model_label_mappings = model_label_mappings
        self.model_labels = model_labels

    @staticmethod
    def normalize_name(value):
        return " ".join(str(value).strip().lower().split())

    def get_model_label_mapping(self, model_id):
        return dict(self.model_label_mappings.get(model_id, {}))

    def resolve(self, food_name, model_id=None):
        normalized = self.normalize_name(food_name)
        model_map = (
            self.model_label_mappings.get(model_id, {})
            if model_id
            else self.model_labels
        )
        if normalized in model_map:
            food_id = model_map[normalized]
            if food_id is None:
                raise NutritionDataError(
                    f"Nutrition data is not available for '{food_name}' (unavailable in verified catalog)."
                )
            return self.entries[food_id]

        food_id = self.aliases.get(normalized)
        if food_id is None:
            spaced = self.normalize_name(str(food_name).replace("_", " "))
            food_id = self.aliases.get(spaced)
        if food_id is None:
            raise NutritionDataError(
                f"Nutrition data is not available for '{food_name}' (unavailable in verified catalog)."
            )
        return self.entries[food_id]


def calculate_nutrients(entry, grams):
    if not isinstance(grams, (int, float)):
        raise NutritionDataError("Weight must be numeric.")
    if grams <= 0:
        raise NutritionDataError("Weight must be greater than zero.")
    if grams > 5000:
        raise NutritionDataError("Weight exceeds the supported maximum.")

    nutrients = entry.get("nutrients_per_100g")
    if not isinstance(nutrients, dict) or not nutrients:
        raise NutritionDataError("The selected food has no nutrient values.")

    factor = float(grams) / 100.0
    result = {}
    for nutrient_name, value in nutrients.items():
        if not isinstance(value, (int, float)) or value < 0:
            raise NutritionDataError(
                f"Invalid nutrition value for {nutrient_name}."
            )
        result[nutrient_name] = round(float(value) * factor, 6)

    return result
