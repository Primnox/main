"""What is in an attached file is hidden from a cloud model like anything typed."""
import pytest

from primnox2.context import service as context
from primnox2.models import gateway
from primnox2.privacy import mirror

pytestmark = pytest.mark.usefixtures("mirror_on")


class _Session:
    def __init__(self):
        self.to_original = {}

    def scrub(self, text):
        if "Asha Rao" not in text:
            return text
        self.to_original["§NAME_1§"] = "Asha Rao"
        return text.replace("Asha Rao", "§NAME_1§")


@pytest.fixture(autouse=True)
def fake_mirror(monkeypatch):
    monkeypatch.setattr(mirror, "ScrubSession", _Session)
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: True)


def test_attached_file_text_is_scrubbed_and_our_own_prompt_is_not():
    block, _, _ = context._render_assets(
        [{"id": "asset_1", "original_name": "cv.txt", "extracted_text": "Name: Asha Rao"}], 1000)
    _, sent = gateway._scrub_outbound([
        {"role": "system", "content": "You are Primnox. Example name: Asha Rao"},
        {"role": "system", "content": block},
        {"role": "user", "content": "who is this?"},
    ])
    assert sent[0]["content"].startswith("You are Primnox. Example name: Asha Rao")
    assert "Asha Rao" not in sent[1]["content"] and "§NAME_1§" in sent[1]["content"]


@pytest.mark.parametrize("block", [
    "What you know about the user:\n- Name is Asha Rao",
    "SOURCE EVIDENCE\nSigned by Asha Rao",
    "Earlier in this conversation (turns 1 to 4, summarised): Asha Rao asked about rent.",
])
def test_every_later_system_message_is_scrubbed(block):
    _, sent = gateway._scrub_outbound([
        {"role": "system", "content": "You are Primnox."},
        {"role": "system", "content": block},
        {"role": "user", "content": "hi"},
    ])
    assert not any("Asha Rao" in m["content"] for m in sent)
