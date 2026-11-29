import ast
import importlib
import json
from pathlib import Path

import pytest

from backend import dashboard, main

BACKEND = Path(__file__).resolve().parents[1]


def function_url_event(path: str) -> dict:
    """A request as a Lambda Function URL hands it over, in payload format 2.0."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "abc.lambda-url.us-east-1.on.aws", "accept": "*/*"},
        "requestContext": {
            "accountId": "anonymous",
            "apiId": "abc",
            "domainName": "abc.lambda-url.us-east-1.on.aws",
            "domainPrefix": "abc",
            "http": {
                "method": "GET",
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.1",
                "userAgent": "test",
            },
            "requestId": "id",
            "routeKey": "$default",
            "stage": "$default",
            "time": "29/Nov/2026:10:00:00 +0000",
            "timeEpoch": 1795000000000,
        },
        "isBase64Encoded": False,
    }


def call(handler, path: str) -> dict:
    return handler(function_url_event(path), None)


def test_the_handler_answers_the_health_check_with_only_its_environment(
    monkeypatch,
):
    for name in ("UNDERCOVER_DB", "UNDERCOVER_AGENT", "OPENROUTER_URL", "MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@127.0.0.1:9/postgres")
    monkeypatch.setenv("VITE_SUPABASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-app")
    response = call(main.handler, "/api/health")
    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"status": "ok"}


@pytest.fixture
def started_with(monkeypatch):
    """The app as it starts with the dashboard's build in a given folder."""

    def start(build: Path):
        monkeypatch.setattr(dashboard, "BUILD", build)
        return importlib.reload(main)

    yield start
    monkeypatch.undo()
    importlib.reload(main)


def test_with_a_build_the_dashboard_is_served_and_the_api_is_kept(
    started_with, tmp_path
):
    (tmp_path / "index.html").write_text("<html>UnderCover</html>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('dashboard')")
    built = started_with(tmp_path)
    for page in ("/", "/claims/CLM-1001"):
        response = call(built.handler, page)
        assert response["statusCode"] == 200
        assert response["body"] == "<html>UnderCover</html>"
    script = call(built.handler, "/assets/app.js")
    assert script["body"] == "console.log('dashboard')"
    missing = call(built.handler, "/api/nothing")
    assert missing["statusCode"] == 404
    assert json.loads(missing["body"]) == {"detail": "Not Found"}
    assert call(built.handler, "/api/health")["statusCode"] == 200


def test_without_a_build_nothing_is_served_at_the_root(started_with, tmp_path):
    unbuilt = started_with(tmp_path / "dist")
    assert call(unbuilt.handler, "/")["statusCode"] == 404
    assert call(unbuilt.handler, "/api/health")["statusCode"] == 200


def test_the_backend_imports_nothing_from_the_agent():
    for module in BACKEND.glob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] != "agent", module.name
            if isinstance(node, ast.Import):
                assert all(a.name.split(".")[0] != "agent" for a in node.names)


def test_everything_else_the_backend_reads_has_a_default():
    for module in BACKEND.glob("*.py"):
        source = module.read_text(encoding="utf-8")
        assert "os.environ[" not in source, module.name
