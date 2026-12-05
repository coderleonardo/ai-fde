"""Where the backend finds UnderCover's data, its local database and the dashboard:
data/, context/ and dashboard/dist sit beside it in app/, on the laptop and once
deployed."""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent
APP = BACKEND.parent
DATA = APP / "data"
CONTEXT = APP / "context"  # read only while seeding
BUILD = APP / "dashboard" / "dist"
