"""Isolated Staging trials. A repeat resumes collection from the recorded deployment IDs."""
import hashlib
import json
import re
import subprocess as sp
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import alb29 as a
import release29 as r
from alb29 import data, check, save, now
from publish29 import CLONE, FILES, git, set_config, tests

ALARM = "cc-r2-deployment-failures"
GROUP = dict(applicationName=a.APP, deploymentGroupName="staging")
INSTANCE = a.FLEET["staging"][0]
CASES = ("blocked", "unhealthy")


def artifacts(case):
    work = (Path.cwd() / ("trial-" + case))
    git("worktree", "add", "--detach", str(work), data["releaseCommit"])
    set_config(work, "week4-" + case, blocked=case == "blocked", healthy=case != "unhealthy")
    result = tests(work, case + ".log", 42 if case == "blocked" else 0)
    git("commit", "-m", "test staging " + case + " in week 4", cwd=work)
    sha = git("rev-parse", "HEAD", cwd=work)
    check(git("rev-parse", "HEAD^", cwd=work) == data["releaseCommit"], "Wrong trial parent")
    b = sp.check_output(["git", "archive", "--format=zip", sha, *FILES], cwd=work)
    key = f"staging-tests/{sha}/{time.time_ns()}-{case}.zip"
    obj = a.s3.put_object(Bucket=r.BUCKET, Key=key, Body=b, ServerSideEncryption="AES256",
                          Tagging="Project=CloudComputing-R2&Owner=NguyenQuangVinh&Env=staging", IfNoneMatch="*")
    loc = dict(bucket=r.BUCKET, key=key, eTag=obj["ETag"].strip('"'), bundleType="zip")
    check(a.s3.get_object(Bucket=r.BUCKET, Key=key)["Body"].read() == b, "S3 readback differed")
    return dict(commit=sha, tests=result, sha256=hashlib.sha256(b).hexdigest(),
                revision=dict(revisionType="S3", s3Location=loc))


def detail(did):
    return a.cd.get_deployment(deploymentId=did)["deploymentInfo"]


def collect(did):
    info = a.wait(lambda: detail(did), lambda row: row["status"] not in a.ACTIVE, 720, 4)
    check(all(info[k] == v for k, v in GROUP.items()), "Unexpected group")
    row = a.pick(info, "applicationName deploymentGroupName deploymentId deploymentConfigName status creator "
                 "revision createTime completeTime deploymentOverview rollbackInfo errorInformation")
    row["instances"] = {}
    for i in a.cd.list_deployment_instances(deploymentId=did)["instancesList"]:
        check(i == INSTANCE, "Unexpected instance")
        target = a.cd.get_deployment_instance(deploymentId=did, instanceId=i)["instanceSummary"]
        events = []
        for e in target["lifecycleEvents"]:
            ev = a.pick(e, "lifecycleEventName status startTime endTime")
            if e["status"] == "Failed":
                diag = a.pick(e.get("diagnostics", {}), "errorCode scriptName message logTail")
                # Preserve hook diagnostics without HTTP URLs from application output.
                ev["diagnostics"] = {k: re.sub(r"https?://\S+", "[url]", v) for k, v in diag.items()}
            events.append(ev)
        row["instances"][i] = dict(status=target["status"], events=events)
    data.setdefault("faultDeployments", {})[did] = row
    save()
    print(did, row["status"], flush=True)
    return row


def alerts():
    start = datetime.fromisoformat(data["startedAt"])
    rows = a.cw.describe_alarm_history(AlarmName=ALARM, StartDate=start, MaxRecords=100)["AlarmHistoryItems"]
    changes = []
    for row in rows:
        if row["HistoryItemType"] in ("StateUpdate", "Action"):
            e = a.pick(row, "Timestamp HistoryItemType HistorySummary")
            e.update(a.pick(json.loads(row["HistoryData"]).get("newState", {}), "stateValue stateReason"))
            changes.append(e)
    metric = a.cw.get_metric_statistics(Namespace="CloudComputingR2/CodeDeploy", MetricName="DeploymentFailures",
        StartTime=start-timedelta(minutes=1), EndTime=datetime.now(a.TZ), Period=60, Statistics=["Sum"])["Datapoints"]
    data["notifications"] = dict(time=now(), alarm=ALARM, history=changes, metric=metric,
                                 dashboard=a.cw.get_dashboard(DashboardName="cc-r2-week3")["DashboardName"])
    save()
    return changes


def other_history():
    h = a.history()
    return {k: h[k] for k in a.GROUPS}


def trial(case):
    check(data["finalResponse"]["http"] == 200 and data["finalRule"]["weights"] == dict(canary=0, production=100),
          "Production not verified")
    check(a.head() == data["releaseCommit"], "Unexpected main")
    if case == "unhealthy":
        check(data["faults"]["blocked"]["done"], "First case pending")
    before = data.setdefault("beforeFaults", other_history())
    check(before == other_history(), "Canary or Production changed")
    faults = data.setdefault("faults", {})
    if case not in faults:
        check(a.idle(), "Deployment in progress")
        state = a.verify_group("staging")
        check(state["deploymentStyle"]["deploymentOption"] == "WITHOUT_TRAFFIC_CONTROL", "Unexpected Staging")
        did = state["lastSuccessfulDeployment"]["deploymentId"]
        check(detail(did)["revision"]["s3Location"]["key"] == data["revision"]["s3Location"]["key"], "Check ZIP")
        probe = a.health()
        a.validate(probe, a.FLEET)
        r.verify_zip()
        observed = r.ready(0)
        faults[case] = dict(start=now(), previousId=did, healthBefore=probe, readiness=observed, **artifacts(case))
        save()
    trial = faults[case]
    if "id" not in trial:
        check(not trial.get("creating") and a.idle() and a.head() == data["releaseCommit"], "Check pending request")
        a.verify_group("staging")
        r.ready(0)
        trial["creating"] = now()
        save()
        trial["id"] = a.cd.create_deployment(**GROUP, revision=trial["revision"],
            description=f"week 4 staging {case} source={trial['commit']}")["deploymentId"]
        save()
    did = trial["id"]
    print(case, did, flush=True)
    failed = collect(did)
    check(failed["status"] == "Failed", "Review expected failure")
    events = {e["lifecycleEventName"]: e for e in failed["instances"][INSTANCE]["events"]}
    name, token = ("BeforeInstall", "42") if case == "blocked" else ("ValidateService", "503")
    log = json.dumps(events[name].get("diagnostics", {}))
    check(events[name]["status"] == "Failed" and token in log, "Inspect hook diagnostics")
    check(events["Install"]["status"] == ("Skipped" if case == "blocked" else "Succeeded"), "Install state")
    link = a.wait(lambda: detail(did).get("rollbackInfo", {}), lambda row: row.get("rollbackDeploymentId"), 120, 4)
    failed["rollbackInfo"] = link
    trial["rollbackId"] = link["rollbackDeploymentId"]
    save()
    restored = collect(trial["rollbackId"])
    check(restored["status"] == "Succeeded" and restored["revision"]["s3Location"]["key"] ==
          data["revision"]["s3Location"]["key"], "Check recovery")
    trial["healthAfter"] = a.health()
    a.validate(trial["healthAfter"], a.FLEET)
    trial["historyAfter"] = other_history()
    check(trial["historyAfter"] == before and a.head() == data["releaseCommit"], "Other groups changed")
    r.verify_zip()
    save()
    print("Restored 5/5 HTTP 200. Checking notification history.", flush=True)
    start = datetime.fromisoformat(trial["start"])
    def sent(history):
        return any(row["Timestamp"] >= start and row["HistoryItemType"] == "Action" and
                   "Successfully executed action" in row["HistorySummary"] for row in history)
    history = a.wait(alerts, sent, 360, 10)
    trial["notification"] = [row for row in history if row["Timestamp"] >= start]
    save()
    print("SNS action confirmed. Waiting for all alarms OK.", flush=True)
    trial["alarmsAfter"] = a.wait(a.alarms, lambda m: set(m.values()) == {"OK"}, 1200, 10)
    alerts()
    trial["done"] = now()
    data["afterFaults"] = other_history()
    data["mainAfterFaults"] = a.head()
    save()
    print(case, "verified", name, token, trial["rollbackId"], "11/11 OK", flush=True)


def show():
    for case, trial in data.get("faults", {}).items():
        print(case, trial["id"], "|", "BeforeInstall exit 42" if case == "blocked" else "ValidateService HTTP 503",
              "| rollback", trial.get("rollbackId"))
        for did in (trial["id"], trial.get("rollbackId")):
            if did not in data.get("faultDeployments", {}):
                continue
            d = data["faultDeployments"][did]
            events = d["instances"].get(INSTANCE, {}).get("events", [])
            print(did, d["status"], *[e["lifecycleEventName"]+"="+e["status"] for e in events
                  if e["lifecycleEventName"] in ("BeforeInstall", "Install", "ValidateService")])
        if trial.get("healthAfter"):
            print("Staging /health", trial["healthAfter"]["responses"][INSTANCE])
    for row in reversed(data.get("notifications", {}).get("history", [])):
        print(str(row["Timestamp"])[:19], "UTC", row.get("stateValue", row["HistorySummary"]))
    print("CloudWatch", ALARM, a.alarms()[ALARM])


if __name__ == "__main__":
    a.execute(dict(blocked=lambda: trial("blocked"), unhealthy=lambda: trial("unhealthy"), alerts=alerts, show=show))
