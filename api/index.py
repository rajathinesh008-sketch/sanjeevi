"""Vercel Python function entry point for the Flask LabDrop application."""

import sys
from pathlib import Path

# Vercel runs this module from the function directory; add the repository root
# so the existing app.py, config.py, and models.py can be imported.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import app  # noqa: E402

# Vercel's Python runtime serves the exported Flask WSGI application.
