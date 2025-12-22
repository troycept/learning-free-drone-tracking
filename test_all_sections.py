#!/usr/bin/env python3
"""Test all problematic sections against ground truth."""

import cv2
import json
import numpy as np

def extract_bbox_from_frame(frame):
    """Extract bbox by detecting colored rectangle."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.bitwise_or(
        cv2.inRange(hsv, np.array([40, 40, 40]), np.array([80, 255, 255])),
        cv2.inRange(hsv, np.array([10, 100, 100]), np.array([25, 255, 255]))
    )
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if contours:
        largest = max(contours, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(largest)
        if 20 < w < 200 and 10 < h < 100:
            return (x, y, w, h)
    return None

def check_section(video_path, gt_dict, start, end):
    """Check accuracy for a frame range."""
    cap = cv2.VideoCapture(video_path)
    
    # Skip to start
    for i in range(start):
        cap.grab()
    
    results = []
    for frame_num in range(start, end+1):
        ret, frame = cap.read()
        if not ret:
            break
        
        tracked_bbox = extract_bbox_from_frame(frame)
        gt_data = gt_dict.get(str(frame_num))
        
        if tracked_bbox and gt_data:
            tracked_center = (tracked_bbox[0] + tracked_bbox[2]//2, 
                            tracked_bbox[1] + tracked_bbox[3]//2)
            gt_center = (gt_data['x'] + gt_data['w']//2, 
                        gt_data['y'] + gt_data['h']//2)
            
            dist = np.sqrt((tracked_center[0] - gt_center[0])**2 + 
                          (tracked_center[1] - gt_center[1])**2)
            
            results.append((frame_num, dist, dist < 50))
    
    cap.release()
    return results

def main(video_path):
    # Load all ground truth
    gt_104_122 = json.load(open('ground_truth_109_122.json'))
    gt_495_505 = json.load(open('ground_truth_495_505.json'))
    gt_565_575 = json.load(open('ground_truth_565_575.json'))
    
    print("="*80)
    print(f"COMPREHENSIVE TEST: {video_path}")
    print("="*80)
    print()
    
    sections = [
        ("104-122", gt_104_122, 104, 122),
        ("495-505", gt_495_505, 495, 505),
        ("565-575", gt_565_575, 565, 575)
    ]
    
    overall_success = 0
    overall_total = 0
    
    for name, gt_dict, start, end in sections:
        print(f"Section {name}:")
        print("-"*80)
        
        results = check_section(video_path, gt_dict, start, end)
        
        for frame_num, dist, success in results:
            status = '✓' if success else '✗'
            print(f"  Frame {frame_num}: Dist={dist:5.1f}px {status}")
        
        success_count = sum(1 for _, _, s in results if s)
        total = len(results)
        pct = 100 * success_count / total if total > 0 else 0
        
        print(f"  Success: {success_count}/{total} ({pct:.1f}%)")
        print()
        
        overall_success += success_count
        overall_total += total
    
    print("="*80)
    overall_pct = 100 * overall_success / overall_total if overall_total > 0 else 0
    print(f"OVERALL: {overall_success}/{overall_total} ({overall_pct:.1f}%)")
    print("="*80)
    
    return overall_pct

if __name__ == "__main__":
    import sys
    video = sys.argv[1] if len(sys.argv) > 1 else "output_final_test.mp4"
    pct = main(video)
    sys.exit(0 if pct >= 90 else 1)

