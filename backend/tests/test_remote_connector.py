"""The remote-control connector reaches this PC's own backend (remote/connector.py)."""
from primnox2.remote.connector import local_address


def test_the_connector_reaches_this_pcs_backend_on_the_port_it_was_started_on():
    # The shell starts the backend on 4109 or, when that is taken, a free port (PRIMNOX2_PORT).
    assert local_address({"PRIMNOX2_PORT": "51234"}) == "http://127.0.0.1:51234"
    assert local_address({}) == "http://127.0.0.1:4109"
    assert local_address({"PRIMNOX2_REMOTE_LOCAL": "http://127.0.0.1:9/", "PRIMNOX2_PORT": "51234"}) == "http://127.0.0.1:9"


def test_the_largest_reply_it_sends_fits_the_relays_frame():
    # 10 MiB passed the check, came to 17.8 sealed, and the relay closed the PC's socket on it.
    from primnox2.remote import connector, crypto
    session = crypto.Session(b"s" * 32, b"w" * 16, b"d" * 16)
    frame = session.seal({"t": "res", "id": 10**9, "status": 200, "ctype": "application/octet-stream", "disposition": "x" * 500,
                          "body": crypto.b64(b"\0" * connector.MAX_REPLY_BYTES)})
    assert len(frame) + 200 < connector.MAX_FRAME
