#!/usr/bin/env python3
"""The Kaggle CLI, pointed at www.kaggle.com/api when KAGGLE_VIA_WWW=1.

A cloud session's proxy signs requests to www.kaggle.com but not to
api.kaggle.com, where the CLI goes by default; the same API is served under
www.kaggle.com/api. The placeholder key is replaced by the proxy. On a normal
machine with a real token, run without KAGGLE_VIA_WWW and this is the plain CLI.
"""
import os
import sys

if os.environ.get("KAGGLE_VIA_WWW") == "1":
    os.environ.setdefault("KAGGLE_USERNAME", "x")
    os.environ.setdefault("KAGGLE_KEY", "0" * 32)
    import kagglesdk.kaggle_env as ke
    ke._env_to_endpoint[ke.KaggleEnv.PROD] = "https://www.kaggle.com/api"
sys.argv[0] = "kaggle"
from kaggle.cli import main
main()
