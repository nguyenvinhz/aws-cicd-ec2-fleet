#!/usr/bin/env python3
"""Watch CodeCommit main for one change and deploy the exact commit to Lab Staging."""
import hashlib
import io
import json
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3

REGION = "us-east-1"
ACCOUNT = "471112951492"
APP = "cloudcomputing-r2-demo"
BUCKET = "cloudcomputing-r2-vinh-20261209-48b359"
INSTANCE = "i-011eacd0817586d31"
GROUP = {"applicationName": APP, "deploymentGroupName": "staging"}
REMOTE = f"https://git-codecommit.{REGION}.amazonaws.com/v1/repos/{APP}"
FILES = ("app", "scripts", "systemd", "tests", "appspec.yml", "README.md", ".gitattributes")


def timestamp():
    return datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")


def check_target(session, deploy):
    info = deploy.get_deployment_group(**GROUP)["deploymentGroupInfo"]
    selectors = info["ec2TagSet"]["ec2TagSetList"]
    tags = {(t["Key"], t["Value"], t["Type"]) for group in selectors for t in group}
    expected = {("Project", "CloudComputing-R2", "KEY_AND_VALUE"),
                ("Env", "staging", "KEY_AND_VALUE")}
    if (list(map(len, selectors)) != [1, 1] or tags != expected
            or info.get("autoScalingGroups") or info.get("onPremisesInstanceTagSet", {}).get("onPremisesTagSetList")
            or info["deploymentStyle"]["deploymentType"] != "IN_PLACE"
            or info["serviceRoleArn"] != f"arn:aws:iam::{ACCOUNT}:role/LabRole"
            or not info["autoRollbackConfiguration"]["enabled"]
            or "DEPLOYMENT_FAILURE" not in info["autoRollbackConfiguration"]["events"]):
        raise RuntimeError("Unexpected group, role or rollback settings")
    result = session.client("ec2").describe_instances(Filters=[
        {"Name": "tag:Project", "Values": ["CloudComputing-R2"]},
        {"Name": "tag:Env", "Values": ["staging"]}])
    fleet = [i for r in result["Reservations"] for i in r["Instances"]
             if i["State"]["Name"] != "terminated"]
    if len(fleet) != 1 or fleet[0]["InstanceId"] != INSTANCE or fleet[0]["State"]["Name"] != "running":
        raise RuntimeError("Expected exactly one running Lab Staging instance")
    if deploy.list_deployments(**GROUP, includeOnlyStatuses=[
            "Created", "Queued", "InProgress", "Ready", "Baking"])["deployments"]:
        raise RuntimeError("Staging deployment already in progress")


def archive(sha):
    # Fetch from CodeCommit in a fresh bare repository. Never run code from main here.
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            return subprocess.check_output(["git", "-C", tmp, *args])

        git("init", "--bare", "-q")
        git("-c", "credential.helper=", "-c", "credential.helper=!aws codecommit credential-helper $@",
            "-c", "credential.UseHttpPath=true", "fetch", "--quiet", "--depth=1", REMOTE, "main")
        if git("rev-parse", "FETCH_HEAD").decode().strip() != sha:
            raise RuntimeError("main changed during fetch")
        data = git("archive", "--format=zip", sha, *FILES)
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        bundle.getinfo("appspec.yml")
        for entry in bundle.infolist():
            if entry.filename.startswith("scripts/") and entry.filename.endswith(".sh"):
                if not (entry.external_attr >> 16) & 0o111:
                    raise RuntimeError("Non-executable hook: " + entry.filename)
    return data


def watch():
    session = boto3.Session(region_name=REGION)
    if session.client("sts").get_caller_identity()["Account"] != ACCOUNT:
        raise RuntimeError("Unexpected AWS account")
    source = session.client("codecommit")
    deploy = session.client("codedeploy")
    s3 = session.client("s3")

    def head():
        return source.get_branch(repositoryName=APP, branchName="main")["branch"]["commitId"]

    def event(name, **fields):
        print(json.dumps(dict(event=name, time=timestamp(), **fields)), flush=True)

    previous = head()
    event("waiting", account=ACCOUNT, region=REGION, repository=APP, branch="main", previous=previous)
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        time.sleep(5)
        sha = head()
        if sha != previous:
            break
    else:
        raise TimeoutError("No change on main in 10 minutes")

    event("detected", commit=sha)
    check_target(session, deploy)
    if not all(s3.get_public_access_block(Bucket=BUCKET)["PublicAccessBlockConfiguration"].values()):
        raise RuntimeError("S3 Block Public Access must be enabled")
    data = archive(sha)
    key = f"revisions/{sha}/{time.time_ns()}.zip"
    revision = dict(bucket=BUCKET, key=key, bundleType="zip")
    s3.put_object(Bucket=BUCKET, Key=key, Body=data, ServerSideEncryption="AES256", IfNoneMatch="*")
    event("uploaded", commit=sha, artifact=revision, sha256=hashlib.sha256(data).hexdigest())
    if head() != sha:
        raise RuntimeError("main changed before deployment")
    result = deploy.create_deployment(**GROUP, revision=dict(revisionType="S3", s3Location=revision),
                                      description=f"CloudShell main watcher source={sha}")
    deployment = result["deploymentId"]
    event("created", commit=sha, deploymentId=deployment, group="staging")
    deploy.get_waiter("deployment_successful").wait(
        deploymentId=deployment, WaiterConfig={"Delay": 3, "MaxAttempts": 120})
    event("succeeded", deploymentId=deployment)


if __name__ == "__main__":
    watch()
