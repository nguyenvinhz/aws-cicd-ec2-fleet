#!/usr/bin/env python3
"""AWS CloudShell: test the Week 3 Staging gate without pushing a broken commit."""
import argparse
import hashlib
import io
import json
import re
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REGION = "us-east-1"
ACCOUNT = "471112951492"
APP = "cloudcomputing-r2-demo"
GROUP = dict(applicationName=APP, deploymentGroupName="staging")
INSTANCE = "i-011eacd0817586d31"
BUCKET = "cloudcomputing-r2-vinh-20261209-48b359"
COMMIT = "7a766fe6bb9ffc3e33e9fa5738bbe30785f50f3f"
KEY = f"revisions/{COMMIT}/1797518652356050071.zip"
SHA256 = "07c6f87c821c27f65db1e9669e04197dfa0c63f3a21c9c7b9534509aee28fffb"
TOPIC = f"arn:aws:sns:{REGION}:{ACCOUNT}:cc-r2-alerts"
FAILURE = "cc-r2-deployment-failures"
EC2_ALARMS = [f"cc-r2-{INSTANCE}-{kind}" for kind in ("Instance", "System")]
LOG_GROUP = "/aws/events/cc-r2-deployments"
TZ = timezone(timedelta(hours=7))
FLEET = {
    INSTANCE: "staging",
    "i-0593ce6472b2a703d": "canary", "i-0398e84f3cf67d151": "canary",
    "i-08e27b4d0dc7daee2": "production", "i-0a78bb03ea8b5f887": "production",
}
ACTIVE = ["Created", "Queued", "InProgress", "Ready", "Baking"]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def pick(item, fields):
    return {k: item[k] for k in fields.split() if k in item}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def export(path, report):
    raw = json.dumps(report, default=str, indent=2)
    require(not re.search(r"@|https?://|(?:AKIA|ASIA)[A-Z0-9]{16}|\.pem\b|secretaccesskey|sessiontoken",
                          raw, re.I), "Review sensitive fields before export")
    temp = path.with_suffix(".tmp")
    temp.write_text(raw + "\n", encoding="utf-8")
    temp.replace(path)


def staging_copy(data):
    """Keep file permissions and all other entries from the verified Git archive."""
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(output, "w") as dst:
        require(src.namelist().count("app/config.json") == 1, "Invalid config entry")
        require(src.getinfo("scripts/predeploy-test.sh").external_attr >> 16 & 0o111,
                "Predeploy hook is not executable")
        for entry in src.infolist():
            content = src.read(entry)
            if entry.filename == "app/config.json":
                config = json.loads(content)
                require(config == dict(version="week2-good-2", healthy=True, preinstall_fail=False),
                        "Unexpected baseline config")
                config["preinstall_fail"] = True
                content = (json.dumps(config) + "\n").encode()
            dst.writestr(entry, content)
    return output.getvalue()


def blocked(summary):
    events = {e["lifecycleEventName"]: e for e in summary["lifecycleEvents"]}
    hook = events["BeforeInstall"]
    diag = hook.get("diagnostics", {})
    return (summary["status"] == hook["status"] == "Failed"
            and diag.get("scriptName") == "scripts/predeploy-test.sh"
            and re.search(r"\bexit (?:code )?42\b|exit=42\b",
                          diag.get("message", "") + "\n" + diag.get("logTail", "")) is not None
            and events["Install"]["status"] == "Skipped")


def poll(read, done, timeout, delay=5):
    deadline = time.monotonic() + timeout
    while True:
        value = read()
        if done(value):
            return value
        require(time.monotonic() < deadline, "Timed out waiting for AWS")
        time.sleep(delay)


def health(ssm):
    commands = ["set -e", "systemctl is-active --quiet codedeploy-agent",
                "systemctl is-active --quiet cc-r2-demo",
                "curl -fsS --max-time 5 -w '\\n%{http_code}' http://127.0.0.1:8080/health"]
    cmd = ssm.send_command(InstanceIds=[INSTANCE], DocumentName="AWS-RunShellScript",
                           Parameters={"commands": commands})["Command"]["CommandId"]
    rows = poll(lambda: ssm.list_command_invocations(CommandId=cmd, Details=True)["CommandInvocations"],
                lambda r: r and r[0]["Status"] not in ("Pending", "InProgress", "Delayed"), 90)
    require(rows[0]["Status"] == "Success", "SSM health check failed")
    payload, status = rows[0]["CommandPlugins"][0]["Output"].strip().rsplit("\n", 1)
    body = json.loads(payload)
    require(status == "200" and body == dict(status="ok", version="week2-good-2"),
            "Unexpected Staging /health")
    return dict(commandId=cmd, instance=INSTANCE, httpStatus=int(status), body=body)


def check_target(ec2, cd, cw):
    group = cd.get_deployment_group(**GROUP)["deploymentGroupInfo"]
    sets = group["ec2TagSet"]["ec2TagSetList"]
    require([len(s) for s in sets] == [1, 1] and
            {(t["Key"], t["Value"], t["Type"]) for s in sets for t in s} ==
            {("Env", "staging", "KEY_AND_VALUE"), ("Project", "CloudComputing-R2", "KEY_AND_VALUE")}
            and not group.get("autoScalingGroups") and not group.get("onPremisesInstanceTagFilters")
            and not group.get("onPremisesInstanceTagSet", {}).get("onPremisesTagSetList")
            and group["serviceRoleArn"] == f"arn:aws:iam::{ACCOUNT}:role/LabRole"
            and group["deploymentStyle"]["deploymentType"] == "IN_PLACE", "Unexpected Staging group")
    rb, alarms = group["autoRollbackConfiguration"], group["alarmConfiguration"]
    require(rb["enabled"] and {"DEPLOYMENT_FAILURE", "DEPLOYMENT_STOP_ON_ALARM"} <= set(rb["events"])
            and alarms["enabled"] and not alarms["ignorePollAlarmFailure"]
            and sorted(a["name"] for a in alarms["alarms"]) == EC2_ALARMS, "Check rollback and alarms")
    filters = [dict(Name="tag:Project", Values=["CloudComputing-R2"]),
               dict(Name="tag:Env", Values=["staging"])]
    machines = [i for r in ec2.describe_instances(Filters=filters)["Reservations"]
                for i in r["Instances"] if i["State"]["Name"] != "terminated"]
    require(len(machines) == 1 and machines[0]["InstanceId"] == INSTANCE
            and machines[0]["State"]["Name"] == "running"
            and {"Key": "Owner", "Value": "NguyenQuangVinh"} in machines[0]["Tags"],
            "Expected only the Staging target")
    status = ec2.describe_instance_status(InstanceIds=[INSTANCE])["InstanceStatuses"]
    require(status and all(status[0][k]["Status"] == "ok" for k in ("SystemStatus", "InstanceStatus")),
            "EC2 checks are not ready")
    require(not cd.list_deployments(**GROUP, includeOnlyStatuses=ACTIVE)["deployments"],
            "Deployment in progress")
    alarms = cw.describe_alarms(AlarmNames=EC2_ALARMS + [FAILURE])["MetricAlarms"]
    require(len(alarms) == 3 and all(a["ActionsEnabled"] and a["AlarmActions"] == [TOPIC]
            and a["StateValue"] == "OK" for a in alarms), "Wait for Staging and failure alarms to be OK")
    return group["lastSuccessfulDeployment"]["deploymentId"]


def collect_alerts(logs, cw, started, ids):
    messages = logs.filter_log_events(logGroupName=LOG_GROUP, startTime=int(started.timestamp()*1000))
    events = []
    for row in messages["events"]:
        event = json.loads(row["message"])
        d = event["detail"]
        if d.get("deploymentId") in ids and d.get("application") == APP:
            events.append(dict(time=event["time"], id=event["id"],
                               **pick(d, "deploymentId deploymentGroup application state")))
    metric = cw.get_metric_statistics(Namespace="CloudComputingR2/CodeDeploy",
        MetricName="DeploymentFailures", StartTime=started - timedelta(minutes=1),
        EndTime=datetime.now(timezone.utc), Period=60, Statistics=["Sum"])["Datapoints"]
    history = []
    for name in (FAILURE, EC2_ALARMS[0]):
        for row in cw.describe_alarm_history(AlarmName=name, StartDate=started)["AlarmHistoryItems"]:
            if row["HistoryItemType"] in ("StateUpdate", "Action"):
                entry = pick(row, "Timestamp AlarmName HistoryItemType HistorySummary")
                new = json.loads(row.get("HistoryData", "{}")).get("newState", {})
                if new:
                    entry.update(pick(new, "stateValue stateReason"))
                history.append(entry)
    return dict(events=events, deploymentFailures=metric, alarmHistory=history)


def run(mode, expected_history=None, checkpoint=None):
    import boto3
    session = boto3.Session(region_name=REGION)
    require(session.client("sts").get_caller_identity()["Account"] == ACCOUNT, "Wrong AWS account")
    cd, ec2, s3, cw, ssm, cc, logs = map(session.client, (
        "codedeploy", "ec2", "s3", "cloudwatch", "ssm", "codecommit", "logs"))

    def head():
        return cc.get_branch(repositoryName=APP, branchName="main")["branch"]["commitId"]

    def history():
        return {g: cd.list_deployments(applicationName=APP, deploymentGroupName=g)["deployments"]
                for g in ("staging", "canary", "production")}

    def detail(d):
        result = cd.get_deployment(deploymentId=d)["deploymentInfo"]
        require(result["applicationName"] == APP and result["deploymentGroupName"] == "staging",
                "Unexpected deployment target")
        return pick(result, "applicationName deploymentId deploymentGroupName status revision creator "
                    "createTime completeTime errorInformation rollbackInfo deploymentOverview")

    def completed(d):
        result = poll(lambda: detail(d), lambda x: x["status"] in ("Succeeded", "Stopped", "Failed"), 600)
        if result["status"] == "Stopped" and not cd.list_deployment_instances(
                deploymentId=d)["instancesList"]:
            result["instanceSummary"] = None
        else:
            result["instanceSummary"] = cd.get_deployment_instance(
                deploymentId=d, instanceId=INSTANCE)["instanceSummary"]
        return result

    start = datetime.now(TZ)
    print(ACCOUNT, REGION, start.isoformat(), mode, flush=True)
    before = history()
    require(expected_history is None or before == expected_history, "Unexpected deployment history")
    baseline = check_target(ec2, cd, cw)
    good = detail(baseline)
    location = good["revision"]["s3Location"]
    require(head() == COMMIT and good["status"] == "Succeeded"
            and (location["bucket"], location["key"]) == (BUCKET, KEY), "Unexpected source revision")
    require(all(s3.get_public_access_block(Bucket=BUCKET)["PublicAccessBlockConfiguration"].values()),
            "Check S3 public access block")
    obj = s3.get_object(Bucket=BUCKET, Key=KEY)
    data = obj["Body"].read()
    require(digest(data) == SHA256, "Wrong baseline ZIP")
    report = dict(account=ACCOUNT, region=REGION, start=start, mode=mode, historyBefore=before,
                  sourceCommit=COMMIT, baseline=baseline, baselineSHA256=SHA256, before=health(ssm))
    print("Staging ready", report["before"], flush=True)
    if mode == "check":
        return
    output = Path(f"staging-{start:%Y%m%d-%H%M%S}-{mode}.json")

    def save():
        export(output, report)
        if checkpoint:
            checkpoint(mode, report)

    require(not output.exists(), "Log already exists")
    save()
    print("Log", output, flush=True)
    try:
        if mode == "before-install":
            data = staging_copy(data)
            key = f"staging-tests/{COMMIT}/{start:%Y%m%dT%H%M%S}-exit42.zip"
            obj = s3.put_object(Bucket=BUCKET, Key=key, Body=data, IfNoneMatch="*",
                                ServerSideEncryption="AES256",
                                Tagging="Project=CloudComputing-R2&Owner=NguyenQuangVinh&Env=staging")
        else:
            key = KEY
        revision = dict(revisionType="S3", s3Location=dict(bucket=BUCKET, key=key,
                        bundleType="zip", eTag=obj["ETag"].strip('"')))
        report.update(testSHA256=digest(data), revision=revision)
        require(check_target(ec2, cd, cw) == baseline and head() == COMMIT and history() == before,
                "State changed before test")
        d = cd.create_deployment(**GROUP, revision=revision,
            description=f"Week 3 Staging {mode} based on {baseline}, source {COMMIT}")["deploymentId"]
        report["deploymentId"] = d
        print("Staging", d, flush=True)
        save()
        if mode == "alarm":
            current = poll(lambda: detail(d), lambda x: x["status"] not in ("Created", "Queued"), 180, 1)
            if current["status"] == "InProgress":
                cw.set_alarm_state(AlarmName=EC2_ALARMS[0], StateValue="ALARM",
                                   StateReason=f"Week 3 controlled Staging test {d}")
                report["simulatedAlarm"] = EC2_ALARMS[0]
                save()
        result = report["test"] = completed(d)
        save()
        if result["status"] in ("Failed", "Stopped"):
            link = poll(lambda: detail(d), lambda r: r.get("rollbackInfo", {}).get("rollbackDeploymentId"), 90)
            result["rollbackInfo"] = link["rollbackInfo"]
            rid = result["rollbackInfo"]["rollbackDeploymentId"]
            print("Automatic rollback", rid, flush=True)
            save()
            report["rollback"] = completed(rid)
        report["after"] = health(ssm)
        print("Health", report["after"], flush=True)
        report["historyAfter"] = history()
        report["mainAfter"] = head()
        save()
        require(all(report["historyAfter"][g] == before[g] for g in ("canary", "production"))
                and report["mainAfter"] == COMMIT, "Unexpected history change")
        if mode == "before-install":
            require(result["status"] == "Failed" and blocked(result["instanceSummary"]),
                    "BeforeInstall exit 42 and skipped Install not verified")
        else:
            require(result["status"] == "Stopped" and "alarm" in
                    str(result.get("errorInformation", {})).lower(), "Alarm stop not verified")
        rb = report["rollback"]
        require(rb["status"] == rb["instanceSummary"]["status"] == "Succeeded"
                and rb["rollbackInfo"]["rollbackTriggeringDeploymentId"] == d
                and rb["revision"]["s3Location"]["key"] == KEY
                and rb["revision"]["s3Location"]["bucket"] == BUCKET, "Wrong rollback")
        print("Verified", d, result["status"], rid, rb["status"], flush=True)
        deadline = time.monotonic() + 600
        while True:
            alerts = report["monitoring"] = collect_alerts(logs, cw, start, [d, rid])
            save()
            name = FAILURE if mode == "before-install" else EC2_ALARMS[0]
            sent = any(h["AlarmName"] == name and h["HistoryItemType"] == "Action"
                       and "successfully" in h["HistorySummary"].lower() and TOPIC in h["HistorySummary"]
                       for h in alerts["alarmHistory"])
            failed = any(e["deploymentId"] == d and e["state"] == "FAILURE" for e in alerts["events"])
            restored = any(e["deploymentId"] == rid and e["state"] == "SUCCESS" for e in alerts["events"])
            raised = any(h["AlarmName"] == name and h.get("stateValue") == "ALARM"
                         for h in alerts["alarmHistory"])
            if sent and raised and restored and (mode == "alarm" or (failed and
                    any(point["Sum"] >= 1 for point in alerts["deploymentFailures"]))):
                print("CloudWatch action verified. Check the actual SNS email separately.")
                report["verified"] = True
                break
            require(time.monotonic() < deadline, "Incomplete monitoring evidence")
            time.sleep(15)
    finally:
        report["checkedAt"] = datetime.now(TZ)
        save()
        print("Log", output, digest(output.read_bytes()))
    return report


def fleet_states(ec2):
    rows = ec2.describe_instances(InstanceIds=list(FLEET))["Reservations"]
    states = {}
    for row in rows:
        for machine in row["Instances"]:
            i = machine["InstanceId"]
            tags = {tag["Key"]: tag["Value"] for tag in machine["Tags"]}
            require(i in FLEET and tags.get("Env") == FLEET[i]
                    and tags.get("Project") == "CloudComputing-R2"
                    and tags.get("Owner") == "NguyenQuangVinh"
                    and machine.get("IamInstanceProfile", {}).get("Arn", "").endswith("/LabInstanceProfile"),
                    "Unexpected fleet identity")
            states[i] = machine["State"]["Name"]
    require(states.keys() == FLEET.keys(), "Incomplete EC2 inventory")
    return states


def deployments(cd, **options):
    return {g: cd.list_deployments(applicationName=APP, deploymentGroupName=g, **options)["deployments"]
            for g in ("staging", "canary", "production")}


def stop_machines(cd, ec2, targets):
    def idle():
        return not any(deployments(cd, includeOnlyStatuses=ACTIVE).values())

    poll(idle, bool, 600, 10)
    states = poll(lambda: fleet_states(ec2), lambda s: all(s[i] != "pending" for i in targets), 180)
    running = [i for i in targets if states[i] == "running"]
    if running:
        require(idle(), "Deployment started during shutdown")
        ec2.stop_instances(InstanceIds=running)
    return poll(lambda: fleet_states(ec2), lambda s: all(s[i] == "stopped" for i in targets), 300, 8)


def wait_for_alarms(cw, timeout):
    names = EC2_ALARMS + [FAILURE]

    def read():
        items = cw.describe_alarms(AlarmNames=names)["MetricAlarms"]
        states = {item["AlarmName"]: item["StateValue"] for item in items}
        require(set(states) == set(names), "Staging alarms missing")
        print(datetime.now(TZ).isoformat(timespec="seconds"), " ".join(states[n] for n in names), flush=True)
        return states

    return poll(read, lambda s: set(s.values()) == {"OK"}, timeout, 20)


def insights(logs, started, ids):
    require(ids and all(re.fullmatch("d-[A-Z0-9]+", d) for d in ids), "Invalid query IDs")
    query = ("fields @timestamp as eventTime, detail.deploymentId as deploymentId, "
             "detail.state as state, detail.deploymentGroup as groupName "
             f"| filter detail.application = '{APP}' and detail.deploymentId in {json.dumps(ids)} "
             "| sort @timestamp asc | limit 50")
    qid = logs.start_query(logGroupName=LOG_GROUP, startTime=int(started.timestamp())-60,
                           endTime=int(time.time())+1, queryString=query)["queryId"]
    result = poll(lambda: logs.get_query_results(queryId=qid),
                  lambda r: r["status"] not in ("Running", "Scheduled"), 120, 2)
    require(result["status"] == "Complete", "Logs Insights query failed")
    rows = [{f["field"]: f["value"] for f in row if not f["field"].startswith("@")}
            for row in result["results"]]
    return dict(queryId=qid, logGroup=LOG_GROUP, results=rows)


def day22():
    """Run both Staging cases once, checkpoint progress and stop only the verified fleet."""
    import boto3
    session = boto3.Session(region_name=REGION)
    require(session.client("sts").get_caller_identity()["Account"] == ACCOUNT, "Wrong AWS account")
    ec2, cd, cw, logs = map(session.client, ("ec2", "codedeploy", "cloudwatch", "logs"))
    start = datetime.now(TZ)
    output = Path(f"staging-{start:%Y-%m-%d}.json")
    report = dict(accountId=ACCOUNT, region=REGION, application=APP, startedAt=start,
                  scriptSHA256=digest(Path(__file__).read_bytes()), tests={})
    report["initialFleet"] = fleet_states(ec2)
    with output.open("x", encoding="utf-8") as f:
        f.write("{}\n")

    def checkpoint(name, data):
        report["tests"][name] = data
        export(output, report)

    def log_error(phase, exc):
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
        reason = str(exc) if isinstance(exc, RuntimeError) else code
        report.setdefault("errors", []).append(dict(phase=phase, reason=reason))
        print("Check", phase, reason, flush=True)

    print(ACCOUNT, REGION, start.isoformat(), "Output", output, flush=True)
    phase = "preflight"
    try:
        before = report["historyBefore"] = deployments(cd)
        export(output, report)
        require(len(before["staging"]) == 9 and before["staging"][0] == "d-HE7KAR4FN"
                and before["canary"] == ["d-TNNZYOJHN"] and before["production"] == ["d-X3R53LJHN"],
                "History changed. Inspect existing deployments before any retry.")
        require(not any(deployments(cd, includeOnlyStatuses=ACTIVE).values()), "Deployment in progress")
        states = report["isolatedFleet"] = stop_machines(cd, ec2, set(FLEET) - {INSTANCE})
        if states[INSTANCE] == "stopping":
            states = poll(lambda: fleet_states(ec2), lambda s: s[INSTANCE] == "stopped", 180)
        if states[INSTANCE] == "stopped":
            ec2.start_instances(InstanceIds=[INSTANCE])
        ec2.get_waiter("instance_status_ok").wait(InstanceIds=[INSTANCE])
        report["alarmsBefore"] = wait_for_alarms(cw, 720)
        phase = "before-install"
        first = run(phase, before, checkpoint)
        print("Capture cc-r2-week3 and the SNS email for", first["deploymentId"], flush=True)
        phase = "alarm recovery"
        report["alarmsBetween"] = wait_for_alarms(cw, 1500)
        phase = "alarm"
        second = run(phase, first["historyAfter"], checkpoint)
        report["alarmsAfter"] = wait_for_alarms(cw, 360)
        phase = "monitoring"
        ids = [t[k]["deploymentId"] for t in (first, second) for k in ("test", "rollback")]
        report["monitoring"] = collect_alerts(logs, cw, start, ids)
        report["logsInsights"] = insights(logs, start, ids)
        require(any(r.get("deploymentId") == ids[0] and r.get("state") == "FAILURE"
                    for r in report["logsInsights"]["results"]), "Missing failure in Logs Insights")
    except Exception as exc:
        log_error(phase, exc)
    finally:
        try:
            report["shutdown"] = dict(requestedAt=datetime.now(TZ))
            final = stop_machines(cd, ec2, FLEET)
            report["shutdown"].update(instanceStates=final, checkedAt=datetime.now(TZ))
            print("Confirmed stopped:", len(final), flush=True)
            report["historyAfter"] = deployments(cd)
        except Exception as exc:
            log_error("shutdown", exc)
        report["finishedAt"] = datetime.now(TZ)
        export(output, report)
        print("Download", output, digest(output.read_bytes()), flush=True)
    require(not report.get("errors"), "Check the report before any retry")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="check", choices=["check", "before-install", "alarm", "day22"])
    mode = parser.parse_args().mode
    if mode == "day22":
        day22()
    else:
        run(mode)
