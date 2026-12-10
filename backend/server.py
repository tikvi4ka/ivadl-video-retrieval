"""
Flask backend server for the Content-Based Video Retrieval System.

Run with: python server.py
Server listens on http://127.0.0.1:5000 by default.
"""

import os
import json
import traceback
from pathlib import Path
from dotenv import load_dotenv
PROJECT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_DIR / ".env", override=True)

os.environ.setdefault("HF_HOME", os.path.expanduser("~/.cache/huggingface"))

from flask import Flask, jsonify, request, send_file, abort
from flask_cors import CORS

from .search import visual_search, text_search
from .vqa import suggest_answer
from .dres import dres_client


app = Flask(__name__)
CORS(app)

_dres_token = None
_active_eval_id = None


def ensure_dres_token():
    """Login to DRES once and cache the session token."""
    global _dres_token
    if _dres_token is None:
        _dres_token = dres_client.login()
    return _dres_token


def find_active_task(preferred_eval_id=None):
    """
    If preferred_eval_id is given, check ONLY that eval.
    Otherwise scan all evals and return the first with a live task.
    """
    global _active_eval_id
    token = ensure_dres_token()

    if preferred_eval_id:
        try:
            task = dres_client.get_current_task(token, preferred_eval_id)
            if task and task.get("type") not in (None, "NONE"):
                _active_eval_id = preferred_eval_id
                task["eval_id"] = preferred_eval_id
                return preferred_eval_id, task
        except Exception:
            pass
        return None, {"type": "NONE"}

    evals = dres_client.list_evaluations(token)
    for ev in evals:
        eid = ev["id"]
        try:
            task = dres_client.get_current_task(token, eid)
        except Exception:
            continue
        if task and task.get("type") not in (None, "NONE"):
            _active_eval_id = eid
            task["eval_id"] = eid
            task["eval_name"] = ev.get("name", "")
            return eid, task
    return None, {"type": "NONE"}

FPS_DATA_PATH = PROJECT_DIR / os.getenv("FPS_DATA_PATH", "fps_data.json")
FPS_DATA = (
    json.loads(FPS_DATA_PATH.read_text(encoding="utf-8"))
    if FPS_DATA_PATH.is_file()
    else {}
)

SCENES_DIR = PROJECT_DIR / os.getenv("SCENES_DIR", "Scenes")


def _resolve_within(base_dir: Path, *parts: str) -> Path | None:
    base = base_dir.resolve()
    target = base.joinpath(*parts).resolve()
    return target if target.is_relative_to(base) else None

def get_shot_times(video_id, shot_id, fps):
    scene_file = SCENES_DIR / f"{video_id}.mp4.scenes.txt"
    if not scene_file.exists():
        return 0, 0
    with open(scene_file) as f:
        lines = [l.strip() for l in f if l.strip()]
    idx = shot_id - 1
    if idx < 0 or idx >= len(lines):
        return 0, 0
    parts = lines[idx].split()
    if len(parts) != 2:
        return 0, 0
    start_ms = int(int(parts[0]) / fps * 1000)
    end_ms = int(int(parts[1]) / fps * 1000)
    return start_ms, end_ms

@app.route("/api/task", methods=["GET"])
def get_task():
    try:
        preferred = request.args.get("eval_id")
        eid, task_info = find_active_task(preferred)

        question = (
            task_info.get("question")
            or task_info.get("description")
            or task_info.get("name")
            or ""
        )
        task_info["question"] = question
        return jsonify(task_info)
    except Exception:
        traceback.print_exc()
        return jsonify({"type": "NONE"}), 200

@app.route("/api/vqa_suggest", methods=["POST"])
def api_vqa_suggest():
    data = request.get_json(force=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Missing 'question'"}), 400

    try:
        result = suggest_answer(question)
        return jsonify(result)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/search", methods=["POST"])
def api_search():
    data = request.get_json(force=True) or {}
    query = data.get("query", "").strip()

    if not query:
        return jsonify({"error": "Missing 'query' parameter"}), 400

    limit = int(data.get("limit", 10))

    def enrich(results):
        for r in results:
            fps = FPS_DATA.get(r["video_id"], 25)
            r["fps"] = fps
            r["start_ms"], r["end_ms"] = get_shot_times(r["video_id"], r["shot_id"], fps)
        return results

    try:
        visual_results = enrich(visual_search(query, limit=limit))
        text_results = enrich(text_search(query, limit=limit))
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

    return jsonify({
        "query": query,
        "results": visual_results,
        "visual": visual_results,
        "text": text_results,
    })

VIDEO_DIR = PROJECT_DIR / os.getenv("VIDEO_DIR", "V3C1_200")
@app.route("/stream_video")
def stream_video():
    """ Show the video in the video display field of the GUI """
    video_id = request.args.get("video_id")
    if not video_id:
        abort(400, description="Missing video_id parameter")

    video_path = _resolve_within(VIDEO_DIR, f"{video_id}.mp4")
    if video_path is None:
        abort(400, description="Invalid video_id parameter")
    if not video_path.is_file():
        abort(404, description="Video file not found locally")

    return send_file(str(video_path), mimetype="video/mp4")

FRAMES_DIR = PROJECT_DIR / os.getenv("FRAMES_DIR", "extracted_frames")

@app.route("/frame")
def serve_frame():
    """ Show a frame of the 10 results in the video scroll part of the GUI """
    video_id = request.args.get("video_id")
    shot_id = request.args.get("shot_id")
    frame_number = request.args.get("frame_number")

    if not video_id or not shot_id or not frame_number or shot_id == "null" or frame_number == "null":
        abort(400, description="Invalid or missing parameters")
    try:
        path = _resolve_within(
            FRAMES_DIR, video_id, f"shot_{int(shot_id):03d}_f{int(frame_number):04d}.jpg"
        )
        if path is None:
            abort(400, description="Invalid frame path")
        if not path.is_file():
            abort(404)
        return send_file(str(path), mimetype="image/jpeg")
    except ValueError:
        abort(400, description="Parameters must be integers")

@app.route("/keyframe")
def serve_keyframe():
    # Reconstruct keyframe path from Windows-style Qdrant payloads.
    raw = request.args.get("path", "")
    parts = Path(raw.replace("\\", "/")).parts
    if len(parts) < 2:
        abort(400, description="Invalid keyframe path")
    video_id = parts[-2]
    filename = parts[-1]
    path = _resolve_within(FRAMES_DIR, video_id, filename)
    if path is None:
        abort(400, description="Invalid keyframe path")
    if not path.is_file():
        abort(404)
    return send_file(str(path), mimetype="image/jpeg")

@app.route("/api/dres/evaluations")
def api_dres_evaluations():
    try:
        token = ensure_dres_token()
        evals = dres_client.list_evaluations(token)
        return jsonify({"evaluations": evals})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/submit", methods=["POST"])
def api_submit():
    data = request.get_json(force=True)
    eval_id_override = data.get("eval_id")
    try:
        token = ensure_dres_token()
        eval_id = eval_id_override or _active_eval_id
        if eval_id is None:
            eval_id, _ = find_active_task()
        if eval_id is None:
            return jsonify({"error": "No active task on any evaluation"}), 404

        try:
            task_info = dres_client.get_current_task(token, eval_id)
        except Exception:
            return jsonify({"error": "No active task found"}), 404

        task_type = task_info.get("type")

        if task_type == "VQA":
            answer_text = data.get("text")
            if not answer_text:
                return jsonify({"error": "VQA task requires 'text' field"}), 400
            resp = dres_client.submit_vqa(token, eval_id, answer_text)
        elif task_type == "KIS":
            video_id = data.get("video_id")
            start_ms = data.get("start_ms")
            end_ms = data.get("end_ms", start_ms)
            if not video_id or start_ms is None:
                return jsonify({"error": "KIS task requires video_id and start_ms"}), 400
            resp = dres_client.submit(token, eval_id, video_id, int(start_ms), int(end_ms))
        else:
            return jsonify({"error": f"Unsupported task type: {task_type}"}), 400

        return jsonify({
            "status": resp.status_code,
            "dres_response": resp.text,
            "task_type": task_type,
            "eval_id": eval_id,
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/dres/status")
def api_dres_status():
    try:
        token = ensure_dres_token()
        return jsonify({"logged_in": True, "active_eval": _active_eval_id})
    except Exception as e:
        return jsonify({"logged_in": False, "error": str(e)}), 500


def main():
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
