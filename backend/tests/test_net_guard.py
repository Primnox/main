"""What a web fetch may reach: public http(s) addresses without credentials."""
from __future__ import annotations

import pytest

from primnox2.integrations import net


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:4109/conversations",
    "http://localhost/",
    "http://10.0.0.5/admin",
    "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/",
    "http://0.0.0.0/",
])
def test_private_and_local_addresses_are_refused(url):
    with pytest.raises(net.BlockedAddress):
        net._check_public(url)


@pytest.mark.parametrize("url", [
    "ftp://example.com/file",
    "file:///C:/Windows/win.ini",
    "javascript:alert(1)",
])
def test_only_http_and_https(url):
    with pytest.raises(net.BlockedAddress):
        net._check_public(url)


@pytest.mark.parametrize("url", [
    "https://user:secret@93.184.216.34/",
    "https://token@93.184.216.34/",
    "http://:pw@93.184.216.34/",
])
def test_addresses_with_credentials_are_refused(url):
    with pytest.raises(net.BlockedAddress) as e:
        net._check_public(url)
    assert "username or password" in str(e.value)


def test_a_plain_public_address_passes():
    net._check_public("https://93.184.216.34/page")
