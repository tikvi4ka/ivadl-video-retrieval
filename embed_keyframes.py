"""
Embeds all extracted keyframes with SigLIP and stores the vectors in Qdrant

For each image it stores a point in Qdrant with:
    - vector  : 1152-dim SigLIP image embedding
    - payload : video_id, shot_id, frame_number, keyframe_path

Paths/config come from the .env file in the project root:

    KEYFRAME_DIR=C:\\Users\\biskvitka\\dev\\keyframes\\extracted_frames
    QDRANT_URL=http://127.0.0.1:6333          # or the tailscale IP from another machine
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
from qdrant_client.models import PointStruct

load_dotenv()

KEYFRAME_DIR = Path(os.environ["KEYFRAME_DIR"])
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "v3c_keyframes")
MODEL_NAME = "google/siglip-so400m-patch14-384"  # 1152-dim

BATCH_SIZE = 32  # images embedded per GPU batch
UPSERT_BATCH = 64  # points sent to Qdrant per request

FNAME_RE = re.compile(r"shot_(\d+)_f(\d+)\.jpg$", re.IGNORECASE)
device = "cuda" if torch.cuda.is_available() else "cpu"


def load_model():
    print(f"Loading {MODEL_NAME} on {device}...")
    model = AutoModel.from_pretrained(MODEL_NAME).to(device).eval()
    processor = AutoProcessor.from_pretrained(MODEL_NAME)
    return model, processor


def make_point_id(video_id: str, shot_id: int, frame_number: int) -> int:
    """Deterministic unique id per keyframe -> reruns overwrite, never duplicate."""
    return int(video_id) * 10_000_000 + shot_id * 10_000 + frame_number


def gather_keyframes():
    """Walk the tree -> list of (path, video_id, shot_id, frame_number, point_id)."""
    items = []
    for video_dir in sorted(KEYFRAME_DIR.iterdir()):
        if not video_dir.is_dir():
            continue
        video_id = video_dir.name
        for img_path in sorted(video_dir.glob("*.jpg")):
            m = FNAME_RE.search(img_path.name)
            if not m:
                continue
            shot_id, frame_number = int(m.group(1)), int(m.group(2))
            pid = make_point_id(video_id, shot_id, frame_number)
            items.append((img_path, video_id, shot_id, frame_number, pid))
    return items


def get_existing_ids(client):
    """Fetch the ids of all points already in the collection (for resume)."""
    existing = set()
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=COLLECTION_NAME,
            limit=10000, offset=offset,
            with_payload=False, with_vectors=False,
        )
        existing.update(p.id for p in page)
        if offset is None:
            break
    return existing


@torch.no_grad()
def embed_batch(model, processor, image_paths):
    images = [Image.open(p).convert("RGB") for p in image_paths]
    inputs = processor(images=images, return_tensors="pt").to(device)
    feats = model.get_image_features(**inputs)
    if not torch.is_tensor(feats):
        embeddings = getattr(feats, "image_embeds", None)
        feats = embeddings if embeddings is not None else feats.pooler_output
    feats = feats / feats.norm(p=2, dim=-1, keepdim=True)
    return feats.cpu().tolist()


def upsert_with_retry(client, points, retries=5):
    """Upsert with exponential backoff so a brief network drop doesn't kill the run."""
    for attempt in range(retries):
        try:
            client.upsert(collection_name=COLLECTION_NAME, points=points)
            return
        except Exception as e:
            wait = 2 ** attempt
            print(f"\n  upsert failed ({e}); retry {attempt + 1}/{retries} in {wait}s...")
            time.sleep(wait)
    print("\n  !! upsert failed after retries; skipping this batch")


def main():
    model, processor = load_model()
    client = QdrantClient(url=QDRANT_URL, timeout=120)

    all_items = gather_keyframes()
    print(f"Found {len(all_items)} keyframes across "
          f"{len(set(i[1] for i in all_items))} videos.")

    print("Checking what's already embedded...")
    existing = get_existing_ids(client)
    items = [it for it in all_items if it[4] not in existing]
    print(f"{len(existing)} already done, {len(items)} left to embed.")

    buffer = []
    done = 0
    total = len(items)

    for start in range(0, total, BATCH_SIZE):
        batch = items[start:start + BATCH_SIZE]
        paths = [b[0] for b in batch]

        try:
            vectors = embed_batch(model, processor, paths)
        except Exception as e:
            print(f"\n  !! embed batch at {start} failed: {e}")
            continue

        for (img_path, video_id, shot_id, frame_number, pid), vec in zip(batch, vectors):
            buffer.append(PointStruct(
                id=pid,
                vector=vec,
                payload={
                    "video_id": video_id,
                    "shot_id": shot_id,
                    "frame_number": frame_number,
                    "keyframe_path": str(img_path),
                },
            ))

        if len(buffer) >= UPSERT_BATCH:
            upsert_with_retry(client, buffer)
            buffer = []

        done += len(batch)
        print(f"  embedded {done}/{total}", end="\r")

    if buffer:
        upsert_with_retry(client, buffer)

    print(f"\nDone. {done} new keyframes embedded.")
    info = client.get_collection(COLLECTION_NAME)
    print(f"Collection now reports {info.points_count} points.")


if __name__ == "__main__":
    main()