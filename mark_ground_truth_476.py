#!/usr/bin/env python3
"""
Mark ground truth for frames 472-480 (around frame 476 problem area)
"""

import cv2
import json
import os

class BBoxSelector:
    def __init__(self, video_path, frames_to_mark):
        self.cap = cv2.VideoCapture(video_path)
        self.frames_to_mark = sorted(frames_to_mark)
        self.current_frame_idx = 0
        self.bbox = None
        self.selecting = False
        self.start_point = None
        self.ground_truth = {}
        
        # Load existing if available
        if os.path.exists('ground_truth_472_480.json'):
            with open('ground_truth_472_480.json', 'r') as f:
                self.ground_truth = json.load(f)
                print(f"Loaded existing annotations: {len(self.ground_truth)} frames")
    
    def mouse_callback(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.selecting = True
            self.start_point = (x, y)
            self.bbox = None
        
        elif event == cv2.EVENT_MOUSEMOVE and self.selecting:
            self.bbox = (
                min(self.start_point[0], x),
                min(self.start_point[1], y),
                abs(x - self.start_point[0]),
                abs(y - self.start_point[1])
            )
        
        elif event == cv2.EVENT_LBUTTONUP:
            self.selecting = False
            if self.bbox and self.bbox[2] > 5 and self.bbox[3] > 5:
                frame_num = self.frames_to_mark[self.current_frame_idx]
                self.ground_truth[str(frame_num)] = {
                    'x': self.bbox[0],
                    'y': self.bbox[1],
                    'w': self.bbox[2],
                    'h': self.bbox[3]
                }
                print(f"✓ Frame {frame_num}: bbox = {self.bbox}")
    
    def run(self):
        cv2.namedWindow('Mark Ground Truth (472-480)')
        cv2.setMouseCallback('Mark Ground Truth (472-480)', self.mouse_callback)
        
        while self.current_frame_idx < len(self.frames_to_mark):
            frame_num = self.frames_to_mark[self.current_frame_idx]
            
            # Read frame
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = self.cap.read()
            
            if not ret:
                print(f"Cannot read frame {frame_num}")
                break
            
            display = frame.copy()
            
            # Draw current bbox if exists
            if self.bbox:
                x, y, w, h = [int(v) for v in self.bbox]
                cv2.rectangle(display, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.circle(display, (x + w//2, y + h//2), 5, (0, 255, 0), -1)
            
            # Draw existing annotation if available
            if str(frame_num) in self.ground_truth:
                gt = self.ground_truth[str(frame_num)]
                x, y, w, h = gt['x'], gt['y'], gt['w'], gt['h']
                cv2.rectangle(display, (x, y), (x + w, y + h), (0, 255, 255), 2)
                cv2.putText(display, "SAVED", (x, y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            
            # Info
            progress = f"Frame {frame_num} ({self.current_frame_idx + 1}/{len(self.frames_to_mark)})"
            cv2.putText(display, progress, (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            cv2.putText(display, "Drag to mark bbox | SPACE=next | S=skip | Q=save&quit", 
                       (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
            marked = len([f for f in self.frames_to_mark if str(f) in self.ground_truth])
            cv2.putText(display, f"Marked: {marked}/{len(self.frames_to_mark)}", 
                       (10, display.shape[0] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            cv2.imshow('Mark Ground Truth (472-480)', display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord(' '):  # Next frame
                self.bbox = None
                self.current_frame_idx += 1
            elif key == ord('s'):  # Skip this frame
                self.bbox = None
                self.current_frame_idx += 1
                print(f"Skipped frame {frame_num}")
            elif key == ord('b'):  # Go back
                if self.current_frame_idx > 0:
                    self.current_frame_idx -= 1
                    self.bbox = None
            elif key == ord('q'):  # Quit and save
                break
            elif key == 27:  # ESC
                print("Cancelled")
                self.cap.release()
                cv2.destroyAllWindows()
                return
        
        # Save
        with open('ground_truth_472_480.json', 'w') as f:
            json.dump(self.ground_truth, f, indent=2)
        
        print(f"\n✓ Saved {len(self.ground_truth)} annotations to ground_truth_472_480.json")
        
        self.cap.release()
        cv2.destroyAllWindows()

if __name__ == '__main__':
    # Frames to mark: 472-480 (9 frames around the problem at 476)
    frames = list(range(472, 481))
    
    print("="*70)
    print("GROUND TRUTH ANNOTATION - FRAMES 472-480")
    print("="*70)
    print(f"Frames to mark: {frames}")
    print()
    print("Instructions:")
    print("  1. Drag mouse to draw bounding box around the drone")
    print("  2. Press SPACE to move to next frame")
    print("  3. Press 'b' to go back to previous frame")
    print("  4. Press 's' to skip current frame")
    print("  5. Press 'q' to save and quit")
    print("="*70)
    print()
    
    selector = BBoxSelector('video.mp4', frames)
    selector.run()

