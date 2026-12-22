#!/usr/bin/env python3
"""Repeat only the missed alarm test. Keep the app unchanged and extend BeforeInstall."""
import io
import json
import runpy
import time
import zipfile
from datetime import datetime
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE / "verify-staging.py"
PRIOR = Path("staging-2026-12-22.json")
OUTPUT = Path("alarm-2026-12-22.json")


def delayed_zip(data):
    hook = "scripts/predeploy-test.sh"
    delay = b'\n[[ "${DEPLOYMENT_GROUP_NAME:-}" == staging ]] || exit 1\nsleep 90\n'
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        if src.namelist().count(hook) != 1 or not src.getinfo(hook).external_attr >> 16 & 0o111:
            raise ValueError("Unexpected BeforeInstall hook")
        for entry in src.infolist():
            dst.writestr(entry, src.read(entry) + (delay if entry.filename == hook else b""))
    return out.getvalue()


def main():
    import boto3
    prior = json.loads(PRIOR.read_bytes())
    # The first run was uploaded to CloudShell as lab22.py.
    base = next(p for p in (BASE, HERE / "lab22.py")
                if p.exists() and sha256(p.read_bytes()).hexdigest() == prior["scriptSHA256"])
    m = runpy.run_path(str(base))
    require, export, poll = m["require"], m["export"], m["poll"]
    session = boto3.Session(region_name=m["REGION"])
    require(session.client("sts").get_caller_identity()["Account"] == m["ACCOUNT"], "Wrong account")
    ec, cd, cw, s3, cc, ssm, logs = map(session.client, (
        "ec2", "codedeploy", "cloudwatch", "s3", "codecommit", "ssm", "logs"))
    start = datetime.now(m["TZ"])
    states = m["fleet_states"](ec)
    require(all(v == "stopped" for k, v in states.items() if k != m["INSTANCE"])
            and states[m["INSTANCE"]] == "running", "Only Staging should be running")
    prior_history = prior["historyAfter"]
    require(prior_history["staging"][0] == "d-T6F4B0GIN"
            and prior["tests"]["alarm"]["test"]["status"] == "Succeeded"
            and m["deployments"](cd) == prior_history, "Inspect history before retrying")
    result = dict(accountId=m["ACCOUNT"], region=m["REGION"], startedAt=start,
                  historyBefore=prior_history, initialFleet=states, delaySeconds=90,
                  scriptSHA256=m["digest"](Path(__file__).read_bytes()),
                  firstRunSHA256=m["digest"](PRIOR.read_bytes()))
    OUTPUT.touch(exist_ok=False)

    def save():
        export(OUTPUT, result)

    def head():
        return cc.get_branch(repositoryName=m["APP"], branchName="main")["branch"]["commitId"]

    def detail(d):
        row = cd.get_deployment(deploymentId=d)["deploymentInfo"]
        require(all(row[k] == v for k, v in m["GROUP"].items()), "Wrong target")
        return m["pick"](row, "deploymentId deploymentGroupName status revision creator createTime "
                              "completeTime errorInformation rollbackInfo deploymentOverview additionalDeploymentStatusInfo")

    try:
        save()
        ec.get_waiter("instance_status_ok").wait(InstanceIds=[m["INSTANCE"]])
        result["alarmsBefore"] = m["wait_for_alarms"](cw, 720)
        require(m["check_target"](ec, cd, cw) == prior_history["staging"][0]
                and head() == m["COMMIT"], "Staging baseline changed")
        result["before"] = m["health"](ssm)
        bucket = m["BUCKET"]
        require(all(s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"].values()),
                "Check S3 privacy")
        data = s3.get_object(Bucket=bucket, Key=m["KEY"])["Body"].read()
        require(m["digest"](data) == m["SHA256"], "Unexpected baseline ZIP")
        copy = delayed_zip(data)
        key = f"staging-tests/{m['COMMIT']}/{start:%Y%m%dT%H%M%S}-alarm.zip"
        obj = s3.put_object(Bucket=bucket, Key=key, Body=copy, IfNoneMatch="*",
                            ServerSideEncryption="AES256",
                            Tagging="Project=CloudComputing-R2&Owner=NguyenQuangVinh&Env=staging")
        revision = dict(revisionType="S3", s3Location=dict(bucket=bucket, key=key,
                        bundleType="zip", eTag=obj["ETag"].strip('"')))
        result.update(sourceCommit=m["COMMIT"], baselineSHA256=m["SHA256"], testSHA256=m["digest"](copy))
        save()
        require(m["check_target"](ec, cd, cw) == prior_history["staging"][0]
                and head() == m["COMMIT"] and m["deployments"](cd) == prior_history, "State changed")
        d = cd.create_deployment(**m["GROUP"], revision=revision,
            description="Week 3 controlled alarm retry, unchanged week2-good-2 app, 90s BeforeInstall pause")["deploymentId"]
        result["deploymentId"] = d
        print("Staging", d, flush=True)
        save()
        alarm = m["EC2_ALARMS"][0]
        result["simulations"] = []
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            test = result["test"] = detail(d)
            if test["status"] in ("Failed", "Stopped", "Succeeded"):
                break
            if test["status"] == "InProgress" and len(result["simulations"]) < 2:
                a = cw.describe_alarms(AlarmNames=[alarm])["MetricAlarms"][0]
                if a["StateValue"] == "OK" and a["AlarmActions"] == [m["TOPIC"]] and a["ActionsEnabled"]:
                    cw.set_alarm_state(AlarmName=alarm, StateValue="ALARM",
                                       StateReason=f"Week 3 controlled Staging retry {d}")
                    result["simulations"].append(dict(alarm=alarm, at=datetime.now(m["TZ"])))
                    save()
            time.sleep(4)
        print("CodeDeploy", d, test["status"], test.get("errorInformation"), flush=True)
        save()
        if test["status"] in ("Failed", "Stopped"):
            test = result["test"] = poll(lambda: detail(d),
                lambda x: x.get("rollbackInfo", {}).get("rollbackDeploymentId"), 120)
            rid = test["rollbackInfo"]["rollbackDeploymentId"]
            print("Rollback", rid, flush=True)
            save()
            rb = result["rollback"] = poll(lambda: detail(rid),
                lambda x: x["status"] in ("Failed", "Stopped", "Succeeded"), 600)
            save()
            for dep in (test, rb):
                if m["INSTANCE"] in cd.list_deployment_instances(deploymentId=dep["deploymentId"])["instancesList"]:
                    dep["instanceSummary"] = cd.get_deployment_instance(
                        deploymentId=dep["deploymentId"], instanceId=m["INSTANCE"])["instanceSummary"]
        result["after"] = m["health"](ssm)
        result["mainAfter"] = head()
        result["alarmsAfter"] = m["wait_for_alarms"](cw, 360)
        result["historyAfter"] = m["deployments"](cd)
        save()
        since = datetime.fromisoformat(prior["startedAt"])
        ids = [i for i in result["historyAfter"]["staging"] if i not in prior["historyBefore"]["staging"]]
        result["monitoring"] = m["collect_alerts"](logs, cw, since, ids)
        result["logsInsights"] = m["insights"](logs, since, ids)
        save()
        require(test["status"] == "Stopped" and "alarm" in str(test.get("errorInformation", {})).lower()
                and rb["status"] == "Succeeded" and rb["revision"]["s3Location"]["key"] == m["KEY"]
                and rb["rollbackInfo"]["rollbackTriggeringDeploymentId"] == d
                and result["historyAfter"] == dict(prior_history, staging=[rid, d] + prior_history["staging"])
                and result["mainAfter"] == m["COMMIT"], "Review alarm and rollback evidence")
        result["verified"] = True
    finally:
        save()
        final = m["stop_machines"](cd, ec, m["FLEET"])
        result["shutdown"] = dict(instanceStates=final, checkedAt=datetime.now(m["TZ"]))
        save()
        print("Stopped", len(final), OUTPUT, m["digest"](OUTPUT.read_bytes()))


if __name__ == "__main__":
    main()
