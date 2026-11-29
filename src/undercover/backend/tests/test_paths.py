from pathlib import Path

from backend import paths

REPO = Path(__file__).resolve().parents[4]


def test_the_data_is_the_repos_data_folder():
    assert paths.DATA == REPO / "data"
    assert (paths.DATA / "claims.json").is_file()


def test_the_build_and_the_local_database_sit_beside_the_backend():
    assert paths.BUILD == REPO / "src" / "undercover" / "dashboard" / "dist"
    assert paths.BACKEND == REPO / "src" / "undercover" / "backend"
