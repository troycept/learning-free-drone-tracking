#!/usr/bin/env python3
"""
Mark ground truth bounding boxes for frames 109-122.
Simple tool to collect accurate drone positions.
"""

import cv2
import json
import sys

def mark_ground_truth(video_path, frames_to_mark):
    """Mark ground truth for specific frames."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video {video_path}")
        return
    
    # Determine output filename based on frame range
    min_frame = min(frames_to_mark)
    max_frame = max(frames_to_mark)
    output_file = f"ground_truth_{min_frame}_{max_frame}.json"
    
    # Load existing ground truth if available
    ground_truth = {}
    try:
        with open(output_file, 'r') as f:
            ground_truth = json.load(f)
            print(f"Loaded {len(ground_truth)} existing ground truth boxes from {output_file}")
    except FileNotFoundError:
        print(f"Creating new ground truth file: {output_file}")
        pass
    
    # Filter out already marked frames
    frames_need_marking = [f for f in frames_to_mark if str(f) not in ground_truth]
    
    print("="*60)
    print(f"GROUND TRUTH MARKING - Frames {min_frame}-{max_frame}")
    print("="*60)
    
    if not frames_need_marking:
        print("\n✓ All frames already marked!")
        return ground_truth
    
    print(f"\nFrames to mark: {frames_need_marking}")
    print("\nInstructions:")
    print("  1. Click and drag to draw bounding box around the drone")
    print("  2. Press SPACE to confirm and move to next frame")
    print("  3. Press 'r' to reset current frame")
    print("  4. Press 'q' to quit and save")
    print("  5. Press 's' to skip current frame")
    print("="*60)
    
    # Read frames sequentially (more reliable than seeking)
    current_frame = 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    
    for frame_num in frames_need_marking:
        # Read up to the target frame
        while current_frame < frame_num:
            ret = cap.grab()
            if not ret:
                break
            current_frame += 1
        
        # Now read the actual frame
        ret, frame = cap.read()
        current_frame += 1
        
        if not ret:
            print(f"Error: Could not read frame {frame_num}")
            continue
        
        # Let user draw bbox
        print(f"\n>>> Frame {frame_num}: Draw bounding box around the drone")
        
        bbox = cv2.selectROI(f"Frame {frame_num} - Mark Drone Location", 
                            frame, 
                            fromCenter=False, 
                            showCrosshair=True)
        
        cv2.destroyAllWindows()
        
        # Check if user drew a valid box
        if bbox[2] > 0 and bbox[3] > 0:
            ground_truth[str(frame_num)] = {
                'x': int(bbox[0]),
                'y': int(bbox[1]),
                'w': int(bbox[2]),
                'h': int(bbox[3])
            }
            print(f"    ✓ Marked: ({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]})")
        else:
            print(f"    ⊗ Skipped frame {frame_num}")
    
    cap.release()
    
    # Save to JSON (update the file in place)
    with open(output_file, 'w') as f:
        json.dump(ground_truth, f, indent=2, sort_keys=True)
    
    print("\n" + "="*60)
    print(f"✓ Saved {len(ground_truth)} ground truth boxes to: {output_file}")
    print("="*60)
    
    return ground_truth


if __name__ == "__main__":
    import sys
    
    video_path = "video.mp4"
    
    # Check if user provided frame range
    if len(sys.argv) > 1:
        # User provided custom frames
        frames_to_mark = [int(f) for f in sys.argv[1].split(',')]
    else:
        # Default: frames 495-505
        frames_to_mark = list(range(495, 506))
    
    print(f"\nMarking frames: {frames_to_mark}")
    print("\nStarting ground truth marking...")
    mark_ground_truth(video_path, frames_to_mark)

