#!/usr/bin/env python3
"""Deploys the services to `envs/dev`. Used by .github/workflows/deploy.yml.

deploy.py plan      what to build and whether dev is running, as job outputs
deploy.py services  migrate the database, then roll out the images of this commit

A service is deployed once `services/<name>/Dockerfile` exists. Until then it keeps
the stub from Terraform. Environment: ACCOUNT_ID, AWS_REGION.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

CLUSTER = "xop-dev"
PROJECT = "xop"
MCP = ["mcp-taxi", "mcp-food", "mcp-billing", "mcp-commerce"]
# Service Connect: what is called goes before its callers.
WAVES = [MCP, ["registry-api"], ["chat-api"]]
SERVICES = [name for wave in WAVES for name in wave]
# All migrations live with chat-api (specs/001-chat-core/plan.md).
MIGRATIONS = Path("services/chat-api/alembic.ini")
MIGRATE = ["alembic", "upgrade", "head"]

POLL_SECONDS = 10
ROLLOUT_TIMEOUT = 15 * 60
MIGRATION_TIMEOUT = 10 * 60

# describe-task-definition returns these, register-task-definition rejects them.
READ_ONLY = {
    "taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities",
    "registeredAt", "registeredBy", "deregisteredAt",
}  # fmt: skip


class DeployError(Exception):
    pass


class AwsError(DeployError):
    pass


def run(*args: str) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AwsError(f"{' '.join(args[:3])}: {result.stderr.strip()}")
    return result.stdout


def aws(*args: str) -> dict:
    return json.loads(run("aws", *args, "--output", "json") or "{}")


# --- Images ---


def sources(name: str) -> list[str]:
    """Paths an image is built from."""
    shared = ["services/mcp-common", "fixtures"] if name in MCP else ["services/api-common"]
    return [f"services/{name}", *shared, ".dockerignore"]


def image_tags() -> dict[str, str]:
    """Tag by service: the last commit that changed its sources.

    An unchanged service keeps its tag, so it is neither built nor restarted.
    """
    return {
        name: run("git", "log", "-1", "--format=%H", "--", *sources(name)).strip()
        for name in SERVICES
        if Path(f"services/{name}/Dockerfile").is_file()
    }


def image_exists(name: str, tag: str) -> bool:
    try:
        aws("ecr", "describe-images", "--repository-name", f"{PROJECT}/{name}", "--image-ids", f"imageTag={tag}")
    except AwsError as error:
        if "ImageNotFoundException" in str(error):
            return False
        raise
    return True


def image_uri(name: str, tag: str) -> str:
    registry = f"{os.environ['ACCOUNT_ID']}.dkr.ecr.{os.environ['AWS_REGION']}.amazonaws.com"
    return f"{registry}/{PROJECT}/{name}:{tag}"


# --- ECS ---


def running_services() -> dict[str, dict]:
    """ECS services by name. Empty while dev is destroyed."""
    try:
        found = aws("ecs", "describe-services", "--cluster", CLUSTER, "--services", *SERVICES)["services"]
    except AwsError as error:
        if "ClusterNotFoundException" in str(error):
            return {}
        raise
    return {s["serviceName"]: s for s in found if s["status"] == "ACTIVE"}


def prepare_task_definition(name: str, image: str) -> str:
    """ARN of a revision that runs `image`, registered if there is none yet.

    Starts from the newest revision, not from the one in use: Terraform registers
    changed variables and secrets there but leaves the service to CI.
    """
    newest = aws("ecs", "describe-task-definition", "--task-definition", f"{CLUSTER}-{name}")["taskDefinition"]
    container = newest["containerDefinitions"][0]
    if container["image"] == image and "command" not in container:
        return newest["taskDefinitionArn"]

    container["image"] = image
    container.pop("command", None)  # the stub; a real image brings its own CMD
    definition = {k: v for k, v in newest.items() if k not in READ_ONLY}
    definition["tags"] = [{"key": "project", "value": PROJECT}, {"key": "component", "value": name}]
    registered = aws("ecs", "register-task-definition", "--cli-input-json", json.dumps(definition))
    return registered["taskDefinition"]["taskDefinitionArn"]


def short(arn: str) -> str:
    return arn.rsplit("/", 1)[-1]


def migrate(service: dict, task_definition: str) -> None:
    """Runs the migrations as a one-off task in the network of `service`."""
    log(f"migrations: {' '.join(MIGRATE)} with {short(task_definition)}")
    overrides = {"containerOverrides": [{"name": service["serviceName"], "command": MIGRATE}]}
    started = aws(
        "ecs", "run-task",
        "--cluster", CLUSTER,
        "--task-definition", task_definition,
        "--launch-type", "FARGATE",
        "--network-configuration", json.dumps(service["networkConfiguration"]),
        "--overrides", json.dumps(overrides),
        "--propagate-tags", "TASK_DEFINITION",
    )  # fmt: skip
    if not started["tasks"]:
        raise DeployError(f"migrations did not start: {started.get('failures')}")
    arn = started["tasks"][0]["taskArn"]

    deadline = time.monotonic() + MIGRATION_TIMEOUT
    while time.monotonic() < deadline:
        found = aws("ecs", "describe-tasks", "--cluster", CLUSTER, "--tasks", arn)["tasks"]
        if found and found[0]["lastStatus"] == "STOPPED":
            code = found[0]["containers"][0].get("exitCode")
            if code == 0:
                log("migrations: done")
                return
            raise DeployError(
                f"migrations failed, exit code {code}: {found[0].get('stoppedReason')}. No service was changed. "
                f"Log: group /{CLUSTER}/{service['serviceName']}, task {short(arn)}"
            )
        time.sleep(POLL_SECONDS)
    raise DeployError(f"migrations still run after {MIGRATION_TIMEOUT // 60} min, task {short(arn)}")


def start_rollout(name: str, task_definition: str) -> str:
    """Returns the id of the new ECS deployment."""
    service = aws(
        "ecs", "update-service", "--cluster", CLUSTER, "--service", name, "--task-definition", task_definition
    )["service"]
    log(f"{name}: rolling out {short(task_definition)}")
    return next(d["id"] for d in service["deployments"] if d["status"] == "PRIMARY")


def wait_for_rollouts(deployments: dict[str, str]) -> None:
    """Waits until every deployment (id by service) is complete.

    `aws ecs wait services-stable` is not enough: it also succeeds when the circuit
    breaker has put the old version back.
    """
    left = dict(deployments)
    failed = []
    deadline = time.monotonic() + ROLLOUT_TIMEOUT
    while left and time.monotonic() < deadline:
        found = aws("ecs", "describe-services", "--cluster", CLUSTER, "--services", *left)["services"]
        for service in found:
            name = service["serviceName"]
            current = next((d for d in service["deployments"] if d["id"] == left[name]), None)
            if current and current["status"] == "PRIMARY" and current["rolloutState"] == "COMPLETED":
                log(f"{name}: ok")
                del left[name]
            elif current is None or current["status"] != "PRIMARY" or current["rolloutState"] == "FAILED":
                reason = (current or {}).get("rolloutStateReason", "replaced by another deployment")
                log(f"{name}: FAILED, {reason}")
                failed.append(name)
                del left[name]
        if left:
            time.sleep(POLL_SECONDS)
    if failed:
        raise DeployError(f"ECS puts the previous version back: {', '.join(failed)}. Logs: /{CLUSTER}/<service>")
    if left:
        raise DeployError(f"not ready after {ROLLOUT_TIMEOUT // 60} min: {', '.join(left)}")


# --- Commands ---


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {message}", flush=True)


def plan() -> None:
    tags = image_tags()
    missing = [{"name": name, "tag": tag} for name, tag in tags.items() if not image_exists(name, tag)]
    outputs = {
        "build": json.dumps(missing),
        "services": str(bool(tags)).lower(),
        "web": str(Path("web/package.json").is_file()).lower(),
        "dev": "up" if running_services() else "down",
    }
    for key, value in outputs.items():
        log(f"{key} = {value}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as file:
        file.writelines(f"{key}={value}\n" for key, value in outputs.items())
    if outputs["dev"] == "down":
        print("::notice::dev is not running. Images are built; run this workflow again after scripts/morning-up.sh.")


def deploy_services() -> None:
    tags = image_tags()
    services = running_services()
    absent = [name for name in SERVICES if name not in services]
    if absent:
        raise DeployError(f"dev is not complete, missing: {', '.join(absent)}. Wait for morning-up.sh, then run again.")

    wanted = {name: prepare_task_definition(name, image_uri(name, tag)) for name, tag in tags.items()}
    changed = {name: arn for name, arn in wanted.items() if services[name]["taskDefinition"] != arn}
    for name in SERVICES:
        if name not in changed:
            log(f"{name}: {'unchanged' if name in wanted else 'no Dockerfile yet, keeps the stub'}")

    # Before any service: new code needs the new schema. Old code runs on it for a
    # few minutes, so a migration must not break the version before it.
    if "chat-api" in changed:
        if MIGRATIONS.is_file():
            migrate(services["chat-api"], changed["chat-api"])
        else:
            log(f"migrations: skipped, no {MIGRATIONS}")

    for wave in WAVES:
        started = {name: start_rollout(name, changed[name]) for name in wave if name in changed}
        if started:
            wait_for_rollouts(started)


def main() -> int:
    commands = {"plan": plan, "services": deploy_services}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        commands[sys.argv[1]]()
    except DeployError as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
