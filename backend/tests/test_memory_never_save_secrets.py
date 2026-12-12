"""Memory refuses passwords and keys, and only them."""
import pytest

from primnox2.memory import never_save


@pytest.mark.parametrize("text", [
    "My wifi password is hunter2",
    "Password: Blue-Tiger",
    'The password for the router is "correct horse battery"',
    "PIN is 4821",
    "api key = sk-proj-abcdefghijklmnopqrstuvwx",
    "My GitHub token ghp_abcdefghijklmnopqrstuvwxyz0123",
    "-----BEGIN OPENSSH PRIVATE KEY-----",
])
def test_secrets_are_refused(text):
    assert never_save.reason(text) == "a password or access key"


@pytest.mark.parametrize("text", [
    "I forgot my password again",
    "The password is on the fridge",
    "My password manager is 1Password",
    "The model's token limit is 8000",
    "My PIN is 4 digits long",
    "The API key is in the .env file",
])
def test_ordinary_sentences_are_kept(text):
    assert never_save.reason(text) is None
