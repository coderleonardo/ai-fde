from pathlib import Path

from backend import paths

FOLDER = Path(__file__).resolve().parents[2]  # app/


def test_the_data_is_the_apps_data():
    assert paths.DATA == FOLDER / "data"
    assert (paths.DATA / "claims.json").is_file()


def test_the_build_and_the_context_sit_beside_the_backend():
    assert paths.BACKEND == FOLDER / "backend"
    assert paths.BUILD == FOLDER / "dashboard" / "dist"
    assert paths.CONTEXT == FOLDER / "context"
