"""Starts one real machine on AWS, does what a browser does with it, and ends it whatever happens. Costs well under a cent.

    PROFILE=primnox python web/machine/try_live.py       (needs aiohttp, the AWS command line, and build.sh run before)
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import ssl
import subprocess
import time

import aiohttp

REGION, PROFILE = os.getenv("REGION", "ap-southeast-1"), os.getenv("PROFILE", "primnox")
MAKE = '''
import pandas as pd, matplotlib.pyplot as plt
from docx import Document
from primnox_docs import Report
t = pd.read_csv("sales.csv"); t.to_excel("sales.xlsx", index=False)
t.plot.bar(x="month", y="loaves"); plt.savefig("chart.png")
d = Document(); d.add_heading("Bakery"); d.save("bakery.docx")
from reportlab.pdfgen import canvas
c = canvas.Canvas("bakery.pdf"); c.drawString(72, 720, "Bakery"); c.save()
print("sum", t.loaves.sum())
'''
REACH = '''
import socket, os
for where in (("1.1.1.1", 443), ("169.254.169.254", 80), ("example.com", 443), ("127.0.0.1", 8080)):
    try: socket.create_connection(where, 4); print("REACHED", where)
    except OSError as e: print("no", where[0], type(e).__name__)
print("uid", os.getuid(), "aws" if any("AWS" in k for k in os.environ) else "no aws")
'''


def aws(*a: str) -> dict:
    r = subprocess.run(["aws", "--profile", PROFILE, "--region", REGION, "--no-cli-pager", "--output", "json", *a], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise SystemExit(r.stderr.strip()[:600])
    return json.loads(r.stdout or "{}")


async def ask(ws, code: str, files: dict) -> tuple:
    began, out, made, now, first = time.monotonic(), "", {}, None, None
    await ws.send_json({"code": code, "files": [{"name": n, "data": base64.b64encode(d).decode()} for n, d in files.items()]})
    async for m in ws:
        e = json.loads(m.data)
        first = first or time.monotonic() - began
        out += e.get("out", "")
        if "file" in e:
            now = e["file"]["name"]
            made[now] = 0
        elif "piece" in e:
            made[now] += len(base64.b64decode(e["piece"]))
        elif "done" in e:
            return e["done"], out, made, round(time.monotonic() - began, 2)
    raise SystemExit(f"the machine hung up: {ws.close_code}")


async def main() -> None:
    account = aws("sts", "get-caller-identity")["Account"]
    connector = f"arn:aws:lambda:{REGION}:aws:network-connector:aws-network-connector:HTTP_INGRESS"
    began = time.monotonic()
    vm = aws("lambda-microvms", "run-microvm", "--image-identifier", f"arn:aws:lambda:{REGION}:{account}:microvm-image:primnox-files", "--ingress-network-connectors", connector,
             "--maximum-duration-in-seconds", "300", "--idle-policy", '{"maxIdleDurationSeconds":60,"suspendedDurationSeconds":0,"autoResumeEnabled":false}')
    vid = vm["microvmId"]
    try:
        while aws("lambda-microvms", "get-microvm", "--microvm-identifier", vid)["state"] != "RUNNING":
            await asyncio.sleep(0.5)
        print("running after", round(time.monotonic() - began, 1), "s")
        token = next(iter(aws("lambda-microvms", "create-microvm-auth-token", "--microvm-identifier", vid, "--expiration-in-minutes", "5", "--allowed-ports", '[{"port":8080}]')["authToken"].values()))
        ctx = ssl.create_default_context(cafile=os.getenv("AWS_CA_BUNDLE") or None)
        async with aiohttp.ClientSession(trust_env=True) as s:
            async def meet(*protocols):
                return await s.ws_connect(f"wss://{vm['endpoint']}/run", protocols=protocols, ssl=ctx, max_msg_size=0, timeout=aiohttp.ClientWSTimeout(ws_close=20))
            try:
                await meet("lambda-microvms")
                print("WRONG: it let somebody in without a token")
            except aiohttp.WSServerHandshakeError as e:
                print("without a token:", e.status)
            ws = await meet("lambda-microvms", f"lambda-microvms.authentication.{token}", "lambda-microvms.port.8080")
            for what, code, files in (("files", MAKE, {"sales.csv": b"month,loaves\nJan,40\nFeb,55\n"}), ("again", "print(open('sales.csv').read().count(chr(10)))", {}), ("reach", REACH, {})):
                done, out, made, took = await ask(ws, code, files)
                print(f"{what}: {done} | {took} s for the browser | {made}\n   " + out.strip().replace("\n", "\n   "))
            await ws.close()
    finally:
        aws("lambda-microvms", "terminate-microvm", "--microvm-identifier", vid)
        print("ended after", round(time.monotonic() - began), "s")


asyncio.run(main())
