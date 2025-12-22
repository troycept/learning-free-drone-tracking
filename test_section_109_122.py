#!/usr/bin/env python3
"""
Test tracking performance specifically on frames 109-122.
Start with ground truth bbox at frame 109 and track forward.
"""

import cv2
import json
import numpy as np
import sys

# Import from track_with_redetection
sys.path.insert(0, '.')
from track_with_redetection import SmartTracker, detect_camera_motion

def test_section(video_path, ground_truth_path, start_frame=109):
    """Test tracking on specific section."""
    
    # Load ground truth
    with open(ground_truth_path, 'r') as f:
        ground_truth = json.load(f)
    
    # Get initial bbox from ground truth
    initial_bbox_dict = ground_truth[str(start_frame)]
    initial_bbox = (
        initial_bbox_dict['x'],
        initial_bbox_dict['y'],
        initial_bbox_dict['w'],
        initial_bbox_dict['h']
    )
    
    print("="*70)
    print(f"TESTING FRAMES {start_frame}-122 WITH GROUND TRUTH")
    print("="*70)
    print(f"Starting bbox at frame {start_frame}: {initial_bbox}")
    print()
    
    # Open video
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    
    ret, frame = cap.read()
    if not ret:
        print("Error reading video")
        return
    
    # Initialize tracker
    tracker = SmartTracker('csrt')
    if not tracker.init(frame, initial_bbox):
        print("Failed to initialize tracker")
        return
    
    prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # Track through the section
    results = {}
    frame_num = start_frame
    
    while frame_num <= 122:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_num += 1
        current_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect camera motion
        motion = detect_camera_motion(prev_gray, current_gray)
        
        # Track
        success, bbox, quality, needs_redetect = tracker.update(frame)
        
        # Get ground truth for this frame
        gt = ground_truth.get(str(frame_num))
        
        if success and bbox and gt:
            # Calculate IoU
            gt_bbox = (gt['x'], gt['y'], gt['w'], gt['h'])
            
            # IoU calculation
            x1 = max(bbox[0], gt_bbox[0])
            y1 = max(bbox[1], gt_bbox[1])
            x2 = min(bbox[0] + bbox[2], gt_bbox[0] + gt_bbox[2])
            y2 = min(bbox[1] + bbox[3], gt_bbox[1] + gt_bbox[3])
            
            intersection = max(0, x2 - x1) * max(0, y2 - y1)
            union = bbox[2] * bbox[3] + gt_bbox[2] * gt_bbox[3] - intersection
            iou = intersection / union if union > 0 else 0
            
            # Center distance
            tracked_center = (bbox[0] + bbox[2]//2, bbox[1] + bbox[3]//2)
            gt_center = (gt['x'] + gt['w']//2, gt['y'] + gt['h']//2)
            center_dist = np.sqrt(
                (tracked_center[0] - gt_center[0])**2 +
                (tracked_center[1] - gt_center[1])**2
            )
            
            results[frame_num] = {
                'tracked_bbox': bbox,
                'gt_bbox': gt_bbox,
                'iou': iou,
                'center_dist': center_dist,
                'quality': quality,
                'motion': motion,
                'needs_redetect': needs_redetect
            }
            
            # Print real-time results
            status = "✓ GOOD" if iou > 0.5 else "✗ LOST"
            print(f"Frame {frame_num}: IoU={iou:.3f} | Dist={center_dist:.1f}px | "
                  f"Q={quality:.2f} | Motion={motion:.1f} | {status}")
            
            if needs_redetect:
                print(f"           ⚠ Tracker says needs re-detection")
        
        else:
            print(f"Frame {frame_num}: ✗ TRACKING FAILED")
            results[frame_num] = {'failed': True}
        
        prev_gray = current_gray
    
    cap.release()
    
    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    
    successful = sum(1 for r in results.values() if 'iou' in r and r['iou'] > 0.5)
    total = len(results)
    
    print(f"Frames tracked successfully: {successful}/{total} ({100*successful/total:.1f}%)")
    
    if results:
        ious = [r['iou'] for r in results.values() if 'iou' in r]
        if ious:
            print(f"Average IoU: {np.mean(ious):.3f}")
            print(f"Min IoU: {np.min(ious):.3f}")
        
        dists = [r['center_dist'] for r in results.values() if 'center_dist' in r]
        if dists:
            print(f"Average center distance: {np.mean(dists):.1f}px")
            print(f"Max center distance: {np.max(dists):.1f}px")
    
    # Identify where it fails
    print("\nFrames where IoU < 0.5 (tracker lost):")
    for frame_num, result in results.items():
        if 'iou' in result and result['iou'] < 0.5:
            print(f"  Frame {frame_num}: IoU={result['iou']:.3f}, Dist={result['center_dist']:.1f}px")
    
    return results


if __name__ == "__main__":
    results = test_section("video.mp4", "ground_truth_109_122.json", start_frame=109)

