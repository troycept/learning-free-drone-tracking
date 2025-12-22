#!/usr/bin/env python3
"""Quick check of tracking accuracy for frames 104-122."""

import cv2
import json
import numpy as np
import re

def extract_bbox_from_frame(frame):
    """Extract bbox by detecting the green/orange rectangle."""
    # Convert to HSV to detect green or orange
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    
    # Green mask
    lower_green = np.array([40, 40, 40])
    upper_green = np.array([80, 255, 255])
    mask_green = cv2.inRange(hsv, lower_green, upper_green)
    
    # Orange mask  
    lower_orange = np.array([10, 100, 100])
    upper_orange = np.array([25, 255, 255])
    mask_orange = cv2.inRange(hsv, lower_orange, upper_orange)
    
    mask = cv2.bitwise_or(mask_green, mask_orange)
    
    # Find contours
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if contours:
        # Get the largest rectangle contour
        largest = max(contours, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(largest)
        
        # Filter out noise (too small or too large)
        if 20 < w < 200 and 10 < h < 100:
            return (x, y, w, h)
    
    return None


# Load ground truth
with open('ground_truth_109_122.json', 'r') as f:
    gt = json.load(f)

# Open tracked video
cap = cv2.VideoCapture('output_test_full.mp4')

print("="*70)
print("ACCURACY CHECK: Frames 104-122")
print("="*70)
print()

results = []

for frame_num in range(104, 123):
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
    ret, frame = cap.read()
    
    if not ret:
        continue
    
    # Extract tracked bbox
    tracked_bbox = extract_bbox_from_frame(frame)
    
    # Get ground truth
    gt_data = gt.get(str(frame_num))
    
    if tracked_bbox and gt_data:
        gt_bbox = (gt_data['x'], gt_data['y'], gt_data['w'], gt_data['h'])
        
        # Calculate IoU
        x1 = max(tracked_bbox[0], gt_bbox[0])
        y1 = max(tracked_bbox[1], gt_bbox[1])
        x2 = min(tracked_bbox[0] + tracked_bbox[2], gt_bbox[0] + gt_bbox[2])
        y2 = min(tracked_bbox[1] + tracked_bbox[3], gt_bbox[1] + gt_bbox[3])
        
        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        union = tracked_bbox[2] * tracked_bbox[3] + gt_bbox[2] * gt_bbox[3] - intersection
        iou = intersection / union if union > 0 else 0
        
        # Center distance
        tracked_center = (tracked_bbox[0] + tracked_bbox[2]//2, tracked_bbox[1] + tracked_bbox[3]//2)
        gt_center = (gt_bbox[0] + gt_bbox[2]//2, gt_bbox[1] + gt_bbox[3]//2)
        dist = np.sqrt((tracked_center[0] - gt_center[0])**2 + 
                      (tracked_center[1] - gt_center[1])**2)
        
        status = "✓" if iou > 0.5 else "✗"
        results.append((frame_num, iou, dist))
        
        print(f"Frame {frame_num}: IoU={iou:.3f} | Dist={dist:5.1f}px | {status}")

cap.release()

print()
print("="*70)
print("SUMMARY")
print("="*70)

if results:
    ious = [r[1] for r in results]
    dists = [r[2] for r in results]
    
    successful = sum(1 for iou in ious if iou > 0.5)
    total = len(results)
    
    print(f"Success rate: {successful}/{total} ({100*successful/total:.1f}%)")
    print(f"Average IoU: {np.mean(ious):.3f}")
    print(f"Average distance: {np.mean(dists):.1f}px")
    print()
    
    if successful < total:
        print("Failed frames:")
        for frame_num, iou, dist in results:
            if iou <= 0.5:
                print(f"  Frame {frame_num}: IoU={iou:.3f}, Dist={dist:.1f}px")
else:
    print("No results to analyze")

