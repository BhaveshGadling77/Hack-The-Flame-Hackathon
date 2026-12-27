#!/usr/bin/env python3
"""Puts the demo on AWS (ECS Express Mode), or takes it down again.

    python3 deploy/deploy.py up      build, upload and start or update it; prints the address
    python3 deploy/deploy.py down    delete everything this script made, so that it costs nothing

Needs Docker and a signed-in AWS CLI. Search keys come from engine/.env and are kept encrypted in Parameter Store.
The page is open to everybody, with a limit on questions. The engine's own calls (/find, /inspect, /open)
need the password in deploy/.password; one is made up if there is none.
"""
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME, PORT = "horsepower", 8080
PASSWORD = ROOT / "deploy" / ".password"
RUNS, BUILDS = f"{NAME}-execution", f"{NAME}-infrastructure"
MANAGED = "arn:aws:iam::aws:policy/service-role/"
POLICIES = {RUNS: ("ecs-tasks.amazonaws.com", MANAGED + "AmazonECSTaskExecutionRolePolicy"),
            BUILDS: ("ecs.amazonaws.com", MANAGED + "AmazonECSInfrastructureRoleforExpressGatewayServices")}


def aws(*args, ok=(), given=None):
    """One AWS command. `given` goes through a private file, so that a secret never shows up in the process list."""
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        if given is not None:
            json.dump(given, f)
            f.flush()
            args += ("--cli-input-json", f"file://{f.name}")
        done = subprocess.run(["aws", *args, "--output", "json", "--no-cli-pager"], capture_output=True, text=True)
    if done.returncode:
        if any(x in done.stderr for x in ok):
            return None
        sys.exit(f"aws {' '.join(args[:2])} failed: {done.stderr.strip()}")
    return json.loads(done.stdout) if done.stdout.strip() else {}


def settings() -> dict[str, str]:
    """The search keys. A name that stands there twice keeps both values, as in server.py."""
    found = {}
    for line in (ROOT / "engine" / ".env").read_text().splitlines():
        key, eq, value = line.strip().partition("=")
        if eq and re.fullmatch(r"[A-Z0-9_]+_API_KEY(_\d)?", key) and (value := value.strip().strip("\"'")):
            found.setdefault(key, []).append(value)
    if not PASSWORD.exists():
        PASSWORD.touch(mode=0o600)
        PASSWORD.write_text(secrets.token_urlsafe(9))
    return {k: ",".join(dict.fromkeys(v)) for k, v in found.items()} | {"GUI_PASSWORD": PASSWORD.read_text().strip()}


def service(cluster="default"):
    listed = aws("ecs", "list-services", "--cluster", cluster, ok=("ClusterNotFound",)) or {}
    return next((a for a in listed.get("serviceArns", []) if a.endswith(f"/{NAME}")), None)


def address(arn: str) -> str:
    said = json.dumps(aws("ecs", "describe-express-gateway-service", "--service-arn", arn))
    found = re.search(r"[\w.-]+\.on\.aws", said)
    return f"https://{found[0]}/" if found else ""


def up():
    me, region = aws("sts", "get-caller-identity")["Account"], aws_region()
    names = sorted(settings())
    for key, value in settings().items():
        aws("ssm", "put-parameter", given={"Name": f"/{NAME}/{key}", "Value": value, "Type": "SecureString", "Overwrite": True})
    fresh = False
    for role, (who, policy) in POLICIES.items():
        trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": who}, "Action": "sts:AssumeRole"}]}
        fresh |= aws("iam", "create-role", "--role-name", role, "--assume-role-policy-document", json.dumps(trust), ok=("EntityAlreadyExists",)) is not None
        aws("iam", "attach-role-policy", "--role-name", role, "--policy-arn", policy)
    parameters = f"arn:aws:ssm:{region}:{me}:parameter/{NAME}"
    may = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "ssm:GetParameters", "Resource": f"{parameters}/*"}]}
    aws("iam", "put-role-policy", "--role-name", RUNS, "--policy-name", "read-keys", "--policy-document", json.dumps(may))

    aws("ecr", "create-repository", "--repository-name", NAME, ok=("RepositoryAlreadyExists",))
    registry = f"{me}.dkr.ecr.{region}.amazonaws.com"
    image = f"{registry}/{NAME}:{time.strftime('%Y%m%d-%H%M%S')}"
    word = subprocess.run(["aws", "ecr", "get-login-password"], capture_output=True, text=True, check=True).stdout
    subprocess.run(["docker", "login", "--username", "AWS", "--password-stdin", registry], input=word, text=True, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["docker", "build", "--platform", "linux/amd64", "-q", "-f", "deploy/Dockerfile", "-t", image, "."], cwd=ROOT, check=True)
    subprocess.run(["docker", "push", "-q", image], check=True)
    if fresh:
        time.sleep(15)  # a new role isn't known everywhere at once

    wanted = {"primaryContainer": {"image": image, "containerPort": PORT, "environment": [{"name": "GUI_OPEN", "value": "1"}], "secrets": [{"name": n, "valueFrom": f"{parameters}/{n}"} for n in names]},
              "executionRoleArn": f"arn:aws:iam::{me}:role/{RUNS}", "healthCheckPath": "/health", "cpu": "2048", "memory": "4096",
              "scalingTarget": {"minTaskCount": 1, "maxTaskCount": 1}}
    begun = time.time() - 5
    if arn := service():
        aws("ecs", "update-express-gateway-service", given={"serviceArn": arn, **wanted})
    else:
        aws("iam", "create-service-linked-role", "--aws-service-name", "ecs.amazonaws.com", ok=("has been taken",))
        for wait in (20, 40, 60, 0):  # in an account that is new to ECS, its roles take a while to be known everywhere
            made = aws("ecs", "create-express-gateway-service", given={"serviceName": NAME, "infrastructureRoleArn": f"arn:aws:iam::{me}:role/{BUILDS}", **wanted},
                       ok=("Unable to assume",) if wait else ())
            if made:
                break
            time.sleep(wait)
        arn = made["service"]["serviceArn"]
    settled(begun)
    print("It is up.\nAddress:", address(arn) or "not known yet; run this again", "\nThe page is open to everybody. The engine's own calls need the password in deploy/.password.")


def settled(begun: float):
    """Wait for AWS to finish. It takes the new version back if more than 1% of the replies are errors, and a wrong
    password is one too. So leave the page alone until this is done."""
    print("Starting it. This takes five to ten minutes.", flush=True)
    while time.time() < begun + 1500:
        time.sleep(15)
        done = aws("ecs", "list-service-deployments", "--cluster", "default", "--service", NAME, "--created-at", f"after={int(begun)}")["serviceDeployments"]
        if done and done[0]["status"] == "SUCCESSFUL":
            return
        if done and done[0]["status"] in ("STOPPED", "ROLLBACK_SUCCESSFUL", "ROLLBACK_FAILED"):
            sys.exit(f"AWS did not keep this version: {done[0].get('statusReason', done[0]['status'])}")
    sys.exit("AWS is still busy after 25 minutes. Look at the service in the ECS console.")


def down():
    me = aws("sts", "get-caller-identity")["Account"]
    if arn := service():
        aws("ecs", "delete-express-gateway-service", "--service-arn", arn)
        while service():
            time.sleep(10)
    aws("ecr", "delete-repository", "--repository-name", NAME, "--force", ok=("RepositoryNotFound",))
    kept = [p["Name"] for p in aws("ssm", "get-parameters-by-path", "--path", f"/{NAME}")["Parameters"]]
    for i in range(0, len(kept), 10):
        aws("ssm", "delete-parameters", "--names", *kept[i:i + 10])
    aws("iam", "delete-role-policy", "--role-name", RUNS, "--policy-name", "read-keys", ok=("NoSuchEntity",))
    for role, (_, policy) in POLICIES.items():
        aws("iam", "detach-role-policy", "--role-name", role, "--policy-arn", policy, ok=("NoSuchEntity",))
        aws("iam", "delete-role", "--role-name", role, ok=("NoSuchEntity",))
    print(f"Taken down in account ending {me[-4:]}. Check the load balancer page once: AWS removes it a little later.")


def aws_region() -> str:
    if region := os.environ.get("AWS_REGION") or subprocess.run(["aws", "configure", "get", "region"], capture_output=True, text=True).stdout.strip():
        return region
    sys.exit("No AWS region is set. Run: aws configure set region ap-south-1")


if __name__ == "__main__":
    {"up": up, "down": down}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
