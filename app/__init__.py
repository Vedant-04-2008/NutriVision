import os
from pathlib import Path

from flask import Flask
from werkzeug.exceptions import RequestEntityTooLarge


def create_app(test_config=None):
    app = Flask(__name__)

    default_hf_home = Path(r"D:\NutriVision_Data\cache\hf")
    if "HF_HOME" not in os.environ and default_hf_home.exists():
        os.environ["HF_HOME"] = str(default_hf_home)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or os.urandom(24),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        TEMP_FOLDER=str(Path(app.instance_path) / "tmp"),
        MAX_IMAGE_DIMENSION=12000,
        MAX_IMAGE_PIXELS=50_000_000,
        PREPROCESS_MAX_SIDE=1024,
        NUTRITION_DATA_PATH=str(
            Path(app.root_path).parent / "data" / "foods.json"
        ),
        RECOGNITION_MODEL_ID=os.environ.get(
            "RECOGNITION_MODEL_ID",
            "google/siglip2-base-patch16-224",
        ),
        RECOGNITION_CONFIDENCE_THRESHOLD=float(
            os.environ.get("RECOGNITION_CONFIDENCE_THRESHOLD", "0.35")
        ),
        RECOGNITION_LOCAL_FILES_ONLY=os.environ.get(
            "RECOGNITION_LOCAL_FILES_ONLY", "0"
        )
        == "1",
    )

    if test_config:
        app.config.update(test_config)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def handle_request_too_large(_error):
        from flask import jsonify

        return jsonify(error="The upload exceeds the 10 MB limit."), 413

    from app.routes.main import bp as main_bp

    app.register_blueprint(main_bp)

    return app

