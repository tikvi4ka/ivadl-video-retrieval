"""
Flask backend server for the Content-Based Video Retrieval System.

Run with: python server.py
Server listens on http://127.0.0.1:5000 by default.
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv
from vqa import suggest_answer

load_dotenv(dotenv_path=Path(__file__).parent / ".env", override=True)

os.environ.setdefault("HF_HOME", os.path.expanduser("~/.cache/huggingface"))

from flask import Flask, jsonify, request, send_file, abort
from flask_cors import CORS

from search import visual_search, text_search
import dres.dres_client as dres_client


app = Flask(__name__)
CORS(app)  # Allow the HTML pages to call this API

# DRES session state
_dres_token = None
_dres_eval_id = None


def ensure_dres_session():
    """ Login to DRES and cache the session token and evaluation ID """
    global _dres_token, _dres_eval_id
    if _dres_token is None:
        _dres_token = dres_client.login()
        _dres_eval_id = dres_client.get_evaluation_id(_dres_token)
    return _dres_token, _dres_eval_id


# Routes
# Load FPS data once at startup
with open(Path(__file__).parent / "fps_data.json") as f:
    FPS_DATA = json.load(f)

SCENES_DIR = Path(__file__).parent / "Scenes"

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
        token, eval_id = ensure_dres_session()
        task_info = dres_client.get_current_task(token, eval_id)

        # Log the full task once for field names
        print("=== RAW DRES TASK ===")
        print(task_info)
        print("=====================")

        #TRY AND BEG ONE OF THESE WORKS
        question = (
                task_info.get("question")
                or task_info.get("description")
                or task_info.get("name")
                or ""
        )
        task_info["question"] = question  # normalize for the GUI
        return jsonify(task_info)
    except Exception:
        return jsonify({"type": "NONE"}), 200


@app.route("/api/vqa_suggest", methods=["POST"])
def api_vqa_suggest():

    #Take the VQA question, run search + vision model, return a SUGGESTED answer then we confirm if we want it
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
        #return jsonify({"error": str(e)}), 500
        # In case of an error show details
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e), "details": traceback.format_exc()}), 500

    return jsonify({
        "query": query,
        "results": visual_results,   
        "visual": visual_results,    
        "text": text_results,        
    })

VIDEO_DIR = Path(os.getenv("VIDEO_DIR", Path(__file__).parent / "V3C1_200"))
@app.route("/stream_video")
def stream_video():
    """ Show the video in the video display field of the GUI """
    video_id = request.args.get("video_id")
    video_path = VIDEO_DIR / f"{video_id}.mp4"
    
    if not video_path.is_file():
        abort(404, description="Video file not found locally")
        
    return send_file(str(video_path), mimetype="video/mp4")

FRAMES_DIR = FRAMES_DIR = Path(os.getenv("FRAMES_DIR", Path(__file__).parent / "extracted_frames"))

@app.route("/frame")
def serve_frame():
    """ Show a frame of the 10 results in the video scroll part of the GUI """
    video_id = request.args.get("video_id")
    shot_id = request.args.get("shot_id")
    frame_number = request.args.get("frame_number")

    if not video_id or not shot_id or not frame_number or shot_id == "null" or frame_number == "null":
        abort(400, description="Invalid or missing parameters")
    try:
        path = FRAMES_DIR / video_id / f"shot_{int(shot_id):03d}_f{int(frame_number):04d}.jpg"
        if not path.is_file():
            abort(404)
        return send_file(str(path), mimetype="image/jpeg")
    except ValueError:
        abort(400, description="Parameters must be integers")

@app.route("/keyframe")
def serve_keyframe():
    # Reconstruct the path from Windows Qdrant path so it works on mac
    raw = request.args.get("path", "")
    parts = Path(raw.replace("\\", "/")).parts
    video_id = parts[-2]
    filename = parts[-1]
    path = FRAMES_DIR / video_id / filename
    if not path.is_file():
        abort(404)
    return send_file(str(path), mimetype="image/jpeg")

@app.route("/api/dres/evaluations")
def api_dres_evaluations():
    try:
        token, _ = ensure_dres_session()
        evals = dres_client.list_evaluations(token)
        return jsonify({"evaluations": evals})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/submit", methods=["POST"])
def api_submit():
    data = request.get_json(force=True)
    eval_id_override = data.get("eval_id")

    try:
        token, default_eval_id = ensure_dres_session()
        eval_id = eval_id_override or default_eval_id
        
        # Check the current task type right before submitting
        try:
            task_info = dres_client.get_current_task(token, eval_id)
        except Exception:
            return jsonify({"error": "No active task found"}), 404
        
        task_type = task_info.get("type") # e.g., "KIS" or "VQA"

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
            "task_type": task_type
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/dres/status")
def api_dres_status():
    """ Return the current DRES session state """
    try:
        token, eval_id = ensure_dres_session()
        return jsonify({"logged_in": True, "eval_id": eval_id})
    except Exception as e:
        return jsonify({"logged_in": False, "error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)