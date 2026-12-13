"""Flask application entry point."""

import logging

from flask import Flask
from flask_cors import CORS

try:
    from dotenv import load_dotenv
except ImportError:  # Keep app importable before optional local environment setup.
    load_dotenv = lambda: None

load_dotenv()

from config import FLASK_DEBUG, FLASK_HOST, FLASK_PORT, OLLAMA_DEBUG_LOGS  # noqa: E402
from routes.chat_routes import chat_blueprint  # noqa: E402
from routes.auth_routes import auth_blueprint  # noqa: E402
from routes.health_routes import health_blueprint  # noqa: E402
from routes.order_routes import order_blueprint  # noqa: E402
from routes.review_routes import review_blueprint  # noqa: E402
from routes.notification_routes import notification_blueprint  # noqa: E402
from utils.logger import configure_logging  # noqa: E402


def create_app():
    app = Flask(__name__)
    # Guided symptom prompts are deterministic; generating an extra LLM intro
    # for every turn adds a full model round trip without changing the flow.
    app.config["ENABLE_DYNAMIC_PHRASING"] = False
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    CORS(app)
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(chat_blueprint)
    app.register_blueprint(health_blueprint)
    app.register_blueprint(order_blueprint)
    app.register_blueprint(review_blueprint)
    app.register_blueprint(notification_blueprint)
    configure_logging(
        logging.DEBUG if FLASK_DEBUG and OLLAMA_DEBUG_LOGS else logging.INFO
    )
    return app


app = create_app()


if __name__ == "__main__":
    print(f"Backend API running at http://{FLASK_HOST}:{FLASK_PORT}")
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
