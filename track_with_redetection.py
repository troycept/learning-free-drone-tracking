#!/usr/bin/env python3
"""
Drone Tracking with Automatic Re-detection (Learning-Free)

This implements a production-ready tracking system that:
1. Tracks with correlation filters (CSRT/KCF)
2. Monitors tracking quality
3. Detects camera motion jolts
4. Automatically re-detects drone using template matching when needed
5. Re-initializes tracker with new position

100% Learning-free - uses only classical computer vision.
"""

import cv2
import argparse
import time
import sys
import numpy as np


class TemplateRedetector:
    """Learning-free re-detection using MULTI-TEMPLATE matching with validation."""
    
    def __init__(self, template, initial_center, initial_bbox):
        """
        Initialize re-detector with drone template.
        
        Args:
            template: Initial drone appearance (cropped image)
            initial_center: Initial center position (x, y)
            initial_bbox: Initial bbox for size reference
        """
        self.original_template = template.copy()  # Keep original
        self.template = template
        self.template_h, self.template_w = template.shape[:2]
        self.last_known_center = initial_center
        self.position_history = [initial_center]
        self.original_bbox = initial_bbox
        
        # MULTI-TEMPLATE: Store multiple templates from successful tracking
        self.template_bank = [template.copy()]  # Start with initial
        self.max_templates = 5  # Keep up to 5 different templates
        
        # Compute template color histogram for validation
        hsv = cv2.cvtColor(template, cv2.COLOR_BGR2HSV)
        self.template_hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
        cv2.normalize(self.template_hist, self.template_hist, 0, 1, cv2.NORM_MINMAX)
        
        # Store original histogram
        self.original_hist = self.template_hist.copy()
    
    def _predict_motion(self):
        """Predict likely drone motion based on recent movement."""
        if len(self.position_history) < 2:
            return (0, 0)
        
        # Calculate average velocity from recent positions
        recent = self.position_history[-min(5, len(self.position_history)):]
        velocities = []
        
        for i in range(len(recent) - 1):
            dx = recent[i+1][0] - recent[i][0]
            dy = recent[i+1][1] - recent[i][1]
            velocities.append((dx, dy))
        
        if velocities:
            avg_vx = np.mean([v[0] for v in velocities])
            avg_vy = np.mean([v[1] for v in velocities])
            return (avg_vx, avg_vy)
        
        return (0, 0)
    
    def _validate_match(self, frame, bbox, confidence):
        """Validate that matched region is actually the drone."""
        x, y, w, h = [int(v) for v in bbox]
        frame_h, frame_w = frame.shape[:2]
        
        # Check bounds
        if x < 0 or y < 0 or x + w > frame_w or y + h > frame_h:
            return False, 0.0
        
        region = frame[y:y+h, x:x+w]
        
        # 1. Size validation (drone shouldn't change size drastically)
        orig_w, orig_h = self.original_bbox[2], self.original_bbox[3]
        size_ratio = (w * h) / (orig_w * orig_h)
        if size_ratio < 0.5 or size_ratio > 2.0:
            return False, confidence
        
        # 2. Color histogram validation - compare against ORIGINAL template
        try:
            hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
            
            # Compare against original histogram (more reliable)
            color_similarity = cv2.compareHist(self.original_hist, hist, cv2.HISTCMP_CORREL)
            
            # Require reasonable color similarity (VERY lenient for recovery)
            if color_similarity < 0.15:  # Very lenient to allow recovery
                return False, confidence
            
            # Boost confidence with color match
            combined_confidence = confidence * 0.6 + color_similarity * 0.4
            
        except:
            color_similarity = 0.0
            combined_confidence = confidence
        
        # 3. Position validation
        center = (x + w//2, y + h//2)
        distance_from_last = np.sqrt(
            (center[0] - self.last_known_center[0])**2 +
            (center[1] - self.last_known_center[1])**2
        )
        
        # 4. VERTICAL JUMP CHECK: Relaxed for fast-moving drone
        # Allow significant Y movement (camera pans vertically too)
        original_y = self.original_bbox[1]
        y_jump = abs(y - original_y)
        
        # Allow large vertical movement (camera + drone motion)
        if y_jump > 300:  # Very lenient
            return False, confidence
        
        # 5. Distance validation - adaptive based on motion history
        # Allow larger jumps if drone was moving fast
        recent_moves = []
        for i in range(len(self.position_history) - 1):
            dx = abs(self.position_history[i+1][0] - self.position_history[i][0])
            dy = abs(self.position_history[i+1][1] - self.position_history[i][1])
            recent_moves.append(np.sqrt(dx**2 + dy**2))
        
        if recent_moves:
            avg_move = np.mean(recent_moves)
            max_distance = max(400, avg_move * 30)  # Allow 30x average movement
        else:
            max_distance = 500  # Very lenient for initial recovery
        
        if distance_from_last > max_distance:
            return False, confidence
        
        return True, combined_confidence
        
    def add_template(self, frame, bbox):
        """Add a new template to the bank from a successful tracking moment."""
        x, y, w, h = [int(v) for v in bbox]
        frame_h, frame_w = frame.shape[:2]
        
        if x < 0 or y < 0 or x + w > frame_w or y + h > frame_h:
            return
        
        new_template = frame[y:y+h, x:x+w].copy()
        
        if new_template.size == 0:
            return
        
        # Only add if different enough from existing templates
        for existing in self.template_bank:
            if existing.shape == new_template.shape:
                diff = cv2.absdiff(existing, new_template)
                similarity = 1.0 - (np.mean(diff) / 255.0)
                if similarity > 0.85:  # Too similar, skip
                    return
        
        # Resize to match original dimensions for consistency
        new_template = cv2.resize(new_template, (self.template_w, self.template_h))
        self.template_bank.append(new_template)
        
        # Keep bank manageable
        if len(self.template_bank) > self.max_templates:
            # Keep original + most recent
            self.template_bank = [self.template_bank[0]] + self.template_bank[-(self.max_templates-1):]
    
    def search(self, frame, search_radius=300, high_motion=False, early_frame=False):
        """
        Search for drone using MULTI-TEMPLATE matching with motion prediction.
        
        Args:
            frame: Current frame
            search_radius: Base search radius
            high_motion: If True, expand search radius significantly
            early_frame: If True, use MUCH wider search (early drift)
            
        Returns:
            (found, bbox, confidence)
        """
        frame_h, frame_w = frame.shape[:2]
        cx, cy = self.last_known_center
        
        # Predict drone motion
        vx, vy = self._predict_motion()
        
        # Adjust search center based on predicted motion
        predicted_cx = int(cx + vx * 10)  # Predict 10 frames ahead
        predicted_cy = int(cy + vy * 10)
        
        # EARLY FRAME: Use VERY wide search to catch early drift
        if early_frame:
            search_radius = int(search_radius * 2.5)  # 2.5x wider for early frames
        # HIGH MOTION: Expand search significantly when both drone + camera move
        elif high_motion:
            search_radius = int(search_radius * 2.0)  # Double the radius
        
        # Define search region centered on predicted position
        x1 = max(0, predicted_cx - search_radius)
        y1 = max(0, predicted_cy - search_radius)
        x2 = min(frame_w, predicted_cx + search_radius)
        y2 = min(frame_h, predicted_cy + search_radius)
        
        search_region = frame[y1:y2, x1:x2]
        
        if search_region.shape[0] < self.template_h or search_region.shape[1] < self.template_w:
            return False, None, 0.0
        
        # MULTI-TEMPLATE: Try ALL templates in bank, keep best match
        overall_best_bbox = None
        overall_best_confidence = 0.0
        
        # Also try original template with higher priority
        templates_to_try = self.template_bank + [self.original_template]
        
        for template in templates_to_try:
            # Multi-scale template matching for robustness
            for scale in [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]:  # Wider scale range
                # Scale template
                scaled_w = int(self.template_w * scale)
                scaled_h = int(self.template_h * scale)
                
                if scaled_w < 10 or scaled_h < 10:
                    continue
                
                scaled_template = cv2.resize(template, (scaled_w, scaled_h))
                
                if (search_region.shape[0] < scaled_h or 
                    search_region.shape[1] < scaled_w):
                    continue
                
                # Template matching
                result = cv2.matchTemplate(search_region, scaled_template, cv2.TM_CCOEFF_NORMED)
                min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
                
                if max_val > overall_best_confidence:
                    # Convert to frame coordinates
                    match_x = x1 + max_loc[0]
                    match_y = y1 + max_loc[1]
                    candidate_bbox = (match_x, match_y, scaled_w, scaled_h)
                    
                    # Validate this match
                    is_valid, validated_conf = self._validate_match(frame, candidate_bbox, max_val)
                    
                    if is_valid and validated_conf > overall_best_confidence:
                        overall_best_confidence = validated_conf
                        overall_best_bbox = candidate_bbox
        
        # Accept match if confidence is high enough
        if overall_best_bbox and overall_best_confidence > 0.38:  # Lenient threshold for recovery from drift
            new_center = (overall_best_bbox[0] + overall_best_bbox[2]//2, 
                         overall_best_bbox[1] + overall_best_bbox[3]//2)
            self.last_known_center = new_center
            self.position_history.append(new_center)
            
            # Keep history manageable
            if len(self.position_history) > 10:
                self.position_history = self.position_history[-10:]
            
            return True, overall_best_bbox, overall_best_confidence
        
        # FALLBACK: If multi-template failed, try wider search with original only
        if not overall_best_bbox or overall_best_confidence < 0.50:
            wider_radius = search_radius * 1.5
            x1_wide = max(0, predicted_cx - int(wider_radius))
            y1_wide = max(0, predicted_cy - int(wider_radius))
            x2_wide = min(frame_w, predicted_cx + int(wider_radius))
            y2_wide = min(frame_h, predicted_cy + int(wider_radius))
            
            search_wide = frame[y1_wide:y2_wide, x1_wide:x2_wide]
            
            if search_wide.shape[0] >= self.template_h and search_wide.shape[1] >= self.template_w:
                result = cv2.matchTemplate(search_wide, self.original_template, cv2.TM_CCOEFF_NORMED)
                min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
                
                if max_val > 0.45:  # Lower threshold for wider search
                    match_x = x1_wide + max_loc[0]
                    match_y = y1_wide + max_loc[1]
                    candidate_bbox = (match_x, match_y, self.template_w, self.template_h)
                    
                    is_valid, validated_conf = self._validate_match(frame, candidate_bbox, max_val)
                    if is_valid:
                        new_center = (match_x + self.template_w//2, match_y + self.template_h//2)
                        self.last_known_center = new_center
                        self.position_history.append(new_center)
                        return True, candidate_bbox, validated_conf
        
        return False, None, 0.0


class SmartTracker:
    """Tracker with quality monitoring and automatic re-detection."""
    
    def __init__(self, tracker_type='csrt'):
        self.tracker_type = tracker_type
        self.tracker = None
        self.redetector = None
        self.initialized = False
        self.quality_history = []
        self.frames_since_reinit = 0
        
    def _create_tracker(self):
        if self.tracker_type == 'csrt':
            return cv2.TrackerCSRT_create()
        elif self.tracker_type == 'kcf':
            return cv2.TrackerKCF_create()
        elif self.tracker_type == 'mosse':
            return cv2.legacy.TrackerMOSSE_create()
    
    def init(self, frame, bbox):
        """Initialize tracker and create template for re-detection."""
        try:
            self.tracker = self._create_tracker()
            result = self.tracker.init(frame, bbox)
            self.initialized = (result is None or result is True)
            
            if self.initialized:
                # Extract template for re-detection
                x, y, w, h = [int(v) for v in bbox]
                template = frame[y:y+h, x:x+w].copy()
                center = (x + w//2, y + h//2)
                self.redetector = TemplateRedetector(template, center, bbox)
                self.quality_history = []
                self.frames_since_reinit = 0
            
            return self.initialized
        except Exception as e:
            print(f"Error: {e}")
            return False
    
    def _compute_quality(self, frame, bbox):
        """Compute tracking quality score."""
        try:
            x, y, w, h = [int(v) for v in bbox]
            frame_h, frame_w = frame.shape[:2]
            
            if x < 0 or y < 0 or x + w > frame_w or y + h > frame_h or w <= 0 or h <= 0:
                return 0.0
            
            region = frame[y:y+h, x:x+w]
            if region.size == 0:
                return 0.0
            
            gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            
            # Use both variance and edge density for quality
            variance = np.var(gray)
            edges = cv2.Canny(gray, 50, 150)
            edge_density = np.sum(edges > 0) / edges.size
            
            # Combine metrics
            quality = min(variance / 1000.0, 1.0) * 0.7 + edge_density * 0.3
            
            return quality
        except:
            return 0.0
    
    def update(self, frame):
        """Update tracker with automatic re-detection on failure."""
        if not self.initialized:
            return False, None, 0.0, False
        
        self.frames_since_reinit += 1
        
        # Try normal tracking
        success, bbox = self.tracker.update(frame)
        
        if not success:
            # Tracking failed - try re-detection
            return False, None, 0.0, True
        
        quality = self._compute_quality(frame, bbox)
        self.quality_history.append(quality)
        
        # MULTI-TEMPLATE: Add template to bank when tracking is stable and high quality
        if (success and quality > 0.6 and 
            self.frames_since_reinit > 15 and 
            self.frames_since_reinit % 25 == 0 and  # Every 25 frames of good tracking
            self.redetector):
            self.redetector.add_template(frame, bbox)
        
        # Check if we should trigger re-detection
        needs_redetection = False
        reason = ""
        
        # ADAPTIVE PERIODIC RE-DETECTION: VERY aggressive early when drift is worst
        # First 150 frames: every 15 frames (CRITICAL drift-prone period)
        # 150-300 frames: every 25 frames (moderate)
        # After 300: every 35 frames (stable tracking)
        total_frames_tracked = len(self.quality_history)
        
        if total_frames_tracked < 150:
            periodic_interval = 15  # VERY frequent early
        elif total_frames_tracked < 300:
            periodic_interval = 25  # Moderate
        else:
            periodic_interval = 35  # Relaxed
        
        if self.frames_since_reinit >= periodic_interval:
            needs_redetection = True
            reason = "periodic check"
        
        # Low quality for sustained period (VERY aggressive)
        elif len(self.quality_history) >= 3:
            recent_quality = self.quality_history[-3:]
            avg_quality = np.mean(recent_quality)
            
            # Trigger if quality drops
            if avg_quality < 0.35 and self.frames_since_reinit > 12:
                needs_redetection = True
                reason = "low quality"
            # Or if very low quality
            elif avg_quality < 0.20 and self.frames_since_reinit > 6:
                needs_redetection = True
                reason = "very low quality"
        
        # Quality variance check - if quality is unstable, redetect
        elif len(self.quality_history) >= 5:
            recent_quality = self.quality_history[-5:]
            quality_std = np.std(recent_quality)
            if quality_std > 0.15 and self.frames_since_reinit > 10:
                needs_redetection = True
                reason = "unstable quality"
        
        return success, bbox, quality, needs_redetection
    
    def redetect(self, frame, high_motion=False, early_frame=False):
        """Attempt to re-detect drone using template matching."""
        if not self.redetector:
            return False, None, 0.0
        
        found, bbox, confidence = self.redetector.search(frame, search_radius=300, high_motion=high_motion, early_frame=early_frame)
        return found, bbox, confidence
    
    def reinit(self, frame, bbox):
        """Re-initialize tracker at new position and update template."""
        success = self.init(frame, bbox)
        
        if success:
            # Update template with new drone appearance (helps adapt to lighting changes)
            x, y, w, h = [int(v) for v in bbox]
            new_template = frame[y:y+h, x:x+w].copy()
            
            # Blend old and new template (80% new, 20% old for stability)
            if self.redetector and self.redetector.template.shape == new_template.shape:
                self.redetector.template = cv2.addWeighted(
                    new_template, 0.8,
                    self.redetector.template, 0.2,
                    0
                )
                
                # Update histogram
                hsv = cv2.cvtColor(self.redetector.template, cv2.COLOR_BGR2HSV)
                self.redetector.template_hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
                cv2.normalize(self.redetector.template_hist, self.redetector.template_hist, 0, 1, cv2.NORM_MINMAX)
        
        return success


def detect_camera_motion(prev_gray, current_gray):
    """Detect camera motion using optical flow."""
    try:
        # Use sparse sampling for speed
        flow = cv2.calcOpticalFlowFarneback(
            prev_gray, current_gray, None,
            pyr_scale=0.5, levels=2, winsize=15,
            iterations=2, poly_n=5, poly_sigma=1.2, flags=0
        )
        magnitude = np.sqrt(flow[..., 0]**2 + flow[..., 1]**2)
        return np.mean(magnitude)
    except:
        return 0.0


def desperate_search(frame, redetector):
    """
    Full-frame search when normal re-detection fails multiple times.
    Uses MULTIPLE templates with STRICT validation.
    """
    if not redetector or redetector.original_template is None:
        return False, None, 0.0
    
    frame_h, frame_w = frame.shape[:2]
    template = redetector.original_template
    template_h, template_w = template.shape[:2]
    
    # Collect all candidate matches
    candidates = []
    
    # Try all templates in the bank
    templates_to_try = [redetector.original_template] + redetector.template_bank
    
    for template_idx, test_template in enumerate(templates_to_try):
        # Multi-scale search
        for scale in [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]:
            scaled_w = int(template_w * scale)
            scaled_h = int(template_h * scale)
            
            if scaled_w < 10 or scaled_h < 10 or frame_h < scaled_h or frame_w < scaled_w:
                continue
            
            scaled_template = cv2.resize(test_template, (scaled_w, scaled_h))
            result = cv2.matchTemplate(frame, scaled_template, cv2.TM_CCOEFF_NORMED)
            
            # Find top 3 matches
            for _ in range(3):
                min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
                
                if max_val < 0.4:  # Too low confidence
                    break
                
                # Mark this location as used
                cv2.rectangle(result, 
                            (max(0, max_loc[0]-10), max(0, max_loc[1]-10)),
                            (min(result.shape[1], max_loc[0]+10), min(result.shape[0], max_loc[1]+10)),
                            0, -1)
                
                y_pos = max_loc[1]
                # Drone should be in middle section (not ground, not extreme top)
                if y_pos < frame_h * 0.15 or y_pos > frame_h * 0.75:
                    continue
                
                region = frame[max_loc[1]:max_loc[1]+scaled_h, max_loc[0]:max_loc[0]+scaled_w]
                if region.size == 0:
                    continue
                
                try:
                    # Color histogram validation
                    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
                    hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
                    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
                    
                    color_sim = cv2.compareHist(redetector.original_hist, hist, cv2.HISTCMP_CORREL)
                    
                    # STRICT validation
                    if color_sim < 0.4:  # Minimum color similarity
                        continue
                    
                    # Edge density validation (drone has some structure)
                    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
                    edges = cv2.Canny(gray, 50, 150)
                    edge_density = np.sum(edges > 0) / edges.size
                    
                    if edge_density < 0.02:  # Too little structure
                        continue
                    
                    # Combined confidence with stricter weights
                    combined_conf = max_val * 0.5 + color_sim * 0.4 + edge_density * 10 * 0.1
                    
                    candidates.append({
                        'bbox': (max_loc[0], max_loc[1], scaled_w, scaled_h),
                        'conf': combined_conf,
                        'template_idx': template_idx
                    })
                except:
                    pass
    
    # Select best candidate
    if candidates:
        best = max(candidates, key=lambda x: x['conf'])
        
        if best['conf'] > 0.48:  # Balanced threshold
            redetector.last_known_center = (best['bbox'][0] + best['bbox'][2]//2, 
                                            best['bbox'][1] + best['bbox'][3]//2)
            return True, best['bbox'], best['conf']
    
    return False, None, 0.0


def draw_tracking_info(frame, bbox, frame_num, fps, success, reinit_count, motion=None, quality=None):
    """Draw tracking visualization."""
    if success and bbox is not None:
        x, y, w, h = [int(v) for v in bbox]
        
        # Color based on quality
        if quality is not None and quality < 0.2:
            color = (0, 165, 255)  # Orange - low quality
        else:
            color = (0, 255, 0)  # Green - good
        
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        center_x, center_y = x + w // 2, y + h // 2
        cv2.circle(frame, (center_x, center_y), 5, color, -1)
        
        status = "TRACKING"
        if quality is not None:
            status += f" (Q:{quality:.2f})"
        cv2.putText(frame, status, (x, max(10, y - 10)),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    else:
        cv2.putText(frame, "SEARCHING...", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 165, 255), 2)
    
    # Info overlay
    cv2.putText(frame, f"Frame: {frame_num}", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(frame, f"FPS: {fps:.1f}", (10, 90),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    if reinit_count > 0:
        cv2.putText(frame, f"Re-detects: {reinit_count}", (10, 120),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    
    if motion is not None and motion > 8:
        cv2.putText(frame, f"Motion: {motion:.1f}", (10, 150),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    
    return frame


def track_with_redetection(video_path, initial_bbox, tracker_type='csrt',
                          motion_threshold=5.0, quality_threshold=0.30,
                          check_interval=2, output_path='output_with_redetection.mp4'):
    """
    Track with automatic re-detection.
    
    Args:
        video_path: Input video
        initial_bbox: Initial bounding box
        tracker_type: Tracker to use
        motion_threshold: Camera motion threshold for re-detection trigger
        quality_threshold: Quality threshold for re-detection trigger
        check_interval: Check every N frames
        output_path: Output video
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    print("\n" + "="*60)
    print("TRACKING WITH AUTOMATIC RE-DETECTION")
    print("="*60)
    print(f"Video: {width}x{height} @ {fps:.2f} FPS, {total_frames} frames")
    print(f"Tracker: {tracker_type.upper()}")
    print(f"Motion threshold: {motion_threshold}")
    print(f"Quality threshold: {quality_threshold}")
    print(f"Check interval: every {check_interval} frames")
    print("="*60)
    
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    tracker = SmartTracker(tracker_type)
    
    # Read first frame
    ret, frame = cap.read()
    if not ret:
        raise RuntimeError("Could not read first frame")
    
    print(f"\nInitializing tracker with bbox: {initial_bbox}")
    if not tracker.init(frame, initial_bbox):
        raise RuntimeError("Failed to initialize tracker")
    
    frame = draw_tracking_info(frame, initial_bbox, 1, 0, True, 0)
    out.write(frame)
    
    prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    stats = {
        'total_frames': total_frames,
        'tracked_frames': 1,
        'redetection_attempts': 0,
        'redetection_successes': 0,
        'processing_times': [],
        'redetection_frames': []
    }
    
    # Track consecutive re-detection failures for desperate mode
    consecutive_fails = 0
    
    frame_num = 1
    
    print("\nProcessing with automatic re-detection...")
    print("="*60)
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_num += 1
        current_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Check camera motion periodically
        motion = 0.0
        if frame_num % check_interval == 0:
            motion = detect_camera_motion(prev_gray, current_gray)
        
        # Track
        start_time = time.time()
        success, bbox, quality, needs_redetection = tracker.update(frame)
        processing_time = (time.time() - start_time) * 1000
        
        # Determine if we should re-detect
        should_redetect = False
        reason = ""
        
        if not success:
            should_redetect = True
            reason = "tracking lost"
        elif needs_redetection:
            should_redetect = True
            reason = f"low quality ({quality:.2f})"
        elif motion > motion_threshold and tracker.frames_since_reinit > 20:
            should_redetect = True
            reason = f"camera jolt ({motion:.1f})"
        
        # Attempt re-detection
        if should_redetect:
            stats['redetection_attempts'] += 1
            print(f"\nFrame {frame_num}: Re-detection triggered ({reason})")
            
            # Determine if this is high motion scenario (camera jolt + possible drone motion)
            # High motion when camera is moving significantly
            high_motion_event = motion > motion_threshold * 0.8  # More sensitive
            
            # Also consider "combined motion" - when quality dropped AND camera moved
            combined_motion = ("camera" in reason.lower() and 
                             tracker.redetector and 
                             len(tracker.quality_history) >= 2 and 
                             tracker.quality_history[-1] < tracker.quality_history[-2] * 0.8)
            
            if combined_motion:
                print(f"  ⚠ Combined motion detected (drone + camera)")
                high_motion_event = True
            
            # EARLY FRAME detection: Use wider search in first 150 frames
            early_frame_mode = frame_num < 150
            
            found, new_bbox, confidence = tracker.redetect(frame, high_motion=high_motion_event, early_frame=early_frame_mode)
            
            if found:
                print(f"  ✓ Template match found (confidence: {confidence:.3f})")
                
                # Re-initialize tracker
                if tracker.reinit(frame, new_bbox):
                    stats['redetection_successes'] += 1
                    stats['redetection_frames'].append(frame_num)
                    print(f"  ✓ Tracker re-initialized successfully")
                    consecutive_fails = 0  # Reset on success
                    
                    # Draw re-detected frame
                    frame = draw_tracking_info(frame, new_bbox, frame_num, 0, True, 
                                             stats['redetection_successes'], motion, 1.0)
                    out.write(frame)
                    stats['processing_times'].append(processing_time)
                    prev_gray = current_gray
                    continue
                else:
                    print(f"  ✗ Re-initialization failed")
            else:
                print(f"  ✗ Template matching failed (no confident match)")
                consecutive_fails += 1
                
                # FALLBACK: Try again with even wider search
                print(f"  → Trying wider fallback search...")
                found2, new_bbox2, conf2 = tracker.redetect(frame, high_motion=True, early_frame=early_frame_mode)
                if found2:
                    if tracker.reinit(frame, new_bbox2):
                        stats['redetection_successes'] += 1
                        stats['redetection_frames'].append(frame_num)
                        print(f"  ✓ Fallback search succeeded (confidence: {conf2:.3f})")
                        frame = draw_tracking_info(frame, new_bbox2, frame_num, 0, True,
                                                 stats['redetection_successes'], motion, 1.0)
                        out.write(frame)
                        stats['processing_times'].append(processing_time)
                        prev_gray = current_gray
                        consecutive_fails = 0
                        continue
                
                # DESPERATE MODE: After 2+ consecutive failures, try full-frame search
                if consecutive_fails >= 2:
                    print(f"  → DESPERATE: Full-frame search...")
                    found3, bbox3, conf3 = desperate_search(frame, tracker.redetector)
                    if found3:
                        if tracker.reinit(frame, bbox3):
                            stats['redetection_successes'] += 1
                            stats['redetection_frames'].append(frame_num)
                            print(f"  ✓ Desperate search succeeded! (confidence: {conf3:.3f})")
                            frame = draw_tracking_info(frame, bbox3, frame_num, 0, True,
                                                     stats['redetection_successes'], motion, 1.0)
                            out.write(frame)
                            stats['processing_times'].append(processing_time)
                            prev_gray = current_gray
                            consecutive_fails = 0
                            continue
        
        # Normal tracking
        stats['processing_times'].append(processing_time)
        
        if success:
            stats['tracked_frames'] += 1
            # Update last known position
            x, y, w, h = bbox
            tracker.redetector.last_known_center = (x + w//2, y + h//2)
        
        current_fps = 1000 / processing_time if processing_time > 0 else 0
        
        frame = draw_tracking_info(frame, bbox, frame_num, current_fps, success,
                                  stats['redetection_successes'], motion, quality)
        out.write(frame)
        
        prev_gray = current_gray
        
        if frame_num % 50 == 0:
            progress = (frame_num / total_frames) * 100
            avg_time = sum(stats['processing_times'][-50:]) / min(50, len(stats['processing_times']))
            print(f"Progress: {progress:.1f}% | Frame: {frame_num}/{total_frames} | "
                  f"Time: {avg_time:.1f}ms | Re-detects: {stats['redetection_successes']}")
    
    cap.release()
    out.release()
    
    if stats['processing_times']:
        stats['avg_processing_time_ms'] = sum(stats['processing_times']) / len(stats['processing_times'])
        stats['avg_fps'] = 1000 / stats['avg_processing_time_ms']
    
    return stats


def print_statistics(stats):
    """Print tracking statistics."""
    print("\n" + "="*60)
    print("TRACKING COMPLETE - WITH AUTOMATIC RE-DETECTION")
    print("="*60)
    print(f"\nStatistics:")
    print(f"  Total frames: {stats['total_frames']}")
    print(f"  Successfully tracked: {stats['tracked_frames']} "
          f"({stats['tracked_frames']/stats['total_frames']*100:.1f}%)")
    print(f"  Re-detection attempts: {stats['redetection_attempts']}")
    print(f"  Re-detection successes: {stats['redetection_successes']}")
    
    if stats['redetection_frames']:
        print(f"  Re-detected at frames: {stats['redetection_frames'][:10]}")
        if len(stats['redetection_frames']) > 10:
            print(f"    ... and {len(stats['redetection_frames'])-10} more")
    
    print(f"\nPerformance:")
    print(f"  Average processing time: {stats['avg_processing_time_ms']:.2f} ms/frame")
    print(f"  Average FPS: {stats['avg_fps']:.1f}")
    
    if stats['avg_processing_time_ms'] < 100:
        print(f"\n✓ Performance goal met: {stats['avg_processing_time_ms']:.1f}ms < 100ms")
    
    print("\n" + "="*60)
    print("APPROACH:")
    print("  ✓ Learning-free (correlation tracker + template matching)")
    print("  ✓ Automatic re-detection (no manual intervention)")
    print("  ✓ Camera motion detection (optical flow)")
    print("  ✓ Quality monitoring (variance-based)")
    print("="*60)


def main():
    parser = argparse.ArgumentParser(
        description='Drone tracking with automatic learning-free re-detection'
    )
    parser.add_argument('--video', required=True, help='Input video')
    parser.add_argument('--bbox', required=True, help='Initial bbox as x,y,w,h')
    parser.add_argument('--tracker', default='csrt', choices=['csrt', 'kcf', 'mosse'])
    parser.add_argument('--motion-threshold', type=float, default=5.0,
                       help='Motion threshold for re-detection (default: 5.0, lower = more sensitive)')
    parser.add_argument('--quality-threshold', type=float, default=0.30,
                       help='Quality threshold for re-detection (default: 0.30, lower = more sensitive)')
    parser.add_argument('--check-interval', type=int, default=2,
                       help='Check for re-detection every N frames (default: 2, lower = more responsive)')
    parser.add_argument('--output', default='output_with_redetection.mp4')
    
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
        stats = track_with_redetection(
            args.video, bbox, args.tracker,
            args.motion_threshold, args.quality_threshold,
            args.check_interval, args.output
        )
        print_statistics(stats)
        print(f"\nOutput saved to: {args.output}")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

