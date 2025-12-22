#!/usr/bin/env python3
"""
Compare tracking results with ground truth positions.
"""

import cv2
import json
import numpy as np

def load_ground_truth(json_path='ground_truth.json'):
    """Load ground truth positions."""
    with open(json_path, 'r') as f:
        data = json.load(f)
    return {int(k): tuple(v) for k, v in data.items()}

def extract_tracked_positions(video_path, frame_numbers):
    """
    Extract tracked bbox positions from annotated video.
    This looks for the green bounding box in each frame.
    """
    cap = cv2.VideoCapture(video_path)
    tracked_positions = {}
    
    for frame_num in frame_numbers:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = cap.read()
        
        if not ret:
            print(f"Could not read frame {frame_num}")
            continue
        
        # Convert to HSV to find green boxes
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        
        # Green color range
        lower_green = np.array([40, 40, 40])
        upper_green = np.array([80, 255, 255])
        
        mask = cv2.inRange(hsv, lower_green, upper_green)
        
        # Find contours
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        if contours:
            # Find the largest green contour (likely the tracking box)
            largest_contour = max(contours, key=cv2.contourArea)
            x, y, w, h = cv2.boundingRect(largest_contour)
            
            # Adjust for box thickness (green rectangle is ~2-3 pixels thick)
            x += 2
            y += 2
            w -= 4
            h -= 4
            
            tracked_positions[frame_num] = (x, y, w, h)
        else:
            print(f"No tracking box found in frame {frame_num}")
    
    cap.release()
    return tracked_positions

def calculate_iou(bbox1, bbox2):
    """Calculate Intersection over Union between two bboxes."""
    x1, y1, w1, h1 = bbox1
    x2, y2, w2, h2 = bbox2
    
    # Calculate intersection
    x_left = max(x1, x2)
    y_top = max(y1, y2)
    x_right = min(x1 + w1, x2 + w2)
    y_bottom = min(y1 + h1, y2 + h2)
    
    if x_right < x_left or y_bottom < y_top:
        return 0.0
    
    intersection_area = (x_right - x_left) * (y_bottom - y_top)
    
    # Calculate union
    bbox1_area = w1 * h1
    bbox2_area = w2 * h2
    union_area = bbox1_area + bbox2_area - intersection_area
    
    return intersection_area / union_area if union_area > 0 else 0.0

def calculate_center_distance(bbox1, bbox2):
    """Calculate Euclidean distance between bbox centers."""
    x1, y1, w1, h1 = bbox1
    x2, y2, w2, h2 = bbox2
    
    center1 = (x1 + w1/2, y1 + h1/2)
    center2 = (x2 + w2/2, y2 + h2/2)
    
    distance = np.sqrt((center1[0] - center2[0])**2 + (center1[1] - center2[1])**2)
    return distance

def main():
    print("="*70)
    print("TRACKING ACCURACY ANALYSIS")
    print("="*70)
    
    # Load ground truth
    ground_truth = load_ground_truth()
    frame_numbers = sorted(ground_truth.keys())
    
    print(f"\nGround truth loaded for {len(frame_numbers)} frames: {frame_numbers}")
    
    # Extract tracked positions
    print("\nExtracting tracked positions from video...")
    tracked = extract_tracked_positions('output_accuracy_test.mp4', frame_numbers)
    
    # Compare
    print("\n" + "="*70)
    print("FRAME-BY-FRAME COMPARISON")
    print("="*70)
    
    total_iou = 0
    total_distance = 0
    count = 0
    
    for frame_num in frame_numbers:
        if frame_num not in tracked:
            print(f"\nFrame {frame_num}: TRACKING DATA MISSING")
            continue
        
        gt_bbox = ground_truth[frame_num]
        tr_bbox = tracked[frame_num]
        
        iou = calculate_iou(gt_bbox, tr_bbox)
        distance = calculate_center_distance(gt_bbox, tr_bbox)
        
        total_iou += iou
        total_distance += distance
        count += 1
        
        # Calculate centers
        gt_center = (gt_bbox[0] + gt_bbox[2]//2, gt_bbox[1] + gt_bbox[3]//2)
        tr_center = (tr_bbox[0] + tr_bbox[2]//2, tr_bbox[1] + tr_bbox[3]//2)
        
        print(f"\nFrame {frame_num}:")
        print(f"  Ground Truth: {gt_bbox}  Center: {gt_center}")
        print(f"  Tracked:      {tr_bbox}  Center: {tr_center}")
        print(f"  IoU: {iou:.3f}  (1.0 = perfect, >0.5 = good)")
        print(f"  Center Distance: {distance:.1f} pixels")
        
        if iou > 0.5:
            status = "✓ GOOD TRACKING"
        elif iou > 0.3:
            status = "⚠ MODERATE DRIFT"
        else:
            status = "✗ POOR TRACKING"
        print(f"  Status: {status}")
    
    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    
    if count > 0:
        avg_iou = total_iou / count
        avg_distance = total_distance / count
        
        print(f"\nFrames analyzed: {count}")
        print(f"Average IoU: {avg_iou:.3f}")
        print(f"Average center error: {avg_distance:.1f} pixels")
        
        if avg_iou > 0.5:
            print(f"\n✓ Overall: TRACKING IS WORKING WELL")
            print(f"  The tracker maintains good overlap with the actual drone.")
        elif avg_iou > 0.3:
            print(f"\n⚠ Overall: TRACKING HAS MODERATE DRIFT")
            print(f"  The tracker partially follows the drone but drifts off target.")
        else:
            print(f"\n✗ Overall: TRACKING IS NOT ACCURATE")
            print(f"  The tracker is not following the actual drone.")
            print(f"  It may be tracking background objects instead.")
    else:
        print("\n✗ Could not extract tracking data from video")

if __name__ == '__main__':
    main()

