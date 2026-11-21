from flask import Flask, jsonify

app = Flask(__name__)

PERFUMES = [
    {"id": 1, "name": "Aurya Noir", "family": "oriental"},
    {"id": 2, "name": "Aurya Lumine", "family": "floral"},
]

@app.route("/health")
def health():
    return jsonify({"status": "ok"})

@app.route("/perfumes")
def list_perfumes():
    return jsonify(PERFUMES)

@app.route("/perfumes/<int:perfume_id>")
def get_perfume(perfume_id):
    perfume = next((p for p in PERFUMES if p["id"] == perfume_id), None)
    if perfume is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(perfume)

if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)
