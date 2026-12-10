"""
reembed the resegmented 39 videos
"""

import os
import re
import time
from pathlib import Path

import torch
from PIL import Image
from dotenv import load_dotenv
from transformers import AutoModel, AutoProcessor
from qdrant_client import QdrantClient
from qdrant_client.models import (
    PointStruct, Filter, FieldCondition, MatchValue,
)

PROJECT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_DIR / ".env")

NEW_KEYFRAME_DIR = os.getenv("NEW_KEYFRAME_DIR", "")
NEW_DIR = PROJECT_DIR / NEW_KEYFRAME_DIR if NEW_KEYFRAME_DIR else None
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
COLLECTION = os.getenv("QDRANT_COLLECTION", "v3c_keyframes")
MODEL_NAME = "google/siglip-so400m-patch14-384"

BATCH_SIZE = 32
UPSERT_BATCH = 64

TARGET_VIDEOS = [
    "00009", "00014", "00021", "00022", "00024", "00025", "00029", "00045",
    "00054", "00057", "00062", "00067", "00070", "00074", "00075", "00081",
    "00097", "00105", "00108", "00113", "00116", "00117", "00121", "00136",
    "00138", "00142", "00146", "00149", "00173", "00189", "00190", "00191",
    "00192", "00195", "00196", "00201", "00202", "00203", "00204",
]

FNAME_RE = re.compile(r"shot_(\d+)_f(\d+)\.jpg$", re.IGNORECASE)
device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def make_point_id(video_id: str, shot_id: int, frame_number: int) -> int:
    return int(video_id) * 10_000_000 + shot_id * 10_000 + frame_number


def gather_for_video(video_dir: Path):
    items = []
    for img_path in sorted(video_dir.glob("*.jpg")):
        m = FNAME_RE.search(img_path.name)
        if not m:
            continue
        shot_id, frame_number = int(m.group(1)), int(m.group(2))
        pid = make_point_id(video_dir.name, shot_id, frame_number)
        items.append((img_path, video_dir.name, shot_id, frame_number, pid))
    return items


@torch.no_grad()
def embed_images(model, processor, paths):
    imgs = [Image.open(p).convert("RGB") for p in paths]
    inputs = processor(images=imgs, return_tensors="pt").to(device)
    feats = model.get_image_features(**inputs)
    if not torch.is_tensor(feats):
        embeddings = getattr(feats, "image_embeds", None)
        feats = embeddings if embeddings is not None else feats.pooler_output
    feats = feats / feats.norm(p=2, dim=-1, keepdim=True)
    return feats.cpu().tolist()


def delete_video(client, video_id):
    client.delete(
        collection_name=COLLECTION,
        points_selector=Filter(must=[
            FieldCondition(key="video_id", match=MatchValue(value=video_id))
        ]),
    )


def upsert_with_retry(client, points, tries=5):
    for attempt in range(tries):
        try:
            client.upsert(collection_name=COLLECTION, points=points)
            return
        except Exception as e:
            wait = 2 ** attempt
            print(f"    upsert failed ({e}); retry in {wait}s...")
            time.sleep(wait)
    raise RuntimeError("upsert failed after retries")


def main():
    if not NEW_DIR or not NEW_DIR.exists():
        print(f"ERROR: NEW_KEYFRAME_DIR does not exist: {NEW_DIR}")
        return

    print(f"Loading {MODEL_NAME} on {device}...")
    model = AutoModel.from_pretrained(MODEL_NAME).to(device).eval()
    processor = AutoProcessor.from_pretrained(MODEL_NAME)
    client = QdrantClient(url=QDRANT_URL, timeout=120)

    grand_total = 0
    for vid in TARGET_VIDEOS:
        vdir = NEW_DIR / vid
        if not vdir.is_dir():
            print(f"[{vid}] folder not found in NEW_KEYFRAME_DIR -> skipped")
            continue

        items = gather_for_video(vdir)
        if not items:
            print(f"[{vid}] no keyframes found -> skipped")
            continue

        delete_video(client, vid)

        done = 0
        buffer_points = []
        for start in range(0, len(items), BATCH_SIZE):
            chunk = items[start:start + BATCH_SIZE]
            paths = [c[0] for c in chunk]
            vecs = embed_images(model, processor, paths)

            for (img_path, video_id, shot_id, frame_number, pid), vec in zip(chunk, vecs):
                buffer_points.append(PointStruct(
                    id=pid, vector=vec,
                    payload={
                        "video_id": video_id,
                        "shot_id": shot_id,
                        "frame_number": frame_number,
                        "keyframe_path": str(img_path),
                    },
                ))
                if len(buffer_points) >= UPSERT_BATCH:
                    upsert_with_retry(client, buffer_points)
                    buffer_points = []
            done += len(chunk)

        if buffer_points:
            upsert_with_retry(client, buffer_points)

        cnt = client.count(
            collection_name=COLLECTION,
            count_filter=Filter(must=[
                FieldCondition(key="video_id", match=MatchValue(value=vid))
            ]),
            exact=True,
        ).count
        grand_total += cnt
        print(f"[{vid}] embedded {done} keyframes -> qdrant now has {cnt} points")

    print(f"\nDone. Reembedded {len(TARGET_VIDEOS)} videos, "
          f"{grand_total} points total across them.")


if __name__ == "__main__":
    main()