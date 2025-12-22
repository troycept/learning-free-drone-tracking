#!/usr/bin/env python3
"""
Smart Drone Tracking with Automatic Re-initialization Detection

This improves on basic tracking by:
1. Monitoring tracking quality (response strength)
2. Detecting camera motion
3. Automatically identifying when re-initialization is needed
4. Either prompting user OR using previous ground truth (for testing)

This simulates a production system where YOLO would re-detect the drone.
"""

import cv2
import argparse
import time
import sys
import json
import numpy as np
from pathlib import Path


class SmartDroneTracker:
    """Tracker with quality monitoring and drift detection."""
    
    def __init__(self, tracker_type='csrt'):
        self.tracker_type = tracker_type
        self.tracker = None
        self.initialized = False
        self.quality_history = []
        self.bbox_history = []
        
    def _create_tracker(self):
        if self.tracker_type == 'csrt':
            return cv2.TrackerCSRT_create()
        elif self.tracker_type == 'kcf':
            return cv2.TrackerKCF_create()
        elif self.tracker_type == 'mosse':
            return cv2.legacy.TrackerMOSSE_create()
    
    def init(self, frame, bbox):
        try:
            self.tracker = self._create_tracker()
            result = self.tracker.init(frame, bbox)
            self.initialized = (result is None or result is True)
            if self.initialized:
                self.bbox_history = [bbox]
                self.quality_history = [1.0]
            return self.initialized
        except Exception as e:
            print(f"Error: {e}")
            return False
    
    def _compute_quality(self, frame, bbox):
        """Estimate tracking quality based on region properties."""
        try:
            x, y, w, h = [int(v) for v in bbox]
            frame_h, frame_w = frame.shape[:2]
            
            if x < 0 or y < 0 or x + w > frame_w or y + h > frame_h or w <= 0 or h <= 0:
                return 0.0
            
            region = frame[y:y+h, x:x+w]
            if region.size == 0:
                return 0.0
            
            # Compute variance (higher = more texture = likely good tracking)
            gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            variance = np.var(gray)
            
            # Normalize
            quality = min(variance / 1000.0, 1.0)
            return quality
        except:
            return 0.0
    
    def _check_drift(self):
        """Check if tracker has drifted based on bbox movement pattern."""
        if len(self.bbox_history) < 5:
            return False
        
        # Check recent movement
        recent_bboxes = self.bbox_history[-5:]
        
        # Calculate movement velocity
        movements = []
        for i in range(len(recent_bboxes) - 1):
            x1, y1, w1, h1 = recent_bboxes[i]
            x2, y2, w2, h2 = recent_bboxes[i + 1]
            
            dx = (x2 + w2/2) - (x1 + w1/2)
            dy = (y2 + h2/2) - (y1 + h1/2)
            movement = np.sqrt(dx**2 + dy**2)
            movements.append(movement)
        
        # If movement is very erratic or suddenly large, likely drifted
        avg_movement = np.mean(movements)
        max_movement = np.max(movements)
        
        # Drift detected if sudden large movement
        if max_movement > avg_movement * 3 and max_movement > 20:
            return True
        
        return False
    
    def update(self, frame):
        """Update with quality monitoring."""
        if not self.initialized:
            return False, None, 0.0
        
        success, bbox = self.tracker.update(frame)
        
        if not success:
            return False, None, 0.0
        
        quality = self._compute_quality(frame, bbox)
        self.quality_history.append(quality)
        self.bbox_history.append(bbox)
        
        # Check for drift
        drifted = self._check_drift()
        
        return success, bbox, quality, drifted
    
    def needs_reinit(self):
        """Check if tracker needs re-initialization."""
        if len(self.quality_history) < 3:
            return False
        
        # Low quality for sustained period
        recent_quality = self.quality_history[-3:]
        if np.mean(recent_quality) < 0.15:
            return True
        
        return False


def track_smart(video_path, initial_bbox, tracker_type='csrt', 
               motion_threshold=12.0, output_path='output_smart_tracking.mp4',
               auto_reinit_with_gt=False):
    """Smart tracking with quality monitoring and re-init detection."""
    
    # Load ground truth if available for automatic re-init
    ground_truth = {}
    if auto_reinit_with_gt and Path('ground_truth.json').exists():
        with open('ground_truth.json', 'r') as f:
            data = json.load(f)
            ground_truth = {int(k): tuple(v) for k, v in data.items()}
        print(f"Loaded ground truth for {len(ground_truth)} frames (auto re-init mode)")
    
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    print("\n" + "="*60)
    print("SMART TRACKING WITH RE-INITIALIZATION")
    print("="*60)
    print(f"Video: {width}x{height} @ {fps:.2f} FPS, {total_frames} frames")
    print(f"Tracker: {tracker_type.upper()}")
    print(f"Mode: {'Auto re-init (ground truth)' if auto_reinit_with_gt else 'Manual re-init'}")
    print("="*60)
    
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    tracker = SmartDroneTracker(tracker_type)
    
    ret, frame = cap.read()
    if not ret:
        raise RuntimeError("Could not read first frame")
    
    if not tracker.init(frame, initial_bbox):
        raise RuntimeError("Failed to initialize tracker")
    
    frame = draw_tracking_info(frame, initial_bbox, 1, 0, True, 0)
    out.write(frame)
    
    prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    stats = {
        'total_frames': total_frames,
        'tracked_frames': 1,
        'reinit_count': 0,
        'processing_times': [],
        'reinit_frames': []
    }
    
    frame_num = 1
    frames_since_reinit = 0
    
    print("\nProcessing...")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_num += 1
        frames_since_reinit += 1
        current_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Check if we should re-init
        should_reinit = False
        reason = ""
        
        # Method 1: Use ground truth for automatic re-init
        if auto_reinit_with_gt and frame_num in ground_truth:
            should_reinit = True
            reason = "ground truth checkpoint"
            new_bbox = ground_truth[frame_num]
        
        # Method 2: Check quality and motion
        elif not auto_reinit_with_gt:
            # Detect camera motion
            motion = detect_camera_motion(prev_gray, current_gray)
            
            # Check quality
            needs_reinit_quality = tracker.needs_reinit()
            needs_reinit_motion = motion > motion_threshold
            
            if (needs_reinit_quality or needs_reinit_motion) and frames_since_reinit > 30:
                should_reinit = True
                reason = f"quality/motion (motion={motion:.1f})"
                new_bbox = None  # Will prompt user
        
        # Perform re-initialization
        if should_reinit:
            print(f"\nFrame {frame_num}: Re-initialization triggered ({reason})")
            
            if new_bbox is None:
                # Manual selection
                selector = BBoxSelector(frame)
                new_bbox = selector.select()
            
            if new_bbox:
                tracker = SmartDroneTracker(tracker_type)
                if tracker.init(frame, new_bbox):
                    stats['reinit_count'] += 1
                    stats['reinit_frames'].append(frame_num)
                    frames_since_reinit = 0
                    print(f"✓ Re-initialized at frame {frame_num}")
                    
                    frame = draw_tracking_info(frame, new_bbox, frame_num, 0, True, stats['reinit_count'])
                    out.write(frame)
                    prev_gray = current_gray
                    continue
        
        # Normal tracking
        start_time = time.time()
        result = tracker.update(frame)
        processing_time = (time.time() - start_time) * 1000
        
        stats['processing_times'].append(processing_time)
        
        if len(result) == 4:
            success, bbox, quality, drifted = result
        else:
            success, bbox = result
            quality = 0.0
            drifted = False
        
        if success:
            stats['tracked_frames'] += 1
        
        current_fps = 1000 / processing_time if processing_time > 0 else 0
        
        frame = draw_tracking_info(frame, bbox, frame_num, current_fps, success, stats['reinit_count'])
        out.write(frame)
        
        prev_gray = current_gray
        
        if frame_num % 50 == 0:
            progress = (frame_num / total_frames) * 100
            print(f"Progress: {progress:.1f}% | Frame: {frame_num}/{total_frames} | Re-inits: {stats['reinit_count']}")
    
    cap.release()
    out.release()
    
    if stats['processing_times']:
        stats['avg_processing_time_ms'] = sum(stats['processing_times']) / len(stats['processing_times'])
        stats['avg_fps'] = 1000 / stats['avg_processing_time_ms']
    
    return stats


class BBoxSelector:
    """Quick bbox selector."""
    def __init__(self, frame):
        self.frame = frame.copy()
        self.display_frame = frame.copy()
        self.bbox = None
        self.drawing = False
        self.start_point = None
    
    def mouse_callback(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.drawing = True
            self.start_point = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and self.drawing:
            self.display_frame = self.frame.copy()
            cv2.rectangle(self.display_frame, self.start_point, (x, y), (0, 255, 255), 2)
        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            x1, y1 = self.start_point
            x_min, y_min = min(x1, x), min(y1, y)
            x_max, y_max = max(x1, x), max(y1, y)
            w, h = x_max - x_min, y_max - y_min
            if w > 5 and h > 5:
                self.bbox = (x_min, y_min, w, h)
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, (x_min, y_min), (x_max, y_max), (0, 255, 255), 2)
    
    def select(self, window_name='Re-init Tracker'):
        cv2.namedWindow(window_name)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        while True:
            cv2.imshow(window_name, self.display_frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                cv2.destroyAllWindows()
                return None
            elif key in [13, 32]:
                if self.bbox:
                    cv2.destroyAllWindows()
                    return self.bbox


def detect_camera_motion(prev_gray, current_gray):
    """Detect camera motion using optical flow."""
    try:
        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, current_gray, None,
            pyr_scale=0.5, levels=2, winsize=15,
            iterations=2, poly_n=5, poly_sigma=1.2, flags=0
        )
        magnitude = np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)
        return np.mean(magnitude)
    except:
        return 0.0


def draw_tracking_info(frame, bbox, frame_num, fps, success, reinit_count, quality=None):
    """Draw tracking visualization."""
    if success and bbox is not None:
        x, y, w, h = [int(v) for v in bbox]
        
        # Color based on quality
        if quality and quality < 0.2:
            color = (0, 165, 255)  # Orange - low quality
        else:
            color = (0, 255, 0)  # Green - good
        
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        center_x, center_y = x + w // 2, y + h // 2
        cv2.circle(frame, (center_x, center_y), 5, color, -1)
        
        status = f"TRACKING"
        if quality:
            status += f" (Q:{quality:.2f})"
        cv2.putText(frame, status, (x, y - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    else:
        cv2.putText(frame, "LOST", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
    
    cv2.putText(frame, f"Frame: {frame_num}", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 90),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    if reinit_count > 0:
        cv2.putText(frame, f"Re-inits: {reinit_count}", (10, 120),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    
    return frame


def main():
    parser = argparse.ArgumentParser(description='Smart drone tracking with re-init')
    parser.add_argument('--video', required=True, help='Input video')
    parser.add_argument('--bbox', required=True, help='Initial bbox as x,y,w,h')
    parser.add_argument('--tracker', default='csrt', choices=['csrt', 'kcf', 'mosse'])
    parser.add_argument('--auto', action='store_true',
                       help='Use ground_truth.json for automatic re-init (testing mode)')
    parser.add_argument('--motion-threshold', type=float, default=12.0)
    parser.add_argument('--output', default='output_smart_tracking.mp4')
    
    args = parser.parse_args()
    
    bbox = tuple(map(int, args.bbox.split(',')))
    
    try:
        stats = track_smart(args.video, bbox, args.tracker,
                           args.motion_threshold, args.output,
                           args.auto)
        print_statistics(stats)
        print(f"\nOutput: {args.output}")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


def print_statistics(stats):
    print("\n" + "="*60)
    print("RESULTS")
    print("="*60)
    print(f"Tracked: {stats['tracked_frames']}/{stats['total_frames']} "
          f"({stats['tracked_frames']/stats['total_frames']*100:.1f}%)")
    print(f"Re-initializations: {stats['reinit_count']}")
    if stats['reinit_frames']:
        print(f"Re-init at frames: {stats['reinit_frames']}")
    print(f"Avg processing: {stats['avg_processing_time_ms']:.2f}ms/frame")
    print(f"Avg FPS: {stats['avg_fps']:.1f}")


if __name__ == '__main__':
    main()

