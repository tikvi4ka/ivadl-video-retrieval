"""
Creates the Qdrant collection. This is run ONCE to set up the collection,
reruns skip creation if it already exists (unless RECREATE = True).

Vector config is set for SigLIP so400m-patch14-384 (1152-dim).
To switch to base SigLIP (768-dim), change VECTOR_SIZE below.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PayloadSchemaType

# Config

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "v3c_keyframes")

# SigLIP so400m-patch14-384 -> 1152,  Base SigLIP -> 768, CLIP ViT-L/14 -> 768
VECTOR_SIZE = 1152

#standard choice for CLIP/SigLIP
DISTANCE = Distance.COSINE

# True to delete and rebuild the collection from scratch (wipes vectors!).
RECREATE = False

#Setup

client = QdrantClient(url=QDRANT_URL)


def collection_exists(name: str) -> bool:
    existing = [c.name for c in client.get_collections().collections]
    return name in existing


def main():
    if RECREATE and collection_exists(COLLECTION_NAME):
        print(f"Deleting existing collection '{COLLECTION_NAME}'...")
        client.delete_collection(COLLECTION_NAME)

    if collection_exists(COLLECTION_NAME):
        print(f"Collection '{COLLECTION_NAME}' already exists. Nothing to do.")
        print("(Set RECREATE = True to wipe and rebuild.)")
        return

    print(f"Creating collection '{COLLECTION_NAME}' "
          f"(dim={VECTOR_SIZE}, distance={DISTANCE})...")

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=DISTANCE),
    )

    # Payload indexes -> faster filtering (e.g. "only shots from video X").
    # Each point's payload will carry the fields below.
    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="video_id",
        field_schema=PayloadSchemaType.KEYWORD,
    )
    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="shot_id",
        field_schema=PayloadSchemaType.INTEGER,
    )

    print("Done. Collection ready.")
    print()
    print("Each inserted point should look like:")
    print("""
    PointStruct(
        id=<unique int or uuid>,
        vector=<1152-dim SigLIP embedding>,
        payload={
            "video_id":     "00123",       # video name WITHOUT extension (for DRES)
            "shot_id":      42,            # index of the shot within the video
            "start_frame":  1034,          # from TransNet2
            "end_frame":    1098,          # from TransNet2
            "fps":          25.0,          # needed to convert frames -> ms for DRES
            "keyframe_path":"keyframes/00123/shot_0042.jpg",
        },
    )
    """)


if __name__ == "__main__":
    main()
