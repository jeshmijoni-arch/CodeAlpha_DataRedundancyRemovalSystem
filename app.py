"""REST API for the Data Redundancy Removal System (Flask)."""
import os
from flask import Flask, jsonify, request
from dedup import RedundancyFilter


def create_app(db_path=None):
    app = Flask(__name__)
    engine = RedundancyFilter(db_path or os.environ.get("DB_PATH", "records.db"))

    @app.get("/health")
    def health():
        return jsonify(status="ok", database=engine.db.kind)

    @app.get("/")
    def home():
        return jsonify(service="Data Redundancy Removal System", database=engine.db.kind, endpoints=[
            "POST /records", "POST /records/bulk", "GET /records", "GET /rejected", "GET /stats"])

    @app.post("/records")
    def add_one():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="JSON object required"), 400
        result = engine.submit(data)
        return jsonify(result), 201 if result["status"] == "unique" else 200

    @app.post("/records/bulk")
    def add_bulk():
        data = request.get_json(silent=True)
        if not isinstance(data, list) or len(data) > 5000:
            return jsonify(error="JSON list (max 5000) required"), 400
        results = [engine.submit(r) if isinstance(r, dict) else
                   {"status": "false_positive", "reason": "not an object"} for r in data]
        summary = {k: sum(1 for r in results if r["status"] == k)
                   for k in ("unique", "redundant", "false_positive")}
        return jsonify(summary=summary, results=results)

    @app.get("/records")
    def list_records():
        return jsonify(engine.all_records())

    @app.get("/rejected")
    def list_rejected():
        return jsonify(engine.rejected())

    @app.get("/stats")
    def stats():
        return jsonify(engine.stats())

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
