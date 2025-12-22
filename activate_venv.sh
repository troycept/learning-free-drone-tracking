#!/bin/bash
# Quick script to activate the virtual environment
# Usage: source activate_venv.sh

source venv/bin/activate
echo "✓ Virtual environment activated!"
echo "Python: $(which python)"
echo "Pip: $(which pip)"
echo ""
echo "Ready to run:"
echo "  python select_bbox.py --video video.mp4"
echo "  python track.py --video video.mp4 --bbox X,Y,W,H"

