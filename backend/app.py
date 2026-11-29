import logging

from flask import Flask, jsonify
from flask_cors import CORS

from config import Config
from extensions import db, limiter


def create_app(config_object=Config):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = Flask(__name__)
    app.config.from_object(config_object)
    CORS(app, origins=[app.config["FRONTEND_URL"]])
    db.init_app(app)
    limiter.init_app(app)

    from routes import api_bp
    from routes.webhook import webhook_bp
    app.register_blueprint(api_bp)
    app.register_blueprint(webhook_bp)

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="Upload too large."), 413

    with app.app_context():
        import models  # noqa: F401
        db.create_all()  # MVP bootstrap; switch to Alembic migrations before schema changes
    return app


app = create_app()
