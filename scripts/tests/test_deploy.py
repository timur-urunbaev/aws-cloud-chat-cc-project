"""Tests for deploy.py against a fake AWS. Run: python3 -m unittest discover -s scripts/tests"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import deploy

NETWORK = {"awsvpcConfiguration": {"subnets": ["subnet-1"], "securityGroups": ["sg-1"], "assignPublicIp": "DISABLED"}}


class FakeAws:
    """Keeps task definitions and services like ECS does, and records the changes."""

    def __init__(self):
        self.calls = []
        self.definitions = {}
        self.services = {}
        self.images = set()
        self.migration_exit = 0
        self.broken = set()  # services whose rollout fails
        for name in deploy.SERVICES:
            arn = self.register({
                "family": f"xop-dev-{name}",
                "cpu": "256",
                "containerDefinitions": [{
                    "name": name, "image": "python:3.12-slim", "command": ["python", "-c", "stub"],
                    "environment": [{"name": "ENVIRONMENT", "value": "dev"}],
                }],
            })  # fmt: skip
            self.services[name] = {
                "serviceName": name, "status": "ACTIVE", "taskDefinition": arn, "networkConfiguration": NETWORK,
                "deployments": [{"id": f"{name}-0", "status": "PRIMARY", "rolloutState": "COMPLETED"}],
            }  # fmt: skip

    def register(self, definition):
        revisions = self.definitions.setdefault(definition["family"], [])
        arn = f"arn:aws:ecs:r:1:task-definition/{definition['family']}:{len(revisions) + 1}"
        revisions.append({**definition, "taskDefinitionArn": arn, "revision": len(revisions) + 1, "status": "ACTIVE"})
        return arn

    def __call__(self, *args):
        action, options = args[1], dict(zip(args[2::2], args[3::2]))
        return getattr(self, action.replace("-", "_"))(options, args)

    def describe_images(self, options, _):
        if options["--image-ids"] not in self.images:
            raise deploy.AwsError("ImageNotFoundException")
        return {}

    def describe_task_definition(self, options, _):
        return {"taskDefinition": json.loads(json.dumps(self.definitions[options["--task-definition"]][-1]))}

    def register_task_definition(self, options, _):
        definition = json.loads(options["--cli-input-json"])
        assert not deploy.READ_ONLY & set(definition), "read-only fields sent"
        self.calls.append(("register", definition["family"]))
        return {"taskDefinition": {"taskDefinitionArn": self.register(definition)}}

    def describe_services(self, _, args):
        names = args[args.index("--services") + 1 :]
        for name in names:
            last = self.services.get(name, {}).get("deployments", [{}])[0]
            if last.get("rolloutState") == "IN_PROGRESS":
                last["polls"] = last.get("polls", 0) + 1
                if last["polls"] > 1:
                    last["rolloutState"] = "FAILED" if name in self.broken else "COMPLETED"
                    self.calls.append(("finished", name))
        return {"services": [self.services[n] for n in names if n in self.services]}

    def update_service(self, options, _):
        name = options["--service"]
        self.calls.append(("update", name))
        service = self.services[name]
        service["taskDefinition"] = options["--task-definition"]
        service["deployments"] = [{"id": f"{name}-new", "status": "PRIMARY", "rolloutState": "IN_PROGRESS"}]
        return {"service": service}

    def run_task(self, options, _):
        assert json.loads(options["--network-configuration"]) == NETWORK
        self.calls.append(("migrate", options["--task-definition"]))
        return {"tasks": [{"taskArn": "arn:aws:ecs:r:1:task/xop-dev/t1"}]}

    def describe_tasks(self, *_):
        return {"tasks": [{"lastStatus": "STOPPED", "containers": [{"exitCode": self.migration_exit}]}]}

    def did(self, kind):
        return [value for action, value in self.calls if action == kind]


class DeployTest(unittest.TestCase):
    def setUp(self):
        self.aws = FakeAws()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.git("init", "-q")
        env = {"ACCOUNT_ID": "111122223333", "AWS_REGION": "ap-south-1", "GITHUB_OUTPUT": "../out-unused"}
        for patch in (
            mock.patch.object(deploy, "aws", self.aws),
            mock.patch.object(deploy, "POLL_SECONDS", 0),
            mock.patch.dict(os.environ, env),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *identity, *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, *paths):
        for path in paths:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a") as file:
                file.write("x\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def commit_all(self):
        return self.commit(*[f"services/{n}/Dockerfile" for n in deploy.SERVICES], str(deploy.MIGRATIONS))

    def deploy(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            try:
                deploy.deploy_services()
            finally:
                self.output = output.getvalue()

    def plan(self):
        os.environ["GITHUB_OUTPUT"] = ".git/out"
        Path(".git/out").unlink(missing_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            deploy.plan()
        result = dict(line.split("=", 1) for line in Path(".git/out").read_text().splitlines())
        return {**result, "build": json.loads(result["build"])}

    def test_tag_changes_only_with_the_sources(self):
        first = self.commit("services/chat-api/Dockerfile", "services/mcp-taxi/Dockerfile")
        shared = self.commit("services/mcp-common/a.py")
        self.commit("README.md")
        self.assertEqual(deploy.image_tags(), {"chat-api": first, "mcp-taxi": shared})
        api = self.commit("services/api-common/a.py")
        self.assertEqual(deploy.image_tags(), {"chat-api": api, "mcp-taxi": shared})

    def test_plan_without_services(self):
        self.commit("README.md")
        self.assertEqual(self.plan(), {"build": [], "services": "false", "web": "false", "dev": "up"})

    def test_plan_builds_only_missing_images(self):
        tag = self.commit("services/chat-api/Dockerfile", "services/mcp-taxi/Dockerfile", "web/package.json")
        self.aws.images = {f"imageTag={tag}"}
        self.assertEqual(self.plan()["build"], [])
        newer = self.commit("services/chat-api/a.py")
        plan = self.plan()
        self.assertEqual(plan["build"], [{"name": "chat-api", "tag": newer}])
        self.assertEqual(plan["web"], "true")

    def test_plan_while_dev_is_destroyed(self):
        self.commit_all()
        for service in self.aws.services.values():
            service["status"] = "INACTIVE"
        plan = self.plan()
        self.assertEqual((plan["dev"], len(plan["build"])), ("down", 6))

    def test_order(self):
        self.commit_all()
        self.deploy()
        steps = [c for c in self.aws.calls if c[0] in ("migrate", "update", "finished")]
        mcp = set(deploy.MCP)
        self.assertEqual(steps[0], ("migrate", "arn:aws:ecs:r:1:task-definition/xop-dev-chat-api:2"))
        self.assertEqual({s for s in steps[1:5]}, {("update", n) for n in mcp})
        self.assertEqual({s for s in steps[5:9]}, {("finished", n) for n in mcp})
        self.assertEqual(
            steps[9:],
            [("update", "registry-api"), ("finished", "registry-api"), ("update", "chat-api"), ("finished", "chat-api")],
        )

    def test_revision_keeps_settings_and_drops_the_stub(self):
        tag = self.commit("services/chat-api/Dockerfile")
        self.deploy()
        container = self.aws.definitions["xop-dev-chat-api"][-1]["containerDefinitions"][0]
        self.assertEqual(container["image"], f"111122223333.dkr.ecr.ap-south-1.amazonaws.com/xop/chat-api:{tag}")
        self.assertNotIn("command", container)
        self.assertEqual(container["environment"], [{"name": "ENVIRONMENT", "value": "dev"}])
        self.assertEqual(self.aws.did("update"), ["chat-api"])
        self.assertEqual(self.aws.did("migrate"), [])
        self.assertIn("registry-api: no Dockerfile yet", self.output)

    def test_second_deploy_changes_nothing(self):
        self.commit_all()
        self.deploy()
        self.aws.calls.clear()
        self.deploy()
        self.assertEqual(self.aws.calls, [])

    def test_new_settings_from_terraform_are_rolled_out(self):
        self.commit_all()
        self.deploy()
        self.aws.calls.clear()
        stub = {**self.aws.definitions["xop-dev-mcp-food"][0]}
        stub["containerDefinitions"] = [{**stub["containerDefinitions"][0], "environment": [{"name": "NEW", "value": "1"}]}]
        self.aws.register(stub)
        self.deploy()
        self.assertEqual(self.aws.did("update"), ["mcp-food"])
        container = self.aws.definitions["xop-dev-mcp-food"][-1]["containerDefinitions"][0]
        self.assertEqual(container["environment"], [{"name": "NEW", "value": "1"}])

    def test_failed_migration_changes_no_service(self):
        self.commit_all()
        self.aws.migration_exit = 1
        with self.assertRaisesRegex(deploy.DeployError, "No service was changed"):
            self.deploy()
        self.assertEqual(self.aws.did("update"), [])

    def test_failed_rollout_stops_before_its_callers(self):
        self.commit_all()
        self.aws.broken = {"registry-api"}
        with self.assertRaisesRegex(deploy.DeployError, "registry-api"):
            self.deploy()
        self.assertNotIn("chat-api", self.aws.did("update"))

    def test_rollback_is_a_failure(self):
        """After a rollback the service is stable again, but on the old version."""
        self.aws.services["chat-api"]["deployments"] = [
            {"id": "rollback", "status": "PRIMARY", "rolloutState": "COMPLETED"},
            {"id": "mine", "status": "ACTIVE", "rolloutState": "FAILED", "rolloutStateReason": "tasks failed to start"},
        ]
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(deploy.DeployError):
            deploy.wait_for_rollouts({"chat-api": "mine"})

    def test_incomplete_environment(self):
        self.commit_all()
        del self.aws.services["chat-api"]
        with self.assertRaisesRegex(deploy.DeployError, "missing: chat-api"):
            self.deploy()
        self.assertEqual(self.aws.calls, [])


if __name__ == "__main__":
    unittest.main()
