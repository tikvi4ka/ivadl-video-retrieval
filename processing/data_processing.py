"""Extract representative JPEGs using the project's existing shot boundaries."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory


def read_segments(path):
    segments = []
    for line_number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            start, end = map(int, line.split())
            if start < 0 or end < start:
                raise ValueError
        except ValueError:
            raise ValueError(f"{path}:{line_number}: expected two ordered frame numbers") from None
        segments.append((start, end))
    if not segments:
        raise ValueError(f"{path}: no shot boundaries")
    return segments


def keyframes(segments):
    for shot_id, (start, end) in enumerate(segments, start=1):
        span = end - start
        for frame in sorted({round(start + span / 6), (start + end) // 2,
                             round(start + span * 5 / 6)}):
            yield frame, f"shot_{shot_id:03d}_f{frame:04d}.jpg"


def extract_video(video, segments, destination, cv2):
    targets = sorted(keyframes(segments))
    expected = {filename for _, filename in targets}
    if any(path.name not in expected for path in destination.glob("shot_*_f*.jpg")):
        raise ValueError(f"{destination}: existing frames differ from these boundaries. Use a fresh output directory.")
    capture = cv2.VideoCapture(str(video))
    try:
        if not capture.isOpened():
            raise ValueError(f"Cannot open {video}")
        frame_number = -1
        with TemporaryDirectory(dir=destination.parent) as temporary:
            staged = Path(temporary)
            for target, filename in targets:
                while frame_number < target:
                    if not capture.grab():
                        raise ValueError(f"{video}: cannot reach frame {target}")
                    frame_number += 1
                ok, image = capture.retrieve()
                if not ok or not cv2.imwrite(str(staged / filename), image):
                    raise ValueError(f"{video}: could not extract frame {target}")
            destination.mkdir(exist_ok=True)
            for _, filename in targets:
                (staged / filename).replace(destination / filename)
    finally:
        capture.release()
    return len(targets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", required=True, type=Path, help="Directory of unpacked MP4s")
    parser.add_argument("--scenes", required=True, type=Path, help="Directory of *.mp4.scenes.txt files")
    parser.add_argument("--output", required=True, type=Path, help="Directory for extracted JPEGs")
    args = parser.parse_args()

    videos = sorted(path for path in args.videos.glob("*.mp4") if path.is_file())
    if not videos:
        parser.error(f"No MP4 files found in {args.videos}")

    import cv2

    try:
        jobs = [
            (video, read_segments(args.scenes / f"{video.name}.scenes.txt"))
            for video in videos
        ]
        args.output.mkdir(parents=True, exist_ok=True)
        for video, segments in jobs:
            count = extract_video(video, segments, args.output / video.stem, cv2)
            print(f"{video.name}: wrote {count} keyframes from {len(segments)} shots")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
