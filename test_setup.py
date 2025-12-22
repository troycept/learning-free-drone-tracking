#!/usr/bin/env python3
"""
Test script to verify the environment is set up correctly.

Usage:
    python3 test_setup.py
"""

import sys

def test_imports():
    """Test if all required packages are available."""
    print("Testing imports...")
    
    try:
        import cv2
        print(f"✓ OpenCV installed: version {cv2.__version__}")
    except ImportError as e:
        print(f"✗ OpenCV not found: {e}")
        print("  Install with: sudo apt install python3-opencv")
        return False
    
    try:
        import numpy
        print(f"✓ NumPy installed: version {numpy.__version__}")
    except ImportError as e:
        print(f"✗ NumPy not found: {e}")
        print("  Install with: sudo apt install python3-numpy")
        return False
    
    return True

def test_trackers():
    """Test if tracking algorithms are available."""
    print("\nTesting tracking algorithms...")
    
    try:
        import cv2
        
        # Test CSRT
        try:
            tracker = cv2.TrackerCSRT_create()
            print("✓ CSRT tracker available")
        except Exception as e:
            print(f"✗ CSRT tracker not available: {e}")
            return False
        
        # Test KCF
        try:
            tracker = cv2.TrackerKCF_create()
            print("✓ KCF tracker available")
        except Exception as e:
            print(f"✗ KCF tracker not available: {e}")
            return False
        
        # Test MOSSE (may not be available in all OpenCV versions)
        try:
            tracker = cv2.legacy.TrackerMOSSE_create()
            print("✓ MOSSE tracker available")
        except Exception as e:
            print(f"⚠ MOSSE tracker not available (optional): {e}")
            print("  MOSSE is in opencv-contrib. CSRT and KCF are sufficient.")
        
        return True
        
    except Exception as e:
        print(f"✗ Error testing trackers: {e}")
        return False

def test_video_file():
    """Check if video file exists."""
    print("\nChecking for video file...")
    
    from pathlib import Path
    
    video_path = Path("video.mp4")
    if video_path.exists():
        print(f"✓ Video file found: {video_path.absolute()}")
        
        # Try to open it
        try:
            import cv2
            cap = cv2.VideoCapture(str(video_path))
            if cap.isOpened():
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = cap.get(cv2.CAP_PROP_FPS)
                frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                cap.release()
                
                print(f"  Resolution: {width}x{height}")
                print(f"  FPS: {fps:.2f}")
                print(f"  Frames: {frames}")
                return True
            else:
                print(f"✗ Could not open video file")
                return False
        except Exception as e:
            print(f"✗ Error reading video: {e}")
            return False
    else:
        print(f"⚠ Video file not found: {video_path.absolute()}")
        print("  Download from: https://drive.google.com/file/d/1HJCNYOLodnfECc_sIJw9kIgjwGkzGrRi/view")
        return False

def main():
    """Run all tests."""
    print("=" * 60)
    print("Environment Setup Test")
    print("=" * 60)
    
    results = []
    
    results.append(("Imports", test_imports()))
    results.append(("Trackers", test_trackers()))
    results.append(("Video File", test_video_file()))
    
    print("\n" + "=" * 60)
    print("Test Results")
    print("=" * 60)
    
    all_passed = True
    for name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {name}")
        if not passed:
            all_passed = False
    
    print("\n" + "=" * 60)
    
    if all_passed:
        print("✓ All tests passed! Ready to run tracking.")
        print("\nNext steps:")
        print("  1. Select bounding box:")
        print("     python3 select_bbox.py --video video.mp4")
        print("  2. Run tracking:")
        print("     python3 track.py --video video.mp4 --bbox X,Y,W,H")
    else:
        print("✗ Some tests failed. Please fix the issues above.")
        sys.exit(1)

if __name__ == '__main__':
    main()

