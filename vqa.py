"""
Given a question:
  1. use the existing visual+text search to find the most relevant shots,
  2. send those keyframes + the question to Anthropic API,
  3. returns a SUGGESTED answer for us to confirm

Config from .env:
    ANTHROPIC_API_KEY=sk-ant-...
    VQA_MODEL=claude-3-5-sonnet-20241022   (or another vision-capable model)
    FRAMES_DIR=...                          (same frames the server serves)
"""

import os
import base64
from pathlib import Path

from dotenv import load_dotenv

from search import visual_search, text_search

load_dotenv()

FRAMES_DIR = Path(os.getenv("FRAMES_DIR", "extracted_frames"))
VQA_MODEL = os.getenv("VQA_MODEL", "claude-3-5-sonnet-20241022")
MAX_FRAMES = int(os.getenv("VQA_MAX_FRAMES", "6"))


def _frame_path(result):
    """Locate the keyframe jpg for a search result on disk."""
    vid = result["video_id"]
    shot = int(result["shot_id"])
    frame = result.get("frame_number")
    if frame is None:
        return None
    p = FRAMES_DIR / vid / f"shot_{shot:03d}_f{int(frame):04d}.jpg"
    return p if p.is_file() else None


def _collect_frames(question, k):
    """Run search on the question and gather up to k unique keyframe paths."""
    results = visual_search(question, limit=k)
    # top up with text-search hits if visual didn't fill k
    if len(results) < k:
        results += text_search(question, limit=k)

    paths, seen = [], set()
    for r in results:
        p = _frame_path(r)
        if p and str(p) not in seen:
            seen.add(str(p))
            paths.append((p, r))
        if len(paths) >= k:
            break
    return paths


def _encode(path):
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8")


def suggest_answer(question):
    """
    Return a dict:
        { "answer": str, "frames_used": [ {video_id, shot_id, path}, ... ] }
    """
    from anthropic import Anthropic

    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    frames = _collect_frames(question, MAX_FRAMES)
    if not frames:
        return {"answer": "", "frames_used": [],
                "note": "No matching frames found for the question."}

    content = []
    for path, r in frames:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": _encode(path),
            },
        })
    content.append({
        "type": "text",
        "text": (
            f"These frames are the most relevant results from a video dataset "
            f"for the following question:\n\n\"{question}\"\n\n"
            f"Answer the question as briefly and literally as possible, based "
            f"only on what is visible in the frames. If the answer is a number, "
            f"give just the number. If it is a word or short phrase, give just "
            f"that. Do not explain."
        ),
    })

    msg = client.messages.create(
        model=VQA_MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": content}],
    )
    answer = msg.content[0].text.strip()

    return {
        "answer": answer,
        "frames_used": [
            {"video_id": r["video_id"], "shot_id": r["shot_id"], "path": str(p)}
            for p, r in frames
        ],
    }


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "how many people are in the scene?"
    out = suggest_answer(q)
    print("Q:", q)
    print("Suggested answer:", out["answer"])
    print("Frames used:", out["frames_used"])