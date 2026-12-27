import pytest

from app.ollama_writer import LocalWriterError, _local_base_url


def test_local_writer_rejects_non_loopback_host(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://example.com")
    with pytest.raises(LocalWriterError, match="local Ollama server"):
        _local_base_url()


def test_local_writer_accepts_localhost(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    assert _local_base_url() == "http://127.0.0.1:11434"


def test_local_writer_rejects_credentials_in_url(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://user:pass@127.0.0.1:11434")
    with pytest.raises(LocalWriterError, match="credentials"):
        _local_base_url()
