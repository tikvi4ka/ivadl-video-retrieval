# Content-Based Video Retrieval

Search for a shot by describing it in natural language. The Flask API runs two searches against Qdrant. SigLIP compares the query with keyframes, and MiniLM compares it with shot descriptions. The browser shows both rankings and seeks to the selected result.

## Repository map

| Path | Purpose |
| --- | --- |
| `server.py`, `search.py` | Flask routes and retrieval |
| `index.html`, `results.html`, `submitted.html`, `script.js`, `style.css` | Original browser interface |
| `backend/create_collection.py`, `embed_keyframes.py`, `embed_text_metadata.py` | Initial collection creation and indexing |
| `Scenes/`, `fps_data.json`, `text_metadata.jsonl` | Scene boundaries, frame rates and descriptions |
| `sceneSegmenter.py`, `data_processing.ipynb`, `TextMetadataCreation/`, `transcoding.py` | Offline media preparation |
| `reembed_resegmented.py` | Replace embeddings for resegmented videos in an existing index |
| `dres/`, `vqa.py` | Competition submissions and optional visual question answering |

## Run on one laptop

Start in a full checkout of the repository. Use Python 3.12. If you have the working presentation environment, reuse its Qdrant server and Python environment when possible.

1. Copy `.env.example` to `.env`. Set `VIDEO_DIR` to the folder containing files such as `00001.mp4` and `FRAMES_DIR` to the folder containing files such as `00001/shot_001_f0025.jpg`. Keep the IDs and scene boundaries aligned with the indexed media. Use absolute paths if the folders are elsewhere on the laptop.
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
4. Start the backend with `python server.py`. In a second terminal from the repository root, start the frontend with `python -m http.server 8080 --bind 127.0.0.1`, then open `http://127.0.0.1:8080`. The original JavaScript sends requests to `http://localhost:5000`. If Flask reports port 5000 in use on macOS, check whether AirPlay Receiver is using it.
5. Search for a known scene. Check that both rankings load, the thumbnails show, and clicking a result plays the expected shot. Competition features use DRES credentials. To use optional visual question answering, install `anthropic` and set `ANTHROPIC_API_KEY` and a vision model available to your account.

### Rebuild only if the collections are missing

For a new, empty Qdrant instance, install Docker and run the following. If the presentation instance still exists, use its existing server or restore its snapshots using a compatible Qdrant version.

```sh
docker run -d --name retrieval-qdrant -p 127.0.0.1:6333:6333 \
  -v retrieval-qdrant-data:/qdrant/storage qdrant/qdrant
python backend/create_collection.py
python embed_keyframes.py
python embed_text_metadata.py
```

The indexing commands require extracted frames and the shot descriptions. The extraction notebook currently contains machine-specific paths for the video archive, scenes, output directory and FFmpeg. Check those settings before running it. For fresh clips, generate new scene boundaries, FPS metadata, extracted frames and descriptions, then index into a separate pair of collections. Check the offline scripts' input paths and install their additional tools as needed. FFmpeg is required for extraction/transcoding, PySceneDetect for scene detection, and Ollama for generating descriptions with the existing script.

### When to use Tailscale

- One laptop running Flask, Qdrant and the browser can use loopback for everything.
- If Flask runs on one computer and the old Qdrant instance stays on another, both computers need access to the same private network. If using Tailscale, set `QDRANT_URL` to the Qdrant machine's tailnet address and make sure Qdrant listens on an interface reachable over the tailnet. Flask can still run on loopback.
- The portfolio can later call a separate HTTPS search service. Ordinary site visitors should only reach that search service. Keep the development Flask app, DRES, Qdrant and raw data private.
