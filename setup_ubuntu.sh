#!/bin/sh -e
# "-e" exists on first error.

# System libraries and Tcl/Tk (FlatCAM's shell uses tkinter's Tcl interpreter).
sudo apt-get install python3-dev \
				python3-venv \
				python3-tk \
				libgeos-dev \
				libspatialindex-dev \
				libegl1 libgl1 libsm6 libx11-xcb1 libxcb-cursor0 \
				libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
				libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
				libxkbcommon-x11-0

# Python dependencies, in a virtual environment.
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
