#!/usr/bin/env python3
"""
Tool to manually mark ground truth drone positions at different frames.
This helps measure tracking accuracy.
"""

import cv2
import sys

class GroundTruthMarker:
    def __init__(self, video_path, frames_to_mark):
        self.video_path = video_path
        self.frames_to_mark = frames_to_mark
        self.ground_truth = {}
        
    def mark_frame(self, frame_num):
        """Let user mark the drone position in a specific frame."""
        cap = cv2.VideoCapture(self.video_path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = cap.read()
        cap.release()
        
        if not ret:
            print(f"Error reading frame {frame_num}")
            return None
        
        print(f"\nFrame {frame_num}:")
        print("  Click and drag to draw a box around the ACTUAL drone")
        print("  Press ENTER to confirm, ESC to skip")
        
        selector = BBoxSelector(frame)
        bbox = selector.select(f'Mark Ground Truth - Frame {frame_num}')
        
        if bbox:
            x, y, w, h = bbox
            print(f"  ✓ Ground truth: {x},{y},{w},{h}")
            return bbox
        else:
            print(f"  ✗ Skipped")
            return None
    
    def mark_all(self):
        """Mark ground truth for all specified frames."""
        for frame_num in self.frames_to_mark:
            bbox = self.mark_frame(frame_num)
            if bbox:
                self.ground_truth[frame_num] = bbox
        
        return self.ground_truth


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
                cv2.rectangle(self.display_frame, self.start_point, (x, y), (0, 255, 255), 2)
                
        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            end_point = (x, y)
            
            x1, y1 = self.start_point
            x2, y2 = end_point
            
            x_min = min(x1, x2)
            y_min = min(y1, y2)
            x_max = max(x1, x2)
            y_max = max(y1, y2)
            
            w = x_max - x_min
            h = y_max - y_min
            
            if w > 5 and h > 5:
                self.bbox = (x_min, y_min, w, h)
                self.display_frame = self.frame.copy()
                cv2.rectangle(self.display_frame, (x_min, y_min), (x_max, y_max), (0, 255, 255), 2)
                cv2.putText(self.display_frame, f"Ground Truth: {x_min},{y_min},{w},{h}",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    
    def select(self, window_name='Mark Ground Truth'):
        """Start interactive selection."""
        cv2.namedWindow(window_name)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        while True:
            info_frame = self.display_frame.copy()
            cv2.putText(info_frame, "Mark the ACTUAL drone position | ENTER: confirm | ESC: skip",
                       (10, info_frame.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            
            cv2.imshow(window_name, info_frame)
            key = cv2.waitKey(1) & 0xFF
            
            if key == 27:  # ESC
                cv2.destroyAllWindows()
                return None
            elif key in [13, 32]:  # ENTER or SPACE
                if self.bbox is not None:
                    cv2.destroyAllWindows()
                    return self.bbox
                else:
                    print("Please select a bounding box first!")
            elif key == ord('r'):  # Reset
                self.bbox = None
                self.display_frame = self.frame.copy()


def compare_tracking(tracked_video, ground_truth):
    """Compare tracked positions with ground truth."""
    print("\n" + "="*60)
    print("TRACKING ACCURACY COMPARISON")
    print("="*60)
    
    cap = cv2.VideoCapture(tracked_video)
    
    errors = []
    
    for frame_num, gt_bbox in ground_truth.items():
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = cap.read()
        
        if not ret:
            continue
        
        # We'll need to extract the tracked bbox from the frame
        # For now, just report the ground truth
        gt_x, gt_y, gt_w, gt_h = gt_bbox
        gt_center = (gt_x + gt_w//2, gt_y + gt_h//2)
        
        print(f"\nFrame {frame_num}:")
        print(f"  Ground Truth Center: ({gt_center[0]}, {gt_center[1]})")
        print(f"  Ground Truth BBox: {gt_x},{gt_y},{gt_w},{gt_h}")
    
    cap.release()
    
    return ground_truth


def main():
    if len(sys.argv) < 2:
        print("Usage: python mark_ground_truth.py <video_file> [tracked_video]")
        sys.exit(1)
    
    video_path = sys.argv[1]
    tracked_video = sys.argv[2] if len(sys.argv) > 2 else None
    
    # Frames to check: 0, 100, 200, 300, 400, 500, 600, 700
    frames_to_mark = [0, 100, 200, 300, 400, 500, 600, 700]
    
    print("="*60)
    print("GROUND TRUTH MARKING TOOL")
    print("="*60)
    print(f"\nYou will mark the ACTUAL drone position at {len(frames_to_mark)} frames.")
    print("This will help us measure tracking accuracy.\n")
    
    marker = GroundTruthMarker(video_path, frames_to_mark)
    ground_truth = marker.mark_all()
    
    print("\n" + "="*60)
    print("GROUND TRUTH SUMMARY")
    print("="*60)
    for frame_num, bbox in ground_truth.items():
        print(f"Frame {frame_num}: {bbox}")
    
    # Save ground truth
    import json
    with open('ground_truth.json', 'w') as f:
        json.dump({str(k): v for k, v in ground_truth.items()}, f, indent=2)
    print("\n✓ Saved ground truth to: ground_truth.json")
    
    if tracked_video:
        compare_tracking(tracked_video, ground_truth)


if __name__ == '__main__':
    main()

