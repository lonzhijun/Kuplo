#!/usr/bin/env python3
"""Compatibility entrypoint: install Kuplo Desktop instead of a login web service."""
import runpy
from pathlib import Path

if __name__ == '__main__':
    runpy.run_path(str(Path(__file__).with_name('install-desktop.py')), run_name='__main__')
