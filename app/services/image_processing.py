import json
import math
import os
import tempfile
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_THALI_BOXES = 20
MIN_CROP_SIDE = 16


class ImageValidationError(ValueError):
    pass


class ImageProcessingError(RuntimeError):
    pass


def validate_and_preprocess(
    upload,
    temp_folder,
    max_dimension=12000,
    max_side=1024,
    max_pixels=50_000_000,
    return_bytes=False,
):
    if upload is None or upload.filename == "":
        raise ImageValidationError("An image file is required.")

    if upload.mimetype not in ALLOWED_MIME_TYPES:
        raise ImageValidationError("Unsupported image type.")

    temp_path = Path(temp_folder)
    temp_path.mkdir(parents=True, exist_ok=True)

    fd, source_name = tempfile.mkstemp(prefix="nutrivision-", dir=str(temp_path))
    source_path = Path(source_name)
    output_path = None

    try:
        with os.fdopen(fd, "wb") as destination:
            upload.save(destination)

        if source_path.stat().st_size == 0:
            raise ImageValidationError("The uploaded image is empty.")

        if source_path.stat().st_size > 10 * 1024 * 1024:
            raise ImageValidationError("The image exceeds the 10 MB limit.")

        try:
            with Image.open(source_path) as image:
                image.verify()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
            raise ImageValidationError("The file is corrupt or is not a supported image.") from exc

        with Image.open(source_path) as image:
            image_format = image.format
            if image_format not in ALLOWED_FORMATS:
                raise ImageValidationError("Unsupported image type.")

            if image.width > max_dimension or image.height > max_dimension:
                raise ImageValidationError(
                    f"The image dimensions exceed {max_dimension} pixels."
                )

            if image.width * image.height > max_pixels:
                raise ImageValidationError(
                    f"The image exceeds the {max_pixels} pixel safety limit."
                )

            if image.width < 32 or image.height < 32:
                raise ImageValidationError("The image dimensions are too small.")

            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)

            output_path = temp_path / f"{uuid.uuid4().hex}.jpg"
            image.save(output_path, format="JPEG", quality=88, optimize=True)
            processed_bytes = output_path.read_bytes()

            metadata = {
                "format": "JPEG",
                "width": image.width,
                "height": image.height,
                "bytes": len(processed_bytes),
            }
            if return_bytes:
                return metadata, processed_bytes
            return metadata
    except ImageValidationError:
        raise
    except (OSError, ValueError) as exc:
        raise ImageProcessingError("The image could not be processed.") from exc
    finally:
        source_path.unlink(missing_ok=True)
        if output_path is not None:
            output_path.unlink(missing_ok=True)


def parse_and_validate_boxes(raw_boxes, max_boxes=MAX_THALI_BOXES):
    if raw_boxes is None:
        return []

    if isinstance(raw_boxes, str):
        stripped = raw_boxes.strip()
        if not stripped:
            return []
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ImageValidationError("Invalid bounding boxes payload.") from exc
    else:
        parsed = raw_boxes

    if not isinstance(parsed, list):
        raise ImageValidationError("Bounding boxes must be a JSON list.")

    if len(parsed) > max_boxes:
        raise ImageValidationError(
            f"At most {max_boxes} bounding boxes are supported per image."
        )

    validated = []
    for box in parsed:
        if not isinstance(box, dict):
            raise ImageValidationError("Each bounding box must be an object.")

        coords = {}
        for key in ("x", "y", "width", "height"):
            value = box.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ImageValidationError(
                    f"Bounding box '{key}' must be numeric."
                )
            num = float(value)
            if not math.isfinite(num):
                raise ImageValidationError(
                    f"Bounding box '{key}' must be finite."
                )
            coords[key] = num

        x = coords["x"]
        y = coords["y"]
        width = coords["width"]
        height = coords["height"]

        if x < 0.0 or x >= 1.0 or y < 0.0 or y >= 1.0:
            raise ImageValidationError(
                "Bounding box origin must be within [0, 1)."
            )
        if width <= 0.0 or height <= 0.0:
            raise ImageValidationError(
                "Bounding box width and height must be greater than zero."
            )
        if x + width > 1.0001 or y + height > 1.0001:
            raise ImageValidationError(
                "Bounding box extends outside image bounds."
            )

        validated.append(
            {
                "x": round(x, 6),
                "y": round(y, 6),
                "width": round(min(width, 1.0 - x), 6),
                "height": round(min(height, 1.0 - y), 6),
            }
        )

    return validated


def crop_image_regions(processed_bytes, boxes, min_crop_side=MIN_CROP_SIDE):
    regions = []
    with Image.open(BytesIO(processed_bytes)) as image:
        img_width, img_height = image.size
        for index, box in enumerate(boxes, start=1):
            left = max(0, int(round(box["x"] * img_width)))
            top = max(0, int(round(box["y"] * img_height)))
            right = min(img_width, int(round((box["x"] + box["width"]) * img_width)))
            bottom = min(
                img_height, int(round((box["y"] + box["height"]) * img_height))
            )

            crop_width = right - left
            crop_height = bottom - top
            if crop_width < min_crop_side or crop_height < min_crop_side:
                raise ImageValidationError(
                    f"Bounding box #{index} is too small (minimum {min_crop_side}x{min_crop_side} pixels)."
                )

            cropped = image.crop((left, top, right, bottom)).convert("RGB")
            stream = BytesIO()
            cropped.save(stream, format="JPEG", quality=90, optimize=True)
            stream.seek(0)
            regions.append(
                {
                    "region_id": index,
                    "box": box,
                    "crop": {"width": crop_width, "height": crop_height},
                    "stream": stream,
                }
            )

    return regions
