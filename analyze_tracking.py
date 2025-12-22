#!/usr/bin/env python3
"""
Analyze tracking performance by extracting key frames.
"""

import cv2
import sys

def extract_frames(video_path, output_prefix='frame', num_samples=12):
    """Extract evenly spaced frames from video."""
    cap = cv2.VideoCapture(video_path)
    
    if not cap.isOpened():
        print(f"Error: Could not open {video_path}")
        return
    
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    
    print(f"Video: {video_path}")
    print(f"Total frames: {total_frames}")
    print(f"FPS: {fps}")
    print(f"Duration: {total_frames/fps:.1f} seconds")
    print(f"\nExtracting {num_samples} frames...\n")
    
    # Calculate frame indices to extract
    frame_indices = []
    for i in range(num_samples):
        frame_idx = int((i / (num_samples - 1)) * (total_frames - 1))
        frame_indices.append(frame_idx)
    
    extracted = []
    
    for idx in frame_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        
        if ret:
            filename = f"{output_prefix}_{idx:04d}.jpg"
            cv2.imwrite(filename, frame)
            time_sec = idx / fps
            print(f"✓ Frame {idx:4d} ({time_sec:5.1f}s) -> {filename}")
            extracted.append((idx, filename, time_sec))
        else:
            print(f"✗ Failed to read frame {idx}")
    
    cap.release()
    print(f"\n✓ Extracted {len(extracted)} frames")
    return extracted

if __name__ == '__main__':
    video = sys.argv[1] if len(sys.argv) > 1 else 'output_tracked.mp4'
    extract_frames(video)

