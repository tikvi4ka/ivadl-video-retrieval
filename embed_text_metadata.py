"""
Embeds the per-shot text descriptions into a dedicated Qdrant collection using a sentence-transformers model.

Config from .env:
    TEXT_METADATA_PATH=.../text_metadata.jsonl
    QDRANT_URL=http://100.76.23.58:6333
    QDRANT_TEXT_COLLECTION=v3c_text
"""

import os
import json
from pathlib import Path

from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

load_dotenv()

METADATA_PATH = Path(os.environ["TEXT_METADATA_PATH"])
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
TEXT_COLLECTION = os.getenv("QDRANT_TEXT_COLLECTION", "v3c_text")

# Strong, compact text-embedding model. 384-dim, handles long queries well.
TEXT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
VECTOR_SIZE = 384

BATCH = 256


def build_search_text(meta: dict) -> str:
    #Combine the descriptive fields into one string to embed
    parts = [
        meta.get("scene_description", ""),
        meta.get("part_1_desc", ""),
        meta.get("part_2_desc", ""),
        meta.get("part_3_desc", ""),
        meta.get("action", ""),
        meta.get("objects", ""),
        meta.get("setting", ""),
    ]
    return ". ".join(p for p in parts if p)


def make_point_id(video_id: str, shot_id: str) -> int:
    return int(video_id) * 10_000 + int(shot_id)


def main():
    print(f"Loading text model {TEXT_MODEL}...")
    model = SentenceTransformer(TEXT_MODEL)

    client = QdrantClient(url=QDRANT_URL, timeout=120)
    existing = [c.name for c in client.get_collections().collections]
    if TEXT_COLLECTION not in existing:
        print(f"Creating collection '{TEXT_COLLECTION}'...")
        client.create_collection(
            collection_name=TEXT_COLLECTION,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )

    #read all shots
    rows = []
    with open(METADATA_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    print(f"Loaded {len(rows)} shot descriptions.")

    #embed in batches
    for start in range(0, len(rows), BATCH):
        chunk = rows[start:start + BATCH]
        texts = [build_search_text(r["metadata"]) for r in chunk]
        vectors = model.encode(texts, normalize_embeddings=True,
                               show_progress_bar=False)

        points = []
        for r, vec in zip(chunk, vectors):
            meta = r["metadata"]
            points.append(PointStruct(
                id=make_point_id(r["video_id"], r["shot_id"]),
                vector=vec.tolist(),
                payload={
                    "video_id": r["video_id"],
                    "shot_id": int(r["shot_id"]),
                    "start_ms": r.get("start_ms"),
                    "end_ms": r.get("end_ms"),
                    "scene_description": meta.get("scene_description", ""),
                    "action": meta.get("action", ""),
                    "objects": meta.get("objects", ""),
                    "setting": meta.get("setting", ""),
                },
            ))
        client.upsert(collection_name=TEXT_COLLECTION, points=points)
        print(f"  {min(start + BATCH, len(rows))}/{len(rows)}", end="\r")

    print(f"\nDone. Embedded {len(rows)} descriptions into '{TEXT_COLLECTION}'.")


if __name__ == "__main__":
    main()