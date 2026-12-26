import threading

import torch
from PIL import Image, ImageOps, UnidentifiedImageError
from transformers import (
    AutoConfig,
    AutoImageProcessor,
    AutoModel,
    AutoModelForImageClassification,
    AutoProcessor,
)


SIGLIP_CANDIDATES = [
    ("chapati", "a photo of Indian food chapati or roti flatbread"),
    ("boiled rice", "a photo of Indian food plain white steamed boiled rice"),
    ("mixed dal", "a photo of Indian food yellow cooked lentil dal in a bowl"),
    ("sambar", "a photo of Indian food sambar lentil vegetable stew"),
    ("rasam", "a photo of Indian food thin watery South Indian rasam soup"),
    ("curd", "a photo of Indian food plain white yogurt curd dahi in a bowl"),
    ("raita", "a photo of Indian food cucumber yogurt raita in a bowl"),
    ("paneer curry", "a photo of Indian food paneer cottage cheese curry"),
    ("chana", "a photo of Indian food chickpea chana masala curry"),
    ("rajma", "a photo of Indian food red kidney bean rajma curry"),
    ("aloo sabzi", "a photo of Indian food potato aloo sabzi curry"),
    ("bhindi", "a photo of Indian food cooked green okra bhindi sabzi"),
    ("mixed veg", "a photo of Indian food mixed vegetable sabzi"),
    ("poha", "a photo of Indian food yellow flattened rice poha"),
    ("idli", "a photo of Indian food steamed white idli"),
    ("plain dosa", "a photo of Indian food crispy plain dosa crepe"),
    ("masala dosa", "a photo of Indian food folded masala dosa crepe"),
    ("papad", "a photo of Indian food crispy papadum papad"),
    ("mango pickle", "a photo of Indian food spicy mango pickle achar"),
    ("salad", "a photo of Indian food fresh sliced vegetable salad"),
    ("gulab jamun", "a photo of Indian food sweet brown gulab jamun balls"),
    ("butter naan", "a photo of Indian food butter naan flatbread"),
    ("chai", "a photo of Indian food masala chai tea in a cup"),
    ("dal makhani", "a photo of Indian food creamy black lentil dal makhani"),
    ("dhokla", "a photo of Indian food yellow steamed spongy dhokla"),
    ("fried rice", "a photo of Indian food vegetable fried rice"),
    ("kulfi", "a photo of Indian food kulfi ice cream"),
    ("pakode", "a photo of Indian food fried pakora fritters"),
    ("pav bhaji", "a photo of Indian food pav bhaji curry with bread bun"),
    ("samosa", "a photo of Indian food triangular fried samosa"),
    ("pizza", "a photo of Indian food cheese pizza"),
    ("burger", "a photo of Indian food burger sandwich"),
    ("potato", "a photo of raw potato"),
    ("tomato", "a photo of raw tomato"),
    ("onion", "a photo of raw onion"),
    ("carrot", "a photo of raw carrot"),
    ("cabbage", "a photo of raw cabbage"),
    ("cauliflower", "a photo of raw cauliflower"),
    ("cucumber", "a photo of raw cucumber"),
    ("capsicum", "a photo of raw capsicum"),
]


class RecognitionUnavailableError(RuntimeError):
    pass


class RecognitionOutputError(RuntimeError):
    pass


class RecognitionService:
    def __init__(self, model_id, confidence_threshold=0.35, local_files_only=False):
        self.model_id = model_id
        self.confidence_threshold = confidence_threshold
        self.local_files_only = local_files_only
        self._processor = None
        self._model = None
        self._device = None
        self._is_zero_shot = False
        self._text_embeddings = None
        self._lock = threading.Lock()

    def _load(self):
        if self._processor is not None and self._model is not None:
            return

        with self._lock:
            if self._processor is not None and self._model is not None:
                return

            try:
                config = AutoConfig.from_pretrained(
                    self.model_id,
                    local_files_only=self.local_files_only,
                )
                self._device = torch.device(
                    "cuda" if torch.cuda.is_available() else "cpu"
                )
                if getattr(config, "model_type", None) == "siglip":
                    processor = AutoProcessor.from_pretrained(
                        self.model_id,
                        local_files_only=self.local_files_only,
                    )
                    model = AutoModel.from_pretrained(
                        self.model_id,
                        local_files_only=self.local_files_only,
                    ).to(self._device).eval()
                    prompts = [prompt for _, prompt in SIGLIP_CANDIDATES]
                    text_inputs = processor(
                        text=prompts,
                        padding="max_length",
                        return_tensors="pt",
                    )
                    text_inputs = {
                        name: value.to(self._device)
                        for name, value in text_inputs.items()
                    }
                    with torch.inference_mode():
                        tout = model.get_text_features(**text_inputs)
                        temb = tout.pooler_output if hasattr(tout, "pooler_output") else tout
                        temb = temb / temb.norm(dim=-1, keepdim=True)
                    self._is_zero_shot = True
                    self._text_embeddings = temb
                    self._processor = processor
                    self._model = model
                else:
                    self._processor = AutoImageProcessor.from_pretrained(
                        self.model_id,
                        local_files_only=self.local_files_only,
                    )
                    model = AutoModelForImageClassification.from_pretrained(
                        self.model_id,
                        local_files_only=self.local_files_only,
                    )
                    self._is_zero_shot = False
                    self._text_embeddings = None
                    self._model = model.to(self._device).eval()
            except Exception as exc:
                self._processor = None
                self._model = None
                self._is_zero_shot = False
                self._text_embeddings = None
                raise RecognitionUnavailableError(
                    "The recognition model could not be loaded."
                ) from exc

    def recognize(self, upload):
        self._load()

        try:
            upload.seek(0)
            with Image.open(upload) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")

            inputs = self._processor(images=image, return_tensors="pt")
            inputs = {
                name: value.to(self._device) for name, value in inputs.items()
            }

            with torch.inference_mode():
                if self._is_zero_shot:
                    iout = self._model.get_image_features(**inputs)
                    iemb = iout.pooler_output if hasattr(iout, "pooler_output") else iout
                    iemb = iemb / iemb.norm(dim=-1, keepdim=True)
                    logits = (
                        (iemb @ self._text_embeddings.T)
                        * self._model.logit_scale.exp()
                        + self._model.logit_bias
                    )[0]
                else:
                    logits = self._model(**inputs).logits[0]

            probabilities = torch.softmax(logits, dim=-1)
            top_k = torch.topk(probabilities, k=min(3, probabilities.numel()))
        except (UnidentifiedImageError, OSError, RuntimeError) as exc:
            raise RecognitionOutputError(
                "The recognition model could not process the image."
            ) from exc

        items = []
        for confidence_tensor, index_tensor in zip(
            top_k.values.tolist(), top_k.indices.tolist()
        ):
            confidence = float(confidence_tensor)
            if self._is_zero_shot:
                label = SIGLIP_CANDIDATES[int(index_tensor)][0]
            else:
                label = self._model.config.id2label.get(
                    int(index_tensor),
                    str(index_tensor),
                )

            if not isinstance(label, str) or not 0.0 <= confidence <= 1.0:
                raise RecognitionOutputError(
                    "The recognition model returned an invalid result."
                )

            rounded_confidence = round(confidence, 6)
            items.append(
                {
                    "name": label,
                    "category": "recognized_food",
                    "confidence": rounded_confidence,
                    "low_confidence": rounded_confidence < self.confidence_threshold,
                }
            )

        if not items:
            return {
                "items": [],
                "status": "uncertain",
                "message": "The food could not be identified reliably.",
                "device": str(self._device),
            }

        if items[0]["confidence"] < self.confidence_threshold:
            return {
                "items": items,
                "status": "uncertain",
                "message": "Low confidence suggestions. Verify carefully or enter the food name manually.",
                "device": str(self._device),
            }

        return {
            "items": items,
            "status": "recognized",
            "message": "Recognition is a suggestion and must be confirmed by the user.",
            "device": str(self._device),
        }


recognition_service = None
_service_lock = threading.Lock()


def get_recognition_service(model_id, confidence_threshold, local_files_only=False):
    global recognition_service
    with _service_lock:
        if (
            recognition_service is None
            or recognition_service.model_id != model_id
            or recognition_service.confidence_threshold != confidence_threshold
            or recognition_service.local_files_only != local_files_only
        ):
            recognition_service = RecognitionService(
                model_id=model_id,
                confidence_threshold=confidence_threshold,
                local_files_only=local_files_only,
            )
        return recognition_service


def recognize_image(upload, model_id, confidence_threshold, local_files_only=False):
    service = get_recognition_service(
        model_id,
        confidence_threshold,
        local_files_only=local_files_only,
    )
    return service.recognize(upload)
