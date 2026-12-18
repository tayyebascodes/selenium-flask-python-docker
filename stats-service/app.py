"""Todo Stats Microservice.

Communicates with the backend Todo API service over HTTP to compute real-time
task completion analytics and exposes Prometheus metrics at /metrics.
"""

import os
from typing import Any, Dict, Optional, Tuple
import requests
from flask import Flask, jsonify
from flask_cors import CORS
from prometheus_client import CollectorRegistry
from prometheus_flask_exporter import PrometheusMetrics

__version__ = "1.0.0"


def create_app(config: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the stats microservice Flask application."""
    app = Flask(__name__)
    CORS(app)

    app.config.setdefault("BACKEND_URL", os.getenv("BACKEND_URL", "http://backend:5000"))
    app.config.setdefault("APP_VERSION", os.getenv("APP_VERSION", __version__))
    app.config.setdefault("REQUEST_TIMEOUT", float(os.getenv("REQUEST_TIMEOUT", "5")))

    if config:
        app.config.update(config)

    @app.route("/live", methods=["GET"])
    def liveness() -> Tuple[Any, int]:
        return jsonify({
            "status": "alive",
            "service": "stats-service",
            "version": app.config["APP_VERSION"],
        }), 200

    @app.route("/health", methods=["GET"])
    def health() -> Tuple[Any, int]:
        backend_url = app.config["BACKEND_URL"].rstrip("/")
        try:
            resp = requests.get(f"{backend_url}/health", timeout=app.config["REQUEST_TIMEOUT"])
            if resp.status_code == 200:
                return jsonify({
                    "status": "healthy",
                    "service": "stats-service",
                    "version": app.config["APP_VERSION"],
                    "backend": "connected",
                }), 200
            return jsonify({
                "status": "degraded",
                "service": "stats-service",
                "backend": f"status_{resp.status_code}",
            }), 503
        except Exception as exc:
            return jsonify({
                "status": "unhealthy",
                "service": "stats-service",
                "backend": "unreachable",
                "error": str(exc),
            }), 503

    @app.route("/api/stats", methods=["GET"])
    def get_stats() -> Tuple[Any, int]:
        backend_url = app.config["BACKEND_URL"].rstrip("/")
        try:
            resp = requests.get(f"{backend_url}/api/todos", timeout=app.config["REQUEST_TIMEOUT"])
            resp.raise_for_status()
            todos = resp.json()
            total = len(todos)
            completed = sum(1 for item in todos if item.get("completed"))
            pending = total - completed
            completion_rate = round((completed / total) * 100, 1) if total > 0 else 0.0
            return jsonify({
                "service": "stats-service",
                "version": app.config["APP_VERSION"],
                "total": total,
                "completed": completed,
                "pending": pending,
                "completion_rate": completion_rate,
            }), 200
        except Exception as exc:
            return jsonify({
                "error": "Failed to fetch todos from backend service",
                "details": str(exc),
            }), 502

    if app.config.get("TESTING"):
        PrometheusMetrics(app, registry=CollectorRegistry(), group_by="endpoint")
    else:
        PrometheusMetrics(app, group_by="endpoint")

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5001)
