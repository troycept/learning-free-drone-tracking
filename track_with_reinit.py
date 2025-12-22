#!/usr/bin/env python3
"""
Real-Time Drone Tracking with Manual Re-initialization on Camera Motion

This demonstrates the re-detection strategy by:
1. Tracking with correlation filters (CSRT/KCF/MOSSE)
2. Detecting camera motion using optical flow
3. Pausing for manual re-initialization when motion is high
4. Continuing tracking from new bounding box

This simulates what an automatic re-detection system would do in production.
"""

import cv2
import argparse
import time
import sys
import numpy as np
from pathlib import Path


class DroneTracker:
    """Learning-free drone tracker using correlation filters."""
    
    TRACKER_TYPES = {
        'csrt': cv2.TrackerCSRT_create,
        'kcf': cv2.TrackerKCF_create,
        'mosse': cv2.legacy.TrackerMOSSE_create,
    }
    
    def __init__(self, tracker_type='csrt'):
        if tracker_type not in self.TRACKER_TYPES:
            raise ValueError(f"Unknown tracker type: {tracker_type}")
        self.tracker_type = tracker_type
        self.tracker = None
        self.initialized = False
        
    def init(self, frame, bbox):
        """Initialize tracker with frame and bounding box."""
        try:
            self.tracker = self.TRACKER_TYPES[self.tracker_type]()
            result = self.tracker.init(frame, bbox)
            # Handle OpenCV 4.12+ API (returns None on success)
            self.initialized = (result is None or result is True)
            return self.initialized
        except Exception as e:
            print(f"Error initializing tracker: {e}")
            return False
    
    def update(self, frame):
        """Update tracker with new frame."""
        if not self.initialized:
            return False, None
        
        success, bbox = self.tracker.update(frame)
        return success, bbox


class BBoxSelector:
    """Interactive bounding box selector for re-initialization."""
    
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
        elif event == cv2.EVENT_MOUSEMOVE:
            if self.drawing:
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, self.start_point, (x, y), (0, 255, 255), 2)
        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            x1, y1 = self.start_point
            x2, y2 = x, y
            x_min, y_min = min(x1, x2), min(y1, y2)
            x_max, y_max = max(x1, x2), max(y1, y2)
            w, h = x_max - x_min, y_max - y_min
            
            if w > 5 and h > 5:
                self.bbox = (x_min, y_min, w, h)
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, (x_min, y_min), (x_max, y_max), (0, 255, 255), 2)
    
    def select(self, window_name='Re-initialize Tracker'):
        cv2.namedWindow(window_name)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        print("\n" + "="*60)
        print("CAMERA MOTION DETECTED - RE-INITIALIZATION NEEDED")
        print("="*60)
        print("Draw a box around the drone's CURRENT position")
        print("Press ENTER to confirm, ESC to skip this frame")
        
        while True:
            info_frame = self.display_frame.copy()
            cv2.putText(info_frame, "Draw box around drone | ENTER: confirm | ESC: skip",
                       (10, info_frame.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            
            cv2.imshow(window_name, info_frame)
            key = cv2.waitKey(1) & 0xFF
            
            if key == 27:  # ESC
                cv2.destroyAllWindows()
                return None
            elif key in [13, 32]:  # ENTER or SPACE
                if self.bbox is not None:
                    cv2.destroyAllWindows()
                    return self.bbox


def detect_camera_motion(prev_gray, current_gray):
    """Detect camera motion between frames using optical flow."""
    try:
        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, current_gray, None,
            pyr_scale=0.5, levels=2, winsize=15,
            iterations=2, poly_n=5, poly_sigma=1.2, flags=0
        )
        magnitude = np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)
        avg_motion = np.mean(magnitude)
        return avg_motion
    except:
        return 0.0


def draw_tracking_info(frame, bbox, frame_num, fps, success, reinit_count, motion=None):
    """Draw bounding box and tracking information."""
    if success and bbox is not None:
        x, y, w, h = [int(v) for v in bbox]
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
        center_x, center_y = x + w // 2, y + h // 2
        cv2.circle(frame, (center_x, center_y), 5, (0, 255, 0), -1)
        cv2.putText(frame, "TRACKING", (x, y - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    else:
        cv2.putText(frame, "LOST", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
    
    # Info overlay
    cv2.putText(frame, f"Frame: {frame_num}", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 90),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(frame, f"Re-inits: {reinit_count}", (10, 120),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    if motion is not None:
        color = (0, 255, 255) if motion > 10 else (255, 255, 255)
        cv2.putText(frame, f"Motion: {motion:.1f}", (10, 150),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    
    return frame


def track_with_reinit(video_path, initial_bbox, tracker_type='csrt', 
                     motion_threshold=12.0, check_interval=10, output_path='output_tracked_reinit.mp4'):
    """
    Track drone with automatic motion detection and manual re-initialization.
    
    Args:
        video_path: Input video
        initial_bbox: Initial bounding box (x, y, w, h)
        tracker_type: Tracker to use (csrt, kcf, mosse)
        motion_threshold: Camera motion threshold for re-init prompt
        check_interval: Check motion every N frames
        output_path: Output video path
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    print("\nVideo properties:")
    print(f"  Resolution: {width}x{height}")
    print(f"  FPS: {fps:.2f}")
    print(f"  Total frames: {total_frames}")
    print(f"  Tracker: {tracker_type.upper()}")
    print(f"  Motion threshold: {motion_threshold}")
    
    # Setup video writer
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    # Initialize tracker
    tracker = DroneTracker(tracker_type)
    
    # Read first frame
    ret, frame = cap.read()
    if not ret:
        raise RuntimeError("Could not read first frame")
    
    print(f"\nInitializing tracker with bbox: {initial_bbox}")
    if not tracker.init(frame, initial_bbox):
        raise RuntimeError("Failed to initialize tracker")
    
    # Draw initial frame
    frame = draw_tracking_info(frame, initial_bbox, 1, 0, True, 0)
    out.write(frame)
    
    # For motion detection
    prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # Statistics
    stats = {
        'total_frames': total_frames,
        'tracked_frames': 1,
        'lost_frames': 0,
        'reinit_count': 0,
        'processing_times': [],
        'motion_events': []
    }
    
    frame_num = 1
    
    print("\nProcessing video...")
    print("  Motion detection enabled - will prompt for re-init on camera jolts")
    print("="*60)
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_num += 1
        current_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect camera motion periodically
        motion = 0.0
        should_check_reinit = (frame_num % check_interval == 0)
        
        if should_check_reinit:
            motion = detect_camera_motion(prev_gray, current_gray)
            
            # If high motion detected, offer re-initialization
            if motion > motion_threshold:
                stats['motion_events'].append((frame_num, motion))
                print(f"\nFrame {frame_num}: High camera motion detected ({motion:.1f})")
                
                # Show current frame and ask for re-initialization
                selector = BBoxSelector(frame)
                new_bbox = selector.select()
                
                if new_bbox:
                    # Re-initialize tracker
                    tracker = DroneTracker(tracker_type)
                    if tracker.init(frame, new_bbox):
                        stats['reinit_count'] += 1
                        print(f"✓ Tracker re-initialized at frame {frame_num}")
                        
                        # Draw re-initialized frame
                        frame = draw_tracking_info(frame, new_bbox, frame_num, 0, True, stats['reinit_count'], motion)
                        out.write(frame)
                        prev_gray = current_gray
                        continue
                    else:
                        print("✗ Re-initialization failed, continuing with old tracker")
                else:
                    print("Skipped re-initialization, continuing...")
        
        # Track normally
        start_time = time.time()
        success, bbox = tracker.update(frame)
        processing_time = (time.time() - start_time) * 1000
        
        stats['processing_times'].append(processing_time)
        
        if success:
            stats['tracked_frames'] += 1
        else:
            stats['lost_frames'] += 1
        
        current_fps = 1000 / processing_time if processing_time > 0 else 0
        
        # Draw frame
        frame = draw_tracking_info(frame, bbox, frame_num, current_fps, success, stats['reinit_count'], motion if should_check_reinit else None)
        out.write(frame)
        
        prev_gray = current_gray
        
        # Progress
        if frame_num % 50 == 0:
            progress = (frame_num / total_frames) * 100
            avg_time = sum(stats['processing_times'][-50:]) / min(50, len(stats['processing_times']))
            print(f"Progress: {progress:.1f}% | Frame: {frame_num}/{total_frames} | "
                  f"Avg time: {avg_time:.1f}ms | Re-inits: {stats['reinit_count']}")
    
    cap.release()
    out.release()
    
    # Final statistics
    if stats['processing_times']:
        stats['avg_processing_time_ms'] = sum(stats['processing_times']) / len(stats['processing_times'])
        stats['avg_fps'] = 1000 / stats['avg_processing_time_ms']
    
    return stats


def print_statistics(stats):
    """Print tracking statistics."""
    print("\n" + "="*60)
    print("TRACKING COMPLETE")
    print("="*60)
    print(f"\nStatistics:")
    print(f"  Total frames: {stats['total_frames']}")
    print(f"  Successfully tracked: {stats['tracked_frames']} "
          f"({stats['tracked_frames']/stats['total_frames']*100:.1f}%)")
    print(f"  Lost tracking: {stats['lost_frames']}")
    print(f"  Re-initializations: {stats['reinit_count']}")
    print(f"  Motion events detected: {len(stats['motion_events'])}")
    
    print(f"\nPerformance:")
    print(f"  Average processing time: {stats['avg_processing_time_ms']:.2f} ms/frame")
    print(f"  Average FPS: {stats['avg_fps']:.1f}")
    
    if stats['avg_processing_time_ms'] < 100:
        print(f"\n✓ Performance goal met: {stats['avg_processing_time_ms']:.1f}ms < 100ms target")


def main():
    parser = argparse.ArgumentParser(
        description='Drone tracking with motion-based re-initialization'
    )
    parser.add_argument('--video', required=True, help='Input video')
    parser.add_argument('--bbox', required=True, help='Initial bbox as x,y,w,h')
    parser.add_argument('--tracker', default='csrt', choices=['csrt', 'kcf', 'mosse'],
                       help='Tracker type')
    parser.add_argument('--motion-threshold', type=float, default=12.0,
                       help='Motion threshold for re-init prompt (default: 12.0)')
    parser.add_argument('--check-interval', type=int, default=10,
                       help='Check motion every N frames (default: 10)')
    parser.add_argument('--output', default='output_tracked_reinit.mp4',
                       help='Output video path')
    
    args = parser.parse_args()
    
    # Parse bbox
    try:
        bbox = tuple(map(int, args.bbox.split(',')))
        if len(bbox) != 4:
            raise ValueError()
    except:
        print("Error: Invalid bbox format. Use: x,y,w,h", file=sys.stderr)
        sys.exit(1)
    
    # Run tracking
    try:
        stats = track_with_reinit(
            args.video, bbox, args.tracker,
            args.motion_threshold, args.check_interval, args.output
        )
        print_statistics(stats)
        print(f"\nOutput saved to: {args.output}")
        
        print("\n" + "="*60)
        print("This demonstrates the re-detection strategy:")
        print("  - Tracks normally with correlation filters")
        print("  - Detects camera motion using optical flow")
        print("  - Prompts for manual re-initialization on high motion")
        print("  - In production: YOLO would auto-detect instead of manual")
        print("="*60)
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

