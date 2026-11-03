"""
Two search paths over the V3C dataset:

  visual_search(query) - SigLIP image embeddings of keyframes
                         (Best for short visual queries)
  text_search(query)   - sentence-transformers embeddings of the shot
                         descriptions
                         (best for long queries)

Both return the SAME result shape (video_id, shot_id, frame_number,
keyframe_path, start/end_ms, score) so the GUI can render either identically.

search(query) is kept for backwards-compatibility and just calls visual_search.

Config from .env: QDRANT_URL, QDRANT_COLLECTION (images), QDRANT_TEXT_COLLECTION (text)
"""

import os
import sys

import torch
from dotenv import load_dotenv
from transformers import AutoModel, AutoProcessor
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
IMAGE_COLLECTION = os.getenv("QDRANT_COLLECTION", "v3c_keyframes")
TEXT_COLLECTION = os.getenv("QDRANT_TEXT_COLLECTION", "v3c_text")

SIGLIP_MODEL = "google/siglip-so400m-patch14-384"
TEXT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

device = "cuda" if torch.cuda.is_available() else "cpu"

_siglip = AutoModel.from_pretrained(SIGLIP_MODEL).to(device).eval()
_processor = AutoProcessor.from_pretrained(SIGLIP_MODEL)
_text_model = SentenceTransformer(TEXT_MODEL, device=device)
_client = QdrantClient(url=QDRANT_URL, timeout=60)


@torch.no_grad()
def _embed_query_visual(query: str):
    inputs = _processor(text=[query], return_tensors="pt",
                        padding="max_length").to(device)
    feats = _siglip.get_text_features(**inputs)
    if not torch.is_tensor(feats):
        embeddings = getattr(feats, "text_embeds", None)
        feats = embeddings if embeddings is not None else feats.pooler_output
    feats = feats / feats.norm(p=2, dim=-1, keepdim=True)
    return feats[0].cpu().tolist()


def _embed_query_text(query: str):
    return _text_model.encode([query], normalize_embeddings=True)[0].tolist()


def _representative_keyframe(video_id: str, shot_id: int):
    """
    For a text hit (which only knows video+shot), fetch one keyframe of that
    shot from the image collection using scroll so the GUI has a frame to show.
    """
    records, _ = _client.scroll(
        collection_name=IMAGE_COLLECTION,
        scroll_filter=Filter(must=[
            FieldCondition(key="video_id", match=MatchValue(value=video_id)),
            FieldCondition(key="shot_id", match=MatchValue(value=shot_id)),
        ]),
        limit=1,
        with_payload=True,
        with_vectors=False,
    )
    
    if records:
        p = records[0].payload
        return p.get("frame_number"), p.get("keyframe_path")
    return None, None

def visual_search(query: str, limit: int = 10):
    #Search keyframe image embeddings
    hits = _client.query_points(
        collection_name=IMAGE_COLLECTION,
        query=_embed_query_visual(query),
        limit=limit, with_payload=True,
    ).points
    return [{**h.payload, "score": h.score} for h in hits]


def text_search(query: str, limit: int = 10):
    #Search shot-description embeddings
    hits = _client.query_points(
        collection_name=TEXT_COLLECTION,
        query=_embed_query_text(query),
        limit=limit, with_payload=True,
    ).points

    results = []
    for h in hits:
        p = dict(h.payload)
        # Text points don't carry a keyframe
        frame_number, keyframe_path = _representative_keyframe(
            p["video_id"], p["shot_id"])
        p["frame_number"] = frame_number
        p["keyframe_path"] = keyframe_path
        p["score"] = h.score
        results.append(p)
    return results


#existing callers that import `search` still work.
def search(query: str, limit: int = 10):
    return visual_search(query, limit)


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "a person riding a bike"
    print(f"Query: {query!r}\n")
    print("=== VISUAL ===")
    for r in visual_search(query):
        print(f"{r['score']:.3f}  video {r['video_id']}  shot {r['shot_id']:>3}  "
              f"frame {r.get('frame_number')}")
    print("\n=== TEXT ===")
    for r in text_search(query):
        print(f"{r['score']:.3f}  video {r['video_id']}  shot {r['shot_id']:>3}  "
              f"{r.get('scene_description', '')[:70]}")