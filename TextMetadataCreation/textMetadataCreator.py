import os
import json
import re
import ollama

def parse_filename(filename):
    """Extracts shot ID (001) and frame ID (0025)"""
    match = re.search(r'shot_(\d+)_f(\d+)\.jpg', filename)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None, None

def clean_llm_json(response_text):
    """
    STRICT JSON CLEANER: Uses regex to find the JSON block.
    Checks for all 7 required keys.
    """
    match = re.search(r'\{.*\}', response_text, re.DOTALL)
    if not match:
        raise ValueError("No JSON brackets found in AI response.")
        
    parsed_json = json.loads(match.group(0))
    
    # Check that ALL 7 required keys exist and are not empty
    required_keys = [
        "part_1_desc", "part_2_desc", "part_3_desc", 
        "scene_description", "action", "objects", "setting"
    ]
    for key in required_keys:
        if key not in parsed_json or not str(parsed_json[key]).strip():
            raise ValueError(f"AI forgot or left empty the key: '{key}'")
            
    return parsed_json
    

def process_video_directory(frames_dir, scenes_dir, fps_data, output_file):
    with open(output_file, 'w', encoding='utf-8') as out_f:
        
        for video_id in sorted(os.listdir(frames_dir)):
            video_path = os.path.join(frames_dir, video_id)
            if not os.path.isdir(video_path):
                continue
                
            fps = fps_data.get(video_id, 25.0)
            
            print(f"\n==================================================")
            print(f"🎬 STARTING VIDEO: {video_id} (FPS: {fps})")
            print(f"==================================================")
            
            scenes_file = os.path.join(scenes_dir, f"{video_id}.mp4.scenes.txt")
            true_boundaries = []
            
            if os.path.exists(scenes_file):
                with open(scenes_file, 'r') as f:
                    for line in f:
                        if line.strip():
                            true_boundaries.append(list(map(int, line.split())))
            else:
                print(f"⚠️ Warning: Missing {scenes_file}. Skipping video.")
                continue

            shots = {}
            for img_file in os.listdir(video_path):
                if not img_file.endswith('.jpg'): 
                    continue 
                s_id, f_id = parse_filename(img_file)
                if s_id:
                    shots.setdefault(s_id, []).append((f_id, img_file))

            print(f"📁 Found {len(shots)} shots. Beginning extraction...\n")

            for s_id in sorted(shots.keys()):
                frames = sorted(shots[s_id])
                img_paths = [os.path.join(video_path, f[1]) for f in frames]
                
                # Math for DRES
                if (s_id - 1) < len(true_boundaries):
                    start_frame, end_frame = true_boundaries[s_id - 1]
                else:
                    print(f"  ⚠️ Skipping Shot {s_id:03d} (Out of bounds in scenes.txt)")
                    continue
                
                print(f"  📸 Shot {s_id:03d} (Frames {start_frame}-{end_frame}) | Generating... ", end="", flush=True)
                
                # UNIVERSAL, DATASET-AGNOSTIC PROMPT
                prompt = f"""
                You are a highly literal, objective video annotator. Analyze these three sequential frames from a video clip (Start, Middle, End).
                
                CRITICAL RULES:
                1. NEVER use the words: "frame", "image", "shot", "scene", "camera", "captures", "portrays", "opens", or "ends".
                2. Stick to literal physical actions, objects, and clear human interactions (e.g., 'conversing'). Do not invent complex backstories or guess hidden emotions.
                3. Keep the descriptions incredibly short, precise, and to-the-point.
                4. ANTI-HALLUCINATION: Only list objects and colors you see with 100% certainty. Do not guess.
                5. TEXT EXTRACTION: If there are prominent words, titles, or logos overlaid on the video, you MUST extract them.
                
                Return ONLY valid JSON:
                {{
                    "part_1_desc": "Short, literal description of the first moment. (If action is slow/continuous, just state the ongoing situation).",
                    "part_2_desc": "Short, literal description of the second moment.",
                    "part_3_desc": "Short, literal description of the third moment.",
                    "scene_description": "One concise, factual summary sentence of the overall physical action, state, or interaction.",
                    "action": "A 2-4 word phrase describing the main action (e.g., 'doing a wheelie', 'conversing', 'swimming fast', 'panning landscape').",
                    "objects": "Comma-separated list of primary, VERIFIED objects (e.g., 'man, white shirt, elevator doors, sea turtle, speedboat').",
                    "on_screen_text": "Any prominent text written directly on the screen (e.g., 'Waterfowl Association', 'Boostpower'). Leave blank if none.",
                    "setting": "Short phrase describing the environment (e.g., 'indoor elevator', 'underwater reef', 'outdoor lake')."
                }}
                """
                
                # --- THE 10-STRIKE RETRY LOOP ---
                max_retries = 10
                success = False
                metadata = {}
                
                for attempt in range(max_retries):
                    try:
                        # Call LLaVA (Forced JSON mode)
                        response = ollama.chat(model='llava', format='json', messages=[
                            {'role': 'user', 'content': prompt, 'images': img_paths}
                        ])
                        
                        # Try to clean and validate it. If this fails, it jumps to 'except'
                        metadata = clean_llm_json(response['message']['content'])
                        
                        # If we reach this line, it worked perfectly!
                        if attempt == 0:
                            print("✅ Success!")
                        else:
                            print(f"✅ Success on retry {attempt + 1}!")
                            
                        success = True
                        break # Break out of the retry loop
                        
                    except Exception as e:
                        # Erase the current terminal line and print the retry warning
                        print(f"\r  📸 Shot {s_id:03d} | ⚠️ Attempt {attempt + 1} failed ({e}). Retrying... ", end="", flush=True)
                
                # If all 10 attempts failed, use a safe empty fallback so the script doesn't crash
                if not success:
                    print("\n     ❌ All retries failed. Using empty fallback.")
                    metadata = {
                        "part_1_desc": "AI failed to process.",
                        "part_2_desc": "AI failed to process.",
                        "part_3_desc": "AI failed to process.",
                        "scene_description": "AI failed to process.",
                        "action": "unknown",
                        "objects": "unknown",
                        "setting": "unknown"
                    }
                
                # --- CALCULATE MILLISECONDS FOR OVERALL SHOT AND 3 SUB-PARTS ---
                start_ms = int((start_frame / fps) * 1000)
                end_ms = int((end_frame / fps) * 1000)
                
                # Math: Split the length of the scene into strict thirds
                scene_length_frames = end_frame - start_frame
                p1_end_frame = start_frame + (scene_length_frames / 3.0)
                p2_end_frame = start_frame + (2.0 * scene_length_frames / 3.0)
                
                part_1_end_ms = int((p1_end_frame / fps) * 1000)
                part_2_end_ms = int((p2_end_frame / fps) * 1000)

                # Package final output and save
                final_payload = {
                    "video_id": video_id,
                    "shot_id": f"{s_id:03d}",
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "sub_shots": {
                        "part_1": {"start_ms": start_ms, "end_ms": part_1_end_ms},
                        "part_2": {"start_ms": part_1_end_ms, "end_ms": part_2_end_ms},
                        "part_3": {"start_ms": part_2_end_ms, "end_ms": end_ms}
                    },
                    "metadata": metadata
                }
                
                out_f.write(json.dumps(final_payload) + '\n')
                out_f.flush() 

    print("\n🎉 ALL VIDEOS PROCESSED! Database generation complete!")

if __name__ == "__main__":
    FRAMES_DIRECTORY = "./extracted_frames" 
    SCENES_DIRECTORY = r"V3C1_200/scenes_v3c1_200" 
    FPS_JSON_FILE = "fps_data.json"
    OUTPUT_JSONL_FILE = "text_metadata.jsonl"
    
    if not os.path.exists(FPS_JSON_FILE):
        print(f"❌ Error: Cannot find '{FPS_JSON_FILE}'.")
    else:
        with open(FPS_JSON_FILE, 'r') as f:
            video_fps_data = json.load(f)
            
        process_video_directory(FRAMES_DIRECTORY, SCENES_DIRECTORY, video_fps_data, OUTPUT_JSONL_FILE)