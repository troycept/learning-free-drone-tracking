#!/usr/bin/env python3
"""
Real-Time Drone Tracking (Learning-Free)

This script tracks a drone using learning-free correlation-based trackers.
Supports multiple tracker backends: CSRT (accurate), KCF (fast), MOSSE (fastest).

Usage:
    python track.py --video test_track_dron1.mp4 --bbox 120,80,60,40
    
Arguments:
    --video: Path to input video file
    --bbox: Initial bounding box as x,y,w,h (comma-separated)
    --tracker: Tracker type (csrt, kcf, mosse) [default: csrt]
    --output: Output video path [default: output_tracked.mp4]
"""

import cv2
import argparse
import time
import sys
from pathlib import Path


class DroneTracker:
    """Learning-free drone tracker using correlation filters."""
    
    TRACKER_TYPES = {
        'csrt': cv2.TrackerCSRT_create,      # Best accuracy, ~15-30ms
        'kcf': cv2.TrackerKCF_create,        # Good balance, ~5-10ms
        'mosse': cv2.legacy.TrackerMOSSE_create,  # Fastest, ~1-3ms
    }
    
    def __init__(self, tracker_type='csrt'):
        """Initialize tracker.
        
        Args:
            tracker_type: One of 'csrt', 'kcf', 'mosse'
        """
        if tracker_type not in self.TRACKER_TYPES:
            raise ValueError(f"Unknown tracker type: {tracker_type}. "
                           f"Available: {list(self.TRACKER_TYPES.keys())}")
        
        self.tracker_type = tracker_type
        self.tracker = None
        self.initialized = False
        
    def init(self, frame, bbox):
        """Initialize tracker with first frame and bounding box.
        
        Args:
            frame: First frame (numpy array)
            bbox: Initial bounding box as (x, y, w, h)
        
        Returns:
            bool: True if initialization successful
        """
        # Validate bbox
        x, y, w, h = bbox
        frame_h, frame_w = frame.shape[:2]
        
        if x < 0 or y < 0 or w <= 0 or h <= 0:
            print(f"Error: Invalid bbox dimensions: {bbox}")
            return False
        
        if x + w > frame_w or y + h > frame_h:
            print(f"Error: Bbox {bbox} exceeds frame bounds ({frame_w}x{frame_h})")
            return False
        
        # Create and initialize tracker
        try:
            self.tracker = self.TRACKER_TYPES[self.tracker_type]()
            result = self.tracker.init(frame, bbox)
            
            # In OpenCV 4.12+, init() returns None on success instead of True
            # In older versions, it returns True/False
            if result is None:
                # Assume success if None (new API)
                self.initialized = True
            elif result is False:
                # Explicit failure (old API)
                print(f"Error: OpenCV tracker.init() returned False for bbox {bbox}")
                print(f"Frame shape: {frame.shape}, dtype: {frame.dtype}")
                self.initialized = False
            else:
                # result is True (old API success)
                self.initialized = True
            
            return self.initialized
        except Exception as e:
            print(f"Error: Exception during tracker initialization: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def update(self, frame):
        """Update tracker with new frame.
        
        Args:
            frame: Current frame (numpy array)
            
        Returns:
            tuple: (success, bbox) where bbox is (x, y, w, h)
        """
        if not self.initialized:
            raise RuntimeError("Tracker not initialized. Call init() first.")
        
        success, bbox = self.tracker.update(frame)
        return success, bbox


def parse_bbox(bbox_str):
    """Parse bounding box string 'x,y,w,h' into tuple of ints."""
    try:
        parts = bbox_str.split(',')
        if len(parts) != 4:
            raise ValueError("Bounding box must have 4 values: x,y,w,h")
        return tuple(map(int, parts))
    except Exception as e:
        raise ValueError(f"Invalid bounding box format: {bbox_str}. "
                        f"Expected format: x,y,w,h (e.g., 120,80,60,40)") from e


def draw_tracking_info(frame, bbox, frame_num, fps, success):
    """Draw bounding box and tracking information on frame."""
    if success:
        # Draw bounding box
        x, y, w, h = [int(v) for v in bbox]
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
        
        # Draw center point
        center_x, center_y = x + w // 2, y + h // 2
        cv2.circle(frame, (center_x, center_y), 5, (0, 255, 0), -1)
        
        # Draw tracking trail (optional enhancement)
        cv2.putText(frame, "TRACKING", (x, y - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    else:
        # Tracking lost
        cv2.putText(frame, "LOST", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
    
    # Draw frame info
    cv2.putText(frame, f"Frame: {frame_num}", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 90),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    return frame


def track_video(video_path, initial_bbox, tracker_type='csrt', output_path='output_tracked.mp4'):
    """Track drone in video and output annotated video.
    
    Args:
        video_path: Path to input video
        initial_bbox: Initial bounding box as (x, y, w, h)
        tracker_type: Type of tracker to use
        output_path: Path for output video
        
    Returns:
        dict: Statistics about tracking performance
    """
    # Open video
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    
    # Get video properties
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    print(f"\nVideo properties:")
    print(f"  Resolution: {width}x{height}")
    print(f"  FPS: {fps:.2f}")
    print(f"  Total frames: {total_frames}")
    print(f"  Tracker: {tracker_type.upper()}")
    
    # Setup video writer
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    # Initialize tracker
    tracker = DroneTracker(tracker_type)
    
    # Read first frame
    ret, frame = cap.read()
    if not ret:
        raise RuntimeError("Could not read first frame")
    
    # Initialize tracker with first frame and bbox
    print(f"\nInitializing tracker with bbox: {initial_bbox}")
    if not tracker.init(frame, initial_bbox):
        raise RuntimeError("Failed to initialize tracker")
    
    # Draw initial bbox and write first frame
    frame = draw_tracking_info(frame, initial_bbox, 1, 0, True)
    out.write(frame)
    
    # Tracking statistics
    stats = {
        'total_frames': total_frames,
        'tracked_frames': 1,
        'lost_frames': 0,
        'processing_times': [],
        'avg_fps': 0
    }
    
    frame_num = 1
    
    print("\nProcessing video...")
    print("=" * 60)
    
    # Process remaining frames
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_num += 1
        
        # Track object
        start_time = time.time()
        success, bbox = tracker.update(frame)
        processing_time = (time.time() - start_time) * 1000  # Convert to ms
        
        stats['processing_times'].append(processing_time)
        
        if success:
            stats['tracked_frames'] += 1
        else:
            stats['lost_frames'] += 1
        
        # Calculate FPS
        current_fps = 1000 / processing_time if processing_time > 0 else 0
        
        # Draw tracking info
        frame = draw_tracking_info(frame, bbox, frame_num, current_fps, success)
        
        # Write frame
        out.write(frame)
        
        # Progress update every 30 frames
        if frame_num % 30 == 0:
            progress = (frame_num / total_frames) * 100
            avg_time = sum(stats['processing_times'][-30:]) / 30
            print(f"Progress: {progress:.1f}% | "
                  f"Frame: {frame_num}/{total_frames} | "
                  f"Avg time: {avg_time:.1f}ms | "
                  f"FPS: {1000/avg_time:.1f}")
    
    # Cleanup
    cap.release()
    out.release()
    
    # Calculate final statistics
    if stats['processing_times']:
        avg_time = sum(stats['processing_times']) / len(stats['processing_times'])
        stats['avg_processing_time_ms'] = avg_time
        stats['avg_fps'] = 1000 / avg_time if avg_time > 0 else 0
    
    return stats


def print_statistics(stats):
    """Print tracking statistics."""
    print("\n" + "=" * 60)
    print("TRACKING COMPLETE")
    print("=" * 60)
    print(f"\nStatistics:")
    print(f"  Total frames: {stats['total_frames']}")
    print(f"  Successfully tracked: {stats['tracked_frames']} "
          f"({stats['tracked_frames']/stats['total_frames']*100:.1f}%)")
    print(f"  Lost tracking: {stats['lost_frames']}")
    print(f"\nPerformance:")
    print(f"  Average processing time: {stats['avg_processing_time_ms']:.2f} ms/frame")
    print(f"  Average FPS: {stats['avg_fps']:.1f}")
    print(f"  Min processing time: {min(stats['processing_times']):.2f} ms")
    print(f"  Max processing time: {max(stats['processing_times']):.2f} ms")
    
    # Performance assessment
    if stats['avg_processing_time_ms'] < 100:
        print(f"\n✓ Performance goal met: {stats['avg_processing_time_ms']:.1f}ms < 100ms target")
    else:
        print(f"\n✗ Performance goal not met: {stats['avg_processing_time_ms']:.1f}ms > 100ms target")
        print("  Consider using a faster tracker (KCF or MOSSE)")


def main():
    parser = argparse.ArgumentParser(
        description='Real-time drone tracking using learning-free methods',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python track.py --video video.mp4 --bbox 120,80,60,40
  python track.py --video video.mp4 --bbox 120,80,60,40 --tracker kcf
  python track.py --video video.mp4 --bbox 120,80,60,40 --output result.mp4
        """
    )
    
    parser.add_argument('--video', required=True,
                       help='Path to input video file')
    parser.add_argument('--bbox', required=True,
                       help='Initial bounding box as x,y,w,h (e.g., 120,80,60,40)')
    parser.add_argument('--tracker', default='csrt',
                       choices=['csrt', 'kcf', 'mosse'],
                       help='Tracker type (default: csrt)')
    parser.add_argument('--output', default='output_tracked.mp4',
                       help='Output video path (default: output_tracked.mp4)')
    
    args = parser.parse_args()
    
    # Validate inputs
    if not Path(args.video).exists():
        print(f"Error: Video file not found: {args.video}", file=sys.stderr)
        sys.exit(1)
    
    # Parse bounding box
    try:
        bbox = parse_bbox(args.bbox)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Run tracking
    try:
        stats = track_video(args.video, bbox, args.tracker, args.output)
        print_statistics(stats)
        print(f"\nOutput saved to: {args.output}")
    except Exception as e:
        print(f"Error during tracking: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

