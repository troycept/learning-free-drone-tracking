#!/usr/bin/env python3
"""
Detect camera motion/jolts in video to identify when tracker should be re-initialized.
"""

import cv2
import numpy as np
import sys

def detect_camera_motion(video_path, threshold=15.0):
    """
    Detect frames with significant camera motion.
    
    Args:
        video_path: Path to video
        threshold: Motion threshold (higher = only detect large jolts)
    
    Returns:
        List of (frame_number, motion_magnitude) for frames with jolts
    """
    cap = cv2.VideoCapture(video_path)
    
    ret, prev_frame = cap.read()
    if not ret:
        return []
    
    prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
    
    camera_jolts = []
    frame_num = 1
    
    print("Analyzing camera motion...")
    print("="*60)
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Calculate optical flow (detect motion)
        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, gray, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0
        )
        
        # Calculate magnitude of motion
        magnitude = np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)
        avg_magnitude = np.mean(magnitude)
        max_magnitude = np.max(magnitude)
        
        # Detect sudden camera motion (jolt)
        if avg_magnitude > threshold:
            camera_jolts.append((frame_num, avg_magnitude, max_magnitude))
            print(f"Frame {frame_num:4d}: CAMERA JOLT detected (avg motion: {avg_magnitude:.1f})")
        
        prev_gray = gray
        frame_num += 1
        
        if frame_num % 100 == 0:
            print(f"  Processed {frame_num} frames...")
    
    cap.release()
    
    print("\n" + "="*60)
    print(f"Analysis complete: {len(camera_jolts)} camera jolts detected")
    
    return camera_jolts


def suggest_reinit_points(camera_jolts, ground_truth_frames):
    """Suggest frames where tracker should be re-initialized."""
    print("\n" + "="*60)
    print("RE-INITIALIZATION RECOMMENDATIONS")
    print("="*60)
    
    if not camera_jolts:
        print("\nNo significant camera jolts detected.")
        print("The tracking drift is likely due to:")
        print("  - Small target size (drone ~60x40 pixels)")
        print("  - Similar background textures")
        print("  - Gradual drift accumulation")
        return
    
    print(f"\nDetected {len(camera_jolts)} camera motion events.")
    print("\nSuggested re-initialization points:")
    
    for i, (frame_num, avg_mag, max_mag) in enumerate(camera_jolts[:10], 1):
        print(f"  {i}. Frame {frame_num}: motion magnitude {avg_mag:.1f}")
        print(f"     → Re-detect drone and reinitialize tracker here")
    
    if len(camera_jolts) > 10:
        print(f"  ... and {len(camera_jolts) - 10} more")
    
    print("\nFor production implementation:")
    print("  1. Detect camera jolt using optical flow")
    print("  2. Trigger re-detection (would use YOLO in production)")
    print("  3. Re-initialize tracker with new bounding box")
    print("  4. Continue tracking until next jolt")


def analyze_tracking_failure(ground_truth_frames, camera_jolts):
    """Analyze if tracking failure correlates with camera motion."""
    print("\n" + "="*60)
    print("TRACKING FAILURE ANALYSIS")
    print("="*60)
    
    # Check if jolts occurred before tracking failures
    jolt_frames = [f for f, _, _ in camera_jolts]
    
    print("\nGround truth frames analyzed: ", ground_truth_frames)
    print(f"Camera jolts detected at frames: {jolt_frames[:20]}")
    
    # Check correlation
    failure_after_jolt = False
    for jolt_frame in jolt_frames:
        if jolt_frame < 100:  # Before first tracking failure
            failure_after_jolt = True
            break
    
    print("\nConclusion:")
    if failure_after_jolt:
        print("  ✓ Camera motion likely contributed to tracking failure")
        print("  → Re-initialization after jolts would improve performance")
    else:
        print("  ℹ Tracking drift occurred gradually, not due to sudden jolts")
        print("  → Main issue: small target + similar background")
        print("  → Re-detection every N frames (e.g., 50-100) would help")


def main():
    if len(sys.argv) < 2:
        print("Usage: python detect_camera_motion.py <video_path> [threshold]")
        sys.exit(1)
    
    video_path = sys.argv[1]
    threshold = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
    
    print("="*60)
    print("CAMERA MOTION DETECTION")
    print("="*60)
    print(f"Video: {video_path}")
    print(f"Threshold: {threshold} (higher = only large jolts)\n")
    
    # Detect camera jolts
    camera_jolts = detect_camera_motion(video_path, threshold)
    
    # Load ground truth if available
    try:
        import json
        with open('ground_truth.json', 'r') as f:
            ground_truth = json.load(f)
        ground_truth_frames = sorted([int(k) for k in ground_truth.keys()])
    except:
        ground_truth_frames = [0, 100, 200, 300]
    
    # Suggest re-init points
    suggest_reinit_points(camera_jolts, ground_truth_frames)
    
    # Analyze failure correlation
    analyze_tracking_failure(ground_truth_frames, camera_jolts)
    
    # Save results
    results = {
        'camera_jolts': [(int(f), float(m), float(mx)) for f, m, mx in camera_jolts],
        'threshold': threshold,
        'total_jolts': len(camera_jolts)
    }
    
    import json
    with open('camera_motion_analysis.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\n✓ Saved analysis to: camera_motion_analysis.json")


if __name__ == '__main__':
    main()

