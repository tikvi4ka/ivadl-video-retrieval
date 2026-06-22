import os
from scenedetect import detect, ContentDetector

def merge_short_scenes(scenes, min_frames):
    """
    Find scenes shorter than min_frames and 
    absorbs them into their shortest neighbor to avoid same scene segmentation (aka micro-cuts).
    """
    if not scenes: 
        return []
        
    while True:
        # Find the absolute shortest scene in the current list
        shortest_idx = -1
        shortest_duration = float('inf')
        
        for i, (start, end) in enumerate(scenes):
            duration = end - start + 1
            if duration < shortest_duration:
                shortest_duration = duration
                shortest_idx = i
                
        # If the shortest scene is long enough (or only 1 scene left), we are done!
        if shortest_duration >= min_frames or len(scenes) <= 1:
            break
            
        idx = shortest_idx
        
        # Find the durations of the left and right neighbors
        left_dur = float('inf')
        if idx > 0:
            left_dur = scenes[idx-1][1] - scenes[idx-1][0] + 1
            
        right_dur = float('inf')
        if idx < len(scenes) - 1:
            right_dur = scenes[idx+1][1] - scenes[idx+1][0] + 1
            
        # Absorb the short scene into the shorter neighbor
        if left_dur < right_dur:
            # Merge into the left scene
            scenes[idx-1][1] = scenes[idx][1]
            scenes.pop(idx)
        else:
            # Merge into the right scene
            scenes[idx][1] = scenes[idx+1][1]
            scenes.pop(idx+1)
            
    return scenes

def segment_videos(video_list, video_dir, output_dir, threshold=27.0, min_frames=50):
    """
    Scan the list of videos and generates a .txt file
    based on semantic content changes, action shifts and camera cuts.
    """

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    for video_name in video_list:
        video_path = os.path.join(video_dir, video_name)
        if not os.path.exists(video_path):
            print(f"⚠️ Video not found: {video_path}")
            continue

        print(f"\n🎬 Segmenting {video_name}...")
        
        scene_list = detect(video_path, ContentDetector(threshold=threshold))
        
        # Exract the start and end frames for each detected scene
        raw_scenes = []
        for scene in scene_list:
            raw_scenes.append([scene[0].get_frames(), scene[1].get_frames() - 1])
            
        # -Merge short scenes
        cleaned_scenes = merge_short_scenes(raw_scenes, min_frames)
        
        output_file = os.path.join(output_dir, f"{video_name}.scenes.txt")
        
        with open(output_file, 'w') as f:
            for start_frame, end_frame in cleaned_scenes:
                f.write(f"{start_frame} {end_frame}\n")
                
        print(f"  ✅ Cleaned and saved {len(cleaned_scenes)} perfect scenes to {output_file}")

if __name__ == "__main__":
    
    # --- CONFIGURATION ---
    VIDEO_DIRECTORY = r"V3C1_200" 
    OUTPUT_DIRECTORY = "./new_perfect_scenes"
    
    VIDEOS_TO_FIX = [
            "00022.mp4",
            "00024.mp4",
            "00054.mp4",
            "00057.mp4",
            "00081.mp4",
            "00116.mp4",
            "00121.mp4",
            "00138.mp4",
            "00192.mp4",
            "00195.mp4",
            "00196.mp4",
            "00146.mp4",
            "00009.mp4",
            "00014.mp4",
            "00021.mp4",
            "00025.mp4",
            "00029.mp4",
            "00045.mp4",
            "00062.mp4",
            "00067.mp4",
            "00070.mp4",
            "00074.mp4",
            "00075.mp4",
            "00097.mp4",
            "00105.mp4",
            "00108.mp4",
            "00113.mp4",
            "00117.mp4",
            "00136.mp4",
            "00142.mp4",
            "00149.mp4",
            "00173.mp4",
            "00189.mp4",
            "00190.mp4",
            "00191.mp4",
            "00200.mp4",
            "00201.mp4",
            "00202.mp4",
            "00203.mp4",
            "00204.mp4",
    ]
    
    # Threshold to determine how strict the semantic split is
    DETECTION_SENSITIVITY = 10
    
    # Absolute minimum scene length in frames. 
    # Example: At 25fps, a value of 50 means no scene can be shorter than 2 seconds.
    # Any micro-cut shorter than this will be seamlessly absorbed.
    MIN_SCENE_FRAMES = 50 
    
    segment_videos(VIDEOS_TO_FIX, VIDEO_DIRECTORY, OUTPUT_DIRECTORY, threshold=DETECTION_SENSITIVITY, min_frames=MIN_SCENE_FRAMES)