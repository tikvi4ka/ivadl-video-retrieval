import os
import json
import cv2

def extract_fps_from_videos(video_dir, output_file):
    fps_data = {}
    
    # Check if the directory exists
    if not os.path.exists(video_dir):
        print(f"Error: The directory '{video_dir}' does not exist.")
        return

    # Get a list of all mp4 files in the directory
    video_files = [f for f in os.listdir(video_dir) if f.endswith('.mp4')]
    total_videos = len(video_files)
    
    print(f"Found {total_videos} videos. Starting extraction...")

    for idx, filename in enumerate(video_files, 1):
        filepath = os.path.join(video_dir, filename)
        
        # The video ID is the filename without the .mp4 extension (e.g., "00001")
        video_id = os.path.splitext(filename)[0]
        
        # Open the video file with OpenCV
        cap = cv2.VideoCapture(filepath)
        
        if not cap.isOpened():
            print(f"Warning: Could not open {filename}. Skipping...")
            continue
            
        # Extract the FPS
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps_data[video_id] = fps
        
        cap.release()
        if idx % 20 == 0 or idx == total_videos:
            print(f"Processed {idx}/{total_videos} videos...")

    with open(output_file, 'w') as f:
        json.dump(fps_data, f, indent=4)
        
    print(f"\nSuccess! FPS data for {len(fps_data)} videos saved to '{output_file}'.")

if __name__ == "__main__":
    VIDEO_DIRECTORY = r"V3C1_200" 
    OUTPUT_FILE = "fps_data.json"   
    extract_fps_from_videos(VIDEO_DIRECTORY, OUTPUT_FILE)