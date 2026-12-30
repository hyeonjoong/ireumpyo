import pytest


@pytest.fixture(autouse=True)
def own_state(tmp_path, monkeypatch):
    """No test may see the roll or the settings of the person who runs it."""
    monkeypatch.setenv("IREUMPYO_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    for k in ("IREUMPYO_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_ENV_FILE"):
        monkeypatch.delenv(k, raising=False)
