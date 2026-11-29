from scientific_data_mcp.__main__ import _env_list


def test_env_list_empty(monkeypatch):
    monkeypatch.delenv("MCP_ALLOWED_HOSTS", raising=False)
    assert _env_list("MCP_ALLOWED_HOSTS") == []


def test_env_list_comma_separated(monkeypatch):
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "mcp.savorcare.com, mcp.savorcare.com:*")
    assert _env_list("MCP_ALLOWED_HOSTS") == ["mcp.savorcare.com", "mcp.savorcare.com:*"]
