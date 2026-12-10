# Content-Based Video Retrieval

Natural-language video shot retrieval over indexed video collections. Queries run through two Qdrant vector searches in parallel: **SigLIP** (`google/siglip-so400m-patch14-384`) matches visual keyframes, while **MiniLM** (`sentence-transformers/all-MiniLM-L6-v2`) matches structured shot descriptions. Results return ranked shots that open and seek directly in the browser player.

## Project Structure

| Path | Purpose |
| --- | --- |
| `backend/` | Flask API, Qdrant search (`search.py`), DRES client (`dres/`), and optional VQA (`vqa.py`) |
| `frontend/` | Static HTML/CSS/JS search UI and video player |
| `processing/` | Keyframe extraction, scene segmentation, captioning, transcoding, and Qdrant indexing |
| `processing/text_metadata_creation/` | Shot metadata generation (`text_metadata_creator.py`, `fps_to_time_converter.py`) |
| `Scenes/`, `fps_data.json`, `text_metadata.jsonl` | Shot boundary files, video frame rates, and shot descriptions |
| `server.py` | Root entry point for starting the Flask backend |

## Setup

1. Create and activate a Python 3.12 virtual environment:

   ```sh
   python3.12 -m venv .venv
   source .venv/bin/activate
   ```

   On Windows PowerShell: `py -3.12 -m venv .venv` then `.\.venv\Scripts\Activate.ps1`.

2. Install PyTorch ([PyTorch install guide](https://pytorch.org/get-started/locally/)) and the project dependencies:

   ```sh
   python -m pip install --upgrade pip
   python -m pip install torch torchvision
   python -m pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and configure `QDRANT_URL` and the dataset paths (`VIDEO_DIR`, `FRAMES_DIR`, `SCENES_DIR`, `FPS_DATA_PATH`, `KEYFRAME_DIR`, `TEXT_METADATA_PATH`).

4. Ensure a Qdrant instance is running and reachable at `QDRANT_URL`. To start a local instance with Docker:

   ```sh
   docker run -d --name retrieval-qdrant -p 127.0.0.1:6333:6333 \
     -v retrieval-qdrant-data:/qdrant/storage qdrant/qdrant
   ```

## Run

Start the backend from the repository root:

```sh
python server.py
```

In a second terminal, serve the frontend and open `http://127.0.0.1:8080`:

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory frontend
```

## Indexing a Dataset

To populate the Qdrant collections (`v3c_keyframes` and `v3c_text`), extract keyframes and run the indexing scripts:

```sh
python processing/data_processing.py --videos V3C1_200 --scenes Scenes --output extracted_frames
python processing/create_collection.py
python processing/embed_keyframes.py
python processing/embed_text_metadata.py
```

Optional scripts and integrations (`scene_segmenter.py`, `text_metadata_creator.py`, `vqa.py`, and DRES competition submission) require their corresponding optional packages (`scenedetect`, `ollama`, `anthropic`) and credentials in `.env`.
