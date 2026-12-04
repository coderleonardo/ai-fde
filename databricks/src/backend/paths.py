"""Where the backend finds UnderCover's data, its local database and the dashboard.

In databricks/ the backend is in src/backend/ and data/ is at the folder's root; in an
app's bundle data/ sits beside backend/. ROOT is the nearest folder above the backend
that holds data/, which finds it in both. The context layer always sits beside the
backend.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent
ROOT = next(folder for folder in BACKEND.parents if (folder / "data").is_dir())
DATA = ROOT / "data"
CONTEXT = BACKEND.parent / "context"  # read only while seeding
BUILD = BACKEND.parent / "dashboard" / "dist"
