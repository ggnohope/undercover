from agent.config import DEFAULT_MODEL, load_settings


def test_the_default_model_at_low_effort(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.delenv("REASONING_EFFORT", raising=False)
    monkeypatch.delenv("BACKEND_URL", raising=False)
    settings = load_settings(env_file=None)
    assert settings.model_name == DEFAULT_MODEL == "deepseek/deepseek-v4.1-flash"
    assert settings.reasoning_effort == "low"
    assert settings.backend_url == "http://localhost:8000"


def test_a_named_model_keeps_its_own_effort(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    monkeypatch.delenv("REASONING_EFFORT", raising=False)
    assert load_settings(env_file=None).reasoning_effort is None
    monkeypatch.setenv("REASONING_EFFORT", "high")
    assert load_settings(env_file=None).reasoning_effort == "high"


def test_the_env_file_fills_in_what_the_shell_leaves_unset(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=file-key\nMODEL_NAME=from/file\n")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("MODEL_NAME", "from/shell")
    settings = load_settings(env_file)
    assert settings.openrouter_api_key == "file-key"
    assert settings.model_name == "from/shell"
