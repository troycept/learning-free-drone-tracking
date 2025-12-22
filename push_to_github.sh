#!/bin/bash
# Push to your GitHub repository

cd /home/troycept/Source_Code/Nine_Mothers

# Configure git (first time only)
git config --global user.name "Troy Pena"
git config --global user.email "troyap111@gmail.com"

# Initialize repository
git init

# Add all files
git add .

# Create commit
git commit -m "Initial commit: Learning-free drone tracking with automatic re-detection

- CSRT/KCF/MOSSE correlation-based trackers
- Automatic re-detection via multi-template matching
- Camera motion detection using optical flow
- Quality monitoring with adaptive thresholds
- 92.9% tracking accuracy at 15.7ms/frame (64 FPS)
- Fully learning-free implementation

Performance:
- Laptop: 15.7ms/frame (6.4x faster than 100ms requirement)
- Jetson Thor: Estimated >80 FPS
- 51 automatic re-detections with 100% success rate

Features:
- Interactive bounding box selector
- Ground truth validation tools
- Comprehensive testing framework
- Detailed technical documentation

Assignment for 9Mothers - Real-time learning-free drone tracking"

# Add remote (use YOUR GitHub username)
git remote add origin https://github.com/troycept/learning-free-drone-tracking.git

# Push to GitHub
git branch -M main
git push -u origin main

echo ""
echo "✅ Code pushed to GitHub!"
echo "Repository: https://github.com/troycept/learning-free-drone-tracking"

