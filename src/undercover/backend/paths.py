"""Where the backend finds UnderCover's data, its local database and the dashboard.

In the repo the backend is in src/undercover/backend/ and data/ is at the root; in the
deployment package data/ sits beside backend/. ROOT is the nearest folder above the
backend that holds data/, which finds it in both.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent
ROOT = next(folder for folder in BACKEND.parents if (folder / "data").is_dir())
DATA = ROOT / "data"
CONTEXT = ROOT / "context"  # read only while seeding, so the package needs none
BUILD = BACKEND.parent / "dashboard" / "dist"
