import os

if os.environ.get("PRIMNOX2_KEYRING") == "memory":
    # Before anything can read or save a key (memory_keyring.py says why).
    from . import memory_keyring
    memory_keyring.use()
