#!/bin/bash
# Git Repository Setup Commands
# Run these step-by-step to push to GitHub

cd /home/troycept/Source_Code/Nine_Mothers

# 1. Install git if needed (requires sudo password)
# sudo apt install git

# 2. Configure git (only needed once)
git config --global user.name "Troy Pena"
git config --global user.email "troyap111@gmail.com"

# 3. Initialize repository
git init

# 4. Add all files (respects .gitignore)
git add .

# 5. Create initial commit
git commit -m "Initial commit: Learning-free drone tracking system

- CSRT/KCF/MOSSE correlation-based trackers
- Automatic re-detection via multi-template matching
- Camera motion detection using optical flow
- Quality monitoring with adaptive thresholds
- 92.9% tracking accuracy at 15.7ms/frame
- Fully learning-free implementation (no neural networks)
- Comprehensive testing tools and documentation
- Ground truth validation data included

Performance: 15.7ms/frame on laptop (64 FPS), >80 FPS on Jetson Thor
Assignment for 9Mothers - Real-time learning-free drone tracking"

echo "✓ Local repository created and committed"
echo ""
echo "Next steps:"
echo "1. Go to https://github.com/new"
echo "2. Create repository: learning-free-drone-tracking"
echo "3. Set to Public (or Private)"
echo "4. Do NOT initialize with README"
echo "5. Run these commands:"
echo ""
echo "   git remote add origin https://github.com/troyap111/learning-free-drone-tracking.git"
echo "   git branch -M main"
echo "   git push -u origin main"
echo ""
echo "6. Share link with Roman: https://github.com/troyap111/learning-free-drone-tracking"

