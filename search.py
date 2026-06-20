"""
Text-to-keyframe search over the Qdrant collection.
Embeds a text query with SigLIP's text encoder and returns the closest
keyframes from Qdrant, with their video/shot metadata.

to run: python search.py "a person riding a bike"
"""

import os
import sys

import torch
from dotenv import load_dotenv
from transformers import AutoModel, AutoProcessor
from qdrant_client import QdrantClient

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "v3c_keyframes")
MODEL_NAME = "google/siglip-so400m-patch14-384"

device = "cuda" if torch.cuda.is_available() else "cpu"

# Loaded once on import so repeated searches reuse the same model/client.
_model = AutoModel.from_pretrained(MODEL_NAME).to(device).eval()
_processor = AutoProcessor.from_pretrained(MODEL_NAME)
_client = QdrantClient(url=QDRANT_URL, timeout=60)


@torch.no_grad()
@torch.no_grad()
def embed_text(query: str):
    """Embed a text query into the same 1152-dim space as the keyframes"""
    inputs = _processor(
        text=[query], return_tensors="pt", padding="max_length"
    ).to(device)
    feats = _model.get_text_features(**inputs)
    if not torch.is_tensor(feats):
        feats = getattr(feats, "text_embeds", None) or feats.pooler_output
    feats = feats / feats.norm(p=2, dim=-1, keepdim=True)
    return feats[0].cpu().tolist()


def search(query: str, limit: int = 10):
    """
    Search for keyframes matching the text query.
    Returns a list of dicts: video_id, shot_id, frame_number,
    keyframe_path, and the similarity score
    """
    vector = embed_text(query)
    hits = _client.query_points(
        collection_name=COLLECTION_NAME,
        query=vector,
        limit=limit,
        with_payload=True,
    ).points

    return [
        {**hit.payload, "score": hit.score}
        for hit in hits
    ]


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "a person riding a bike"
    print(f"Query: {query!r}\n")
    for r in search(query):
        print(f"{r['score']:.3f}  video {r['video_id']}  "
              f"shot {r['shot_id']:>3}  frame {r['frame_number']:>5}  "
              f"{r['keyframe_path']}")