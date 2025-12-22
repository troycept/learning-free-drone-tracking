#!/usr/bin/env python3
"""
Interactive bounding box selector for the first frame.

Usage:
    python select_bbox.py --video video.mp4
    
Instructions:
    1. Click and drag to draw a bounding box around the drone
    2. Press 'r' to reset
    3. Press 'ENTER' or 'SPACE' to confirm
    4. Press 'ESC' or 'q' to quit
"""

import cv2
import argparse
import sys


class BBoxSelector:
    """Interactive bounding box selector."""
    
    def __init__(self, frame):
        self.frame = frame.copy()
        self.display_frame = frame.copy()
        self.bbox = None
        self.drawing = False
        self.start_point = None
        
    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse events for drawing bounding box."""
        if event == cv2.EVENT_LBUTTONDOWN:
            self.drawing = True
            self.start_point = (x, y)
            
        elif event == cv2.EVENT_MOUSEMOVE:
            if self.drawing:
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, self.start_point, (x, y), (0, 255, 0), 2)
                
        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            end_point = (x, y)
            
            # Calculate bbox as (x, y, w, h)
            x1, y1 = self.start_point
            x2, y2 = end_point
            
            # Ensure correct order
            x_min = min(x1, x2)
            y_min = min(y1, y2)
            x_max = max(x1, x2)
            y_max = max(y1, y2)
            
            w = x_max - x_min
            h = y_max - y_min
            
            if w > 5 and h > 5:  # Minimum size
                self.bbox = (x_min, y_min, w, h)
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, (x_min, y_min), (x_max, y_max), (0, 255, 0), 2)
                
                # Draw center point
                center_x = x_min + w // 2
                center_y = y_min + h // 2
                cv2.circle(self.display_frame, (center_x, center_y), 5, (0, 255, 0), -1)
                
                # Display bbox coordinates
                cv2.putText(self.display_frame, f"BBox: {x_min},{y_min},{w},{h}",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    
    def select(self, window_name='Select Bounding Box'):
        """Start interactive selection.
        
        Returns:
            tuple or None: Selected bounding box as (x, y, w, h) or None if cancelled
        """
        cv2.namedWindow(window_name)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        print("\nInstructions:")
        print("  - Click and drag to draw a bounding box around the drone")
        print("  - Press 'r' to reset")
        print("  - Press ENTER or SPACE to confirm selection")
        print("  - Press ESC or 'q' to quit")
        
        while True:
            # Add instructions on frame
            info_frame = self.display_frame.copy()
            cv2.putText(info_frame, "Draw box around drone | R: reset | ENTER: confirm | ESC: quit",
                       (10, info_frame.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            
            cv2.imshow(window_name, info_frame)
            key = cv2.waitKey(1) & 0xFF
            
            if key == 27 or key == ord('q'):  # ESC or 'q'
                cv2.destroyAllWindows()
                return None
            elif key == ord('r'):  # Reset
                self.bbox = None
                self.display_frame = self.frame.copy()
            elif key in [13, 32]:  # ENTER or SPACE
                if self.bbox is not None:
                    cv2.destroyAllWindows()
                    return self.bbox
                else:
                    print("Please select a bounding box first!")


def select_bbox(video_path):
    """Select bounding box from first frame of video.
    
    Args:
        video_path: Path to video file
        
    Returns:
        tuple or None: Selected bbox as (x, y, w, h) or None
    """
    cap = cv2.VideoCapture(video_path)
    
    if not cap.isOpened():
        print(f"Error: Could not open video: {video_path}")
        return None
    
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        print("Error: Could not read first frame")
        return None
    
    print(f"\nVideo resolution: {frame.shape[1]}x{frame.shape[0]}")
    
    selector = BBoxSelector(frame)
    bbox = selector.select()
    
    return bbox


def main():
    parser = argparse.ArgumentParser(
        description='Interactive bounding box selector for drone tracking'
    )
    parser.add_argument('--video', required=True,
                       help='Path to input video file')
    
    args = parser.parse_args()
    
    bbox = select_bbox(args.video)
    
    if bbox is not None:
        x, y, w, h = bbox
        print(f"\n✓ Bounding box selected: {x},{y},{w},{h}")
        print(f"\nTo track with this bounding box, run:")
        print(f"  python track.py --video {args.video} --bbox {x},{y},{w},{h}")
    else:
        print("\n✗ Selection cancelled")
        sys.exit(1)


if __name__ == '__main__':
    main()

