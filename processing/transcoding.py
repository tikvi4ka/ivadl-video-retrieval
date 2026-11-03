import os
import subprocess
import zipfile
import tempfile
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / '.env', override=True)

FFMPEG_PATH      = os.getenv("FFMPEG_PATH")
VIDEO_ZIP        = os.getenv("VIDEO_DIR")          
TRANSCODED_DIR   = Path(os.getenv("TRANSCODED_DIR"))  #add this to .env !



def transcode_video(input_path, output_path):
    """Shrinks one video to 480p H.264 mp4 for GUI playback."""
    cmd = [
        FFMPEG_PATH,
        "-y",
        "-i", str(input_path),
        "-vf", "scale=-2:480",   # 480p
        "-c:v", "libx264",
        "-crf", "28",            # quality (18=great, 28=decent, fine for browsing)
        "-preset", "fast",
        "-c:a", "aac",
        "-b:a", "128k",
        str(output_path)
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def already_transcoded():
    """Returns set of video IDs already done."""
    return {f.stem for f in TRANSCODED_DIR.glob("*.mp4")}


def main():
    TRANSCODED_DIR.mkdir(parents=True, exist_ok=True)
    done = already_transcoded()
    print(f"Already transcoded: {len(done)} videos")

    with zipfile.ZipFile(VIDEO_ZIP, 'r') as zip_ref:
        video_files = [f for f in zip_ref.namelist() if f.endswith(".mp4")]
        total = len(video_files)

        for idx, video_name in enumerate(video_files):
            video_id = Path(video_name).stem   #e.g. "00001"

            if video_id in done:
                print(f"[{idx+1}/{total}] Skipping {video_id} (already done)")
                continue

            print(f"[{idx+1}/{total}] Transcoding {video_id}...", end=" ", flush=True)

            output_path = TRANSCODED_DIR / f"{video_id}.mp4"

            with tempfile.TemporaryDirectory() as tmpdir:
                extracted_path = zip_ref.extract(video_name, tmpdir)
                transcode_video(extracted_path, output_path)

            print("done")

    print(f"\n Transcoded videos saved to: {TRANSCODED_DIR}")


if __name__ == "__main__":
    main()