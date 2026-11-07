# Content-Based Video Retrieval

Search for a shot by describing it in natural language. The Flask API runs two searches against Qdrant. SigLIP compares the query with keyframes, and MiniLM compares it with shot descriptions. The browser shows both rankings and seeks to the selected result.

## Repository map

| Path | Purpose |
| --- | --- |
| `backend/` | Flask routes, retrieval, DRES and optional visual question answering |
| `frontend/` | Original browser interface |
| `processing/` | Scene detection, keyframe extraction, captioning, transcoding and indexing |
| `Scenes/`, `fps_data.json`, `text_metadata.jsonl` | Scene boundaries, frame rates and descriptions |
| `server.py` | Entry point for starting the Flask backend from the repository root |

## Run on one laptop

Start in a full checkout of the repository. Use Python 3.12. If you have the working presentation environment, reuse its Qdrant server and Python environment when possible.

1. Copy `.env.example` to `.env`. Set `VIDEO_DIR` to the folder containing files such as `00001.mp4` and `FRAMES_DIR` to the folder containing files such as `00001/shot_001_f0025.jpg`. Set `SCENES_DIR` and `FPS_DATA_PATH` to the matching shot boundaries and frame-rate JSON. Flask resolves these paths relative to the repository root and also accepts absolute paths.
2. Start the existing Qdrant server with its original storage if it has both collections. If it is on the same laptop, use `QDRANT_URL=http://127.0.0.1:6333`. Check the collection names with `curl http://127.0.0.1:6333/collections` or open that URL in a browser. The defaults are `v3c_keyframes` and `v3c_text`.
3. If setting up a new Python environment, run these commands on macOS or Linux from the repository root.

   ```sh
   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install torch torchvision
   python -m pip install -r requirements.txt
   ```

   On Windows PowerShell, create it with `py -3.12 -m venv .venv` and activate with `.\.venv\Scripts\Activate.ps1`. Use the [PyTorch installer](https://pytorch.org/get-started/locally/) to select a build matching the host if you need CUDA. The search uses CUDA when available and CPU otherwise. First startup needs access to Hugging Face to download the models if they are absent from the local cache.
4. Start the backend with `python server.py`. In a second terminal from the repository root, start the frontend with `python -m http.server 8080 --bind 127.0.0.1 --directory frontend`, then open `http://127.0.0.1:8080`. The original JavaScript sends requests to `http://localhost:5000`. If Flask reports port 5000 in use on macOS, check whether AirPlay Receiver is using it.
5. Search for a known scene. Check that both rankings load, the thumbnails show, and clicking a result plays the expected shot. Competition features use DRES credentials. To use optional visual question answering, install `anthropic` and set `ANTHROPIC_API_KEY` and a vision model available to your account.

### Rebuild only if the collections are missing

For a new, empty Qdrant instance, install Docker and run the following. If the presentation instance still exists, use its existing server or restore its snapshots using a compatible Qdrant version.

```sh
docker run -d --name retrieval-qdrant -p 127.0.0.1:6333:6333 \
  -v retrieval-qdrant-data:/qdrant/storage qdrant/qdrant
python processing/create_collection.py
python processing/embed_keyframes.py
python processing/embed_text_metadata.py
```

The indexing commands require extracted frames and shot descriptions.

### Prepare keyframes from MP4s

Unpack the videos first. Use a directory containing only the MP4s you want to
process. The scenes directory must contain a matching file such as
`36815.mp4.scenes.txt` for `36815.mp4`, with one pair of zero-based,
inclusive frame numbers per line.

```sh
python processing/data_processing.py --videos V3C1_200 --scenes Scenes --output extracted_frames
```

For IACC.3, pass your new video, scene and output directories. The script
samples the same three positions per shot as the old notebook and writes
`<video-id>/shot_<shot-id>_f<frame>.jpg` for the existing indexers. Use
a fresh output directory when changing scene boundaries. Set both
`FRAMES_DIR` and `KEYFRAME_DIR` to that output before indexing.

For new footage, generate matching scene boundaries and FPS metadata, then
create shot descriptions and index into separate Qdrant collections. The
existing scene detection and description scripts still need their input paths
set for the new dataset. PySceneDetect is used for scene detection, Ollama
for description generation, and FFmpeg for optional transcoding.

### Run the IACC.3 demo

For the prepared IACC.3 dataset, set these values in `.env`:

```dotenv
QDRANT_URL=http://127.0.0.1:6333
QDRANT_COLLECTION=iacc3_keyframes
QDRANT_TEXT_COLLECTION=iacc3_text
VIDEO_DIR=iacc3_silent
FRAMES_DIR=iacc3_frames
SCENES_DIR=iacc3_scenes
FPS_DATA_PATH=iacc3_fps.json
KEYFRAME_DIR=iacc3_frames
TEXT_METADATA_PATH=iacc3_metadata.jsonl
```

Start Flask from the repository root with `.venv/bin/python server.py`.

### When to use Tailscale

- One laptop running Flask, Qdrant and the browser can use loopback for everything.
- If Flask runs on one computer and the old Qdrant instance stays on another, both computers need access to the same private network. If using Tailscale, set `QDRANT_URL` to the Qdrant machine's tailnet address and make sure Qdrant listens on an interface reachable over the tailnet. Flask can still run on loopback.
- The portfolio can later call a separate HTTPS search service. Ordinary site visitors should only reach that search service. Keep the development Flask app, DRES, Qdrant and raw data private.
