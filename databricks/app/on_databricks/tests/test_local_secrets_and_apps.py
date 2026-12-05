import base64
from types import SimpleNamespace

import pytest

from on_databricks import app_auth, local, secrets, workspace

OWN = "https://undercover-7474652877975675.aws.databricksapps.com"


def test_a_local_run_lets_the_folders_env_win(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("LAKEBASE_SCHEMA=from_dotenv\n")
    monkeypatch.setenv("LAKEBASE_SCHEMA", "from_app_yaml")
    monkeypatch.setenv("DATABRICKS_AUTH_TYPE", "databricks-cli")
    local.use_dotenv(tmp_path)
    assert local.running_locally()
    assert local.os.environ["LAKEBASE_SCHEMA"] == "from_dotenv"


def test_a_deployed_app_ignores_any_env_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("LAKEBASE_SCHEMA=from_dotenv\n")
    monkeypatch.setenv("LAKEBASE_SCHEMA", "from_app_yaml")
    monkeypatch.setenv("DATABRICKS_AUTH_TYPE", "oauth-m2m")
    local.use_dotenv(tmp_path)
    assert local.os.environ["LAKEBASE_SCHEMA"] == "from_app_yaml"


@pytest.fixture
def scope(monkeypatch) -> list[tuple[str, str]]:
    fetched: list[tuple[str, str]] = []

    def get_secret(*, scope: str, key: str):
        fetched.append((scope, key))
        return SimpleNamespace(value=base64.b64encode(f"{key}-value".encode()).decode())

    client = SimpleNamespace(secrets=SimpleNamespace(get_secret=get_secret))
    monkeypatch.setattr(workspace, "client", lambda: client)
    return fetched


def test_only_secrets_without_a_value_are_fetched(scope, monkeypatch):
    monkeypatch.setenv(
        "DATABRICKS_SECRET_UNDERCOVER_HANDLER_EMAILS", "undercover/emails"
    )
    monkeypatch.setenv("UNDERCOVER_HANDLER_EMAILS", "")
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "set-by-dotenv")
    secrets.fetch_missing()
    assert scope == [("undercover", "emails")]
    assert secrets.os.environ["UNDERCOVER_HANDLER_EMAILS"] == "emails-value"
    assert secrets.os.environ["UNDERCOVER_API_KEY"] == "set-by-dotenv"


def test_a_secret_to_skip_is_never_fetched(scope, monkeypatch):
    monkeypatch.setenv("DATABRICKS_SECRET_UNDERCOVER_API_KEY", "undercover/api-key")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")
    secrets.fetch_missing(frozenset({"UNDERCOVER_API_KEY"}))
    assert scope == []


def test_another_apps_address_comes_from_this_ones(monkeypatch):
    monkeypatch.setenv("DATABRICKS_APP_URL", OWN)
    monkeypatch.setenv("DATABRICKS_APP_NAME", "undercover")
    assert app_auth.url_of("agent-bricks-uc-agent") == (
        "https://agent-bricks-uc-agent-7474652877975675.aws.databricksapps.com"
    )


@pytest.mark.parametrize(
    ("url", "name"),
    [(None, None), ("http://127.0.0.1:8000", "app"), (OWN, "someone-else")],
)
def test_off_databricks_there_is_no_address(monkeypatch, url, name):
    for setting, value in (("DATABRICKS_APP_URL", url), ("DATABRICKS_APP_NAME", name)):
        if value is None:
            monkeypatch.delenv(setting, raising=False)
        else:
            monkeypatch.setenv(setting, value)
    assert app_auth.url_of("agent-bricks-uc-agent") is None


def test_a_setting_wins_over_the_address(monkeypatch):
    monkeypatch.setenv("DATABRICKS_APP_URL", OWN)
    monkeypatch.setenv("DATABRICKS_APP_NAME", "undercover")
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:8080")
    assert app_auth.address("UNDERCOVER_AGENT", "x", "d") == "http://127.0.0.1:8080"
    monkeypatch.delenv("UNDERCOVER_AGENT")
    assert app_auth.address("UNDERCOVER_AGENT", "x", "d") == OWN.replace(
        "undercover", "x"
    )
