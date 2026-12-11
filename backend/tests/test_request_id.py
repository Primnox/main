"""A failed model call keeps the provider's request id for support."""
import email.message
import urllib.error

from primnox2.kernel import scheduler


def test_the_request_id_is_read_from_the_error_headers():
    headers = email.message.Message()
    headers["x-request-id"] = "req_123"
    error = urllib.error.HTTPError("http://x", 500, "boom", headers, None)
    assert scheduler._provider_request_id(error) == "req_123"


def test_an_error_without_headers_has_none():
    assert scheduler._provider_request_id(RuntimeError("x")) == ""
