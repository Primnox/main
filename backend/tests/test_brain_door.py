"""The door to the training machine (scripts/brain/door.yaml): shut without the pass, and never over the money.

The code stands in the template, which is all that is set up in the account, so it is taken from there. Amazon is played by
the small classes below."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import types
from pathlib import Path

import pytest

BRAIN = Path(__file__).resolve().parents[2] / "scripts" / "brain"
TEMPLATE = (BRAIN / "door.yaml").read_text(encoding="utf-8")
KEY = "k" * 43
IMAGE = "763104351884.dkr.ecr.ap-south-1.amazonaws.com/pytorch-training:2.10.0-gpu-py313-cu130-ubuntu22.04-sagemaker"


def _code() -> str:
    start = TEMPLATE.index("ZipFile: |\n") + len("ZipFile: |\n")
    lines = []
    for line in TEMPLATE[start:].split("\n"):
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line[10:])
    return "\n".join(lines)


class Amazon:
    """What the account holds: jobs, the counter, the credit. Every call that would cost something is written down."""

    def __init__(self):
        self.jobs, self.usd, self.left, self.plan, self.started, self.asked = [], 0.0, 100.0, "FREE", [], []

    def job(self, name, status, machine, most_h, billed_s=None):
        self.jobs.append({"TrainingJobName": name, "TrainingJobStatus": status, "ResourceConfig": {"InstanceType": machine},
                          "StoppingCondition": {"MaxRuntimeInSeconds": most_h * 3600}, **({} if billed_s is None else {"BillableTimeInSeconds": billed_s})})

    def client(self, name, **_):
        me = self
        if name == "sagemaker":
            return types.SimpleNamespace(
                get_paginator=lambda _: types.SimpleNamespace(paginate=lambda **_: [{"TrainingJobSummaries": me.jobs}]),
                describe_training_job=lambda TrainingJobName: next(j for j in me.jobs if j["TrainingJobName"] == TrainingJobName),
                create_training_job=lambda **k: me.started.append(k))
        if name == "dynamodb":
            def add(ExpressionAttributeValues, **_):
                me.usd += float(ExpressionAttributeValues[":u"]["N"])
            return types.SimpleNamespace(get_item=lambda **_: {"Item": {"usd": {"N": str(me.usd)}}}, update_item=add)
        if name == "freetier":
            if me.left is None:
                raise AttributeError("an older boto3")
            return types.SimpleNamespace(get_account_plan_state=lambda: {"accountPlanType": me.plan, "accountPlanRemainingCredits": {"amount": me.left, "unit": "USD"}})
        if name == "service-quotas":
            return types.SimpleNamespace(get_service_quota=lambda **_: {"Quota": {"Value": 1.0}}, get_aws_default_service_quota=lambda **_: {"Quota": {"Value": 0.0}})
        if name == "s3":
            return types.SimpleNamespace(generate_presigned_url=lambda what, Params, ExpiresIn: f"https://s3/{what}/{Params['Key']}")
        if name == "bedrock-runtime":
            def converse(**k):
                me.asked.append(k)
                return {"output": {"message": {"content": [{"text": "hello"}]}}, "stopReason": "end_turn", "usage": {"inputTokens": 100_000, "outputTokens": 10_000}}
            return types.SimpleNamespace(converse=converse)
        return types.SimpleNamespace()


@pytest.fixture
def door(monkeypatch):
    amazon = Amazon()
    errors = types.ModuleType("botocore.exceptions")
    errors.BotoCoreError, errors.ClientError = type("BotoCoreError", (Exception,), {}), type("ClientError", (Exception,), {})
    config, boto3 = types.ModuleType("botocore.config"), types.ModuleType("boto3")
    config.Config, boto3.client = (lambda **_: None), amazon.client
    for name, module in {"boto3": boto3, "botocore": types.ModuleType("botocore"), "botocore.config": config, "botocore.exceptions": errors}.items():
        monkeypatch.setitem(sys.modules, name, module)
    for k, v in {"AWS_REGION": "ap-south-1", "FOLDER": "f", "COUNTER": "c", "TRAIN_ROLE": "arn:aws:iam::1:role/t", "LIMIT_USD": "90",
                 "PASS": hashlib.sha256(KEY.encode()).hexdigest()}.items():
        monkeypatch.setenv(k, v)
    code = types.ModuleType("door")
    exec(compile(_code(), "door.yaml", "exec"), code.__dict__)
    monkeypatch.setattr(code.time, "sleep", lambda _: None)

    def call(what, body=None, key=KEY):
        r = code.handler({"rawPath": f"/{what}", "headers": {"authorization": f"Bearer {key}"}, "body": json.dumps(body or {})})
        return r["statusCode"], json.loads(r["body"])
    return types.SimpleNamespace(call=call, amazon=amazon, code=code)


def _train(**k):
    return {"name": "primnox-one", "machine": "ml.g6.xlarge", "hours": 2, "image": IMAGE, "code": "code/one", **k}


def test_it_is_shut_without_the_pass(door):
    for key in ("", "wrong", KEY[:-1], hashlib.sha256(KEY.encode()).hexdigest()):
        assert door.call("train", _train(), key=key) == (403, {"error": "The door is closed."})
    assert door.code.handler({"headers": {}})["statusCode"] == 403
    assert not door.amazon.started


def test_a_job_starts_with_what_was_asked_for(door):
    status, said = door.call("train", _train(settings={"ROUND": 1}))
    assert (status, said["started"], said["at_most_usd"]) == (200, "primnox-one", 2.8)
    job = door.amazon.started[0]
    assert job["StoppingCondition"] == {"MaxRuntimeInSeconds": 7200} and job["Environment"] == {"ROUND": "1"}
    assert job["InputDataConfig"][0]["DataSource"]["S3DataSource"]["S3Uri"] == "s3://f/code/one"


@pytest.mark.parametrize("wrong", [{"machine": "ml.p5.48xlarge"}, {"hours": 13}, {"hours": 0}, {"image": "docker.io/somebody/else:1"}, {"name": "something"},
                                   {"name": "primnox-../x"}, {"code": "../other"}, {"code": "/etc"}, {"image": IMAGE.replace("ap-south-1", "us-east-1")}])
def test_what_is_not_on_the_list_is_refused(door, wrong):
    status, said = door.call("train", _train(**wrong))
    assert status == 400 and said["error"].endswith(".") and not door.amazon.started


def test_a_running_machine_counts_with_all_it_may_still_cost(door):
    door.amazon.job("primnox-a", "InProgress", "ml.g6e.2xlarge", 12)                    # 43.20
    door.amazon.job("primnox-b", "Completed", "ml.g6e.2xlarge", 12, billed_s=36_000)    # 36.00, not what it might have cost
    assert door.call("state")[1]["room"] == pytest.approx(10.8)
    assert door.call("train", _train(hours=7))[0] == 200                                # 9.80
    status, said = door.call("train", _train(hours=8))                                  # 11.20
    assert status == 400 and "$10.80 may still be spent" in said["error"]


def test_the_last_dollars_of_the_credit_stay(door):
    """A free account is closed when its credit is gone, with everything in it."""
    door.amazon.left = 7.0
    assert door.call("train", _train(hours=1))[0] == 200                                # 1.40 of the 2.00 above the five
    assert door.call("train", _train(hours=2))[0] == 400
    door.amazon.job("primnox-a", "InProgress", "ml.g6.xlarge", 1)                       # Amazon counts it hours later
    assert door.call("train", _train(hours=1))[0] == 400


def test_where_amazon_does_not_say_what_is_left_the_limit_holds(door):
    door.amazon.left = None
    assert door.call("state")[1]["credit"] == {"plan": None, "left": None, "until": None}
    door.amazon.job("primnox-a", "Completed", "ml.g5.4xlarge", 12, billed_s=34 * 3600)  # 88.40 of 90
    assert door.call("train", _train(hours=1))[0] == 200
    assert door.call("train", _train(hours=2))[0] == 400


def test_questions_to_a_model_are_counted_and_end_at_the_limit(door):
    ask = {"model": "deepseek.v3.2", "asks": [{"messages": [{"role": "user", "content": "hi"}], "max_tokens": 50}] * 3}
    status, said = door.call("ask", ask)
    assert status == 200 and [a["text"] for a in said["answers"]] == ["hello"] * 3
    assert said["usd"] == pytest.approx(3 * (0.1 * 0.80 + 0.01 * 2.40)) and door.amazon.usd == pytest.approx(said["usd"])
    door.amazon.usd, door.code._seen[:] = 90.0, [0.0, 0.0]
    assert door.call("ask", ask)[0] == 400 and len(door.amazon.asked) == 3
    assert door.call("ask", {**ask, "model": "somebody.elses-model"})[0] == 400
    assert door.call("ask", {**ask, "asks": ask["asks"] * 9})[0] == 400


def test_the_account_itself_knows_the_same_machines(door):
    """The policy is what holds if the code is ever wrong."""
    listed = set(re.findall(r"ml\.[a-z0-9]+\.\w+", TEMPLATE.split("sagemaker:InstanceTypes: [")[1].split("]")[0]))
    assert listed == set(door.code.MACHINES) and set(door.code.QUOTAS) < listed
    assert "sagemaker:MaxRuntimeInSeconds: 43200" in TEMPLATE
    # Every model that can be asked is one the policy lets through, and there is no star over all of them.
    makers = re.findall(r"foundation-model/([\w.-]+)\*", TEMPLATE)
    assert all(any(m.startswith(k) for k in makers) for m in door.code.MODELS) and "" not in makers


def test_nothing_secret_is_in_the_repository():
    for path in BRAIN.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".sh", ".yaml", ".md", ".json"):
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"AKIA[0-9A-Z]{16}|lambda-url\.[a-z0-9-]+\.on\.aws/?\S*[A-Za-z0-9_-]{40}", text), path
