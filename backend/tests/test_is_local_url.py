"""A URL is local only when its host is this machine, not when it starts like one."""
import pytest

from primnox2.models.gateway import is_local_url


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:11434", "http://localhost:20128/v1", "http://[::1]:8080", "https://localhost",
    "http://127.0.0.2:1234",
])
def test_this_machine_is_local(url):
    assert is_local_url(url)


@pytest.mark.parametrize("url", [
    "http://localhost.attacker.com/v1", "http://127.0.0.1.nip.io:11434", "http://localhost@evil.com",
    "https://api.openai.com/v1", "http://192.168.1.5:11434", "ftp://localhost", "", "localhost:11434",
])
def test_anything_else_is_not(url):
    assert not is_local_url(url)
