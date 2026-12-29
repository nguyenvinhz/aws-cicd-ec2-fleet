"""Separate CloudShell commands for the two operator approvals and the 300 ALB requests."""
import csv
import hashlib
import io
import json
import os
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import alb29 as a
from alb29 import check, data, now, save

CSV = Path("canary-2026-12-29.csv")
OLD, NEW = "week3-good-1", "week4-good-1"
BUCKET = "cloudcomputing-r2-vinh-20261209-48b359"


def verify_zip():
    event = data["watcher"][2]
    loc = event["artifact"]
    check(a.head() == event["commit"] and loc["bucket"] == BUCKET
          and loc["key"].startswith("revisions/" + event["commit"] + "/"), "Source changed")
    obj = a.s3.get_object(Bucket=BUCKET, Key=loc["key"])
    raw = obj["Body"].read()
    digest = hashlib.sha256(raw).hexdigest()
    check(digest == event["sha256"] and obj["ServerSideEncryption"] == "AES256", "Check S3 revision")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        check(z.comment.decode() == event["commit"] and json.loads(z.read("app/config.json")) ==
              dict(version=NEW, healthy=True, preinstall_fail=False), "Wrong ZIP contents")
    revision = dict(revisionType="S3", s3Location=dict(loc, eTag=obj["ETag"].strip('"')))
    if "revision" in data:
        check(data["revision"] == revision, "ETag changed")
    data["revision"] = revision
    data.setdefault("zipChecks", []).append(dict(time=now(), sha256=digest))


def collect(g):
    did = data["ids"][g]
    info = a.wait(lambda: a.cd.get_deployment(deploymentId=did)["deploymentInfo"],
                  lambda x: x["status"] not in a.ACTIVE, 1200, 6)
    dep = a.pick(info, "deploymentId applicationName deploymentGroupName deploymentConfigName deploymentStyle "
                 "status createTime completeTime revision deploymentOverview rollbackInfo errorInformation")
    data.setdefault("deployments", {})[g] = dep
    save()
    machines = a.cd.list_deployment_instances(deploymentId=did)["instancesList"]
    dep["instances"] = {}
    for i in machines:
        row = a.cd.get_deployment_instance(deploymentId=did, instanceId=i)["instanceSummary"]
        dep["instances"][i] = dict(status=row["status"], events=[a.pick(e, "lifecycleEventName status startTime endTime")
                                   for e in row["lifecycleEvents"]])
    save()
    check(info["applicationName"] == a.APP and info["deploymentGroupName"] == g and info["status"] == "Succeeded"
          and set(machines) == set(a.FLEET[g]), "Deployment did not succeed on expected fleet")
    loc = dep["revision"]["s3Location"]
    check(all(loc.get(k) == v for k, v in data["watcher"][2]["artifact"].items()), "Wrong artifact")
    for row in dep["instances"].values():
        passed = {e["lifecycleEventName"] for e in row["events"] if e["status"] == "Succeeded"}
        check(row["status"] == "Succeeded" and {"BeforeInstall", "Install", "ValidateService"} <= passed,
              "Missing lifecycle events")
    print(did, dep["status"], machines, flush=True)


def ready(percent):
    targets = a.target_states()
    alarms = a.alarms()
    rule = a.rule()
    check(a.healthy(targets) and set(alarms.values()) == {"OK"} and
          rule["weights"] == dict(canary=percent, production=100-percent), "Review targets, alarms and weights")
    return dict(rule=rule, alarms=alarms, targets=targets)


def snapshot(key, upgraded, percent):
    check(a.idle(), "Deployment in progress")
    verify_zip()
    probe = a.health()
    a.validate(probe, upgraded)
    a.wait(a.target_states, a.healthy)
    snap = dict(health=probe, **ready(percent))
    data[key] = snap
    save()
    print(key, "5/5 HTTP 200, 4/4 healthy, 11/11 alarms OK", snap["rule"]["weights"], flush=True)


def staging():
    events = [json.loads(l) for l in Path("watch29.log").read_text().splitlines() if l.startswith("{")]
    check([e["event"] for e in events] == ["waiting", "detected", "uploaded", "created", "succeeded"] and
          events[0]["previous"] == a.BASE and events[1]["commit"] == events[2]["commit"] == events[3]["commit"]
          and events[3]["deploymentId"] == events[4]["deploymentId"], "Verify watcher results")
    tests = Path("checks29.log").read_text()
    check("Ran 4 tests" in tests and "[predeploy] PASS" in tests and "version="+NEW in tests, "Tests missing")
    data["tests"] = [l for l in tests.splitlines() if l.startswith(("[predeploy]", "Ran ", "OK", "test_"))]
    check(data["releaseCommit"] == events[1]["commit"], "Wrong source")
    data["watcher"] = events
    data.setdefault("ids", {})["staging"] = events[3]["deploymentId"]
    collect("staging")
    snapshot("stagingCheck", ["staging"], 0)
    key = events[2]["artifact"]["key"]
    if not a.s3.get_object_tagging(Bucket=BUCKET, Key=key)["TagSet"]:
        a.s3.put_object_tagging(Bucket=BUCKET, Key=key, Tagging={"TagSet": a.tags()})


def promote(g):
    # Invoke one group at a time after the operator reviews the previous checkpoint.
    operator = os.environ.get("CC_RELEASE_OPERATOR", "").strip()
    check(operator and os.environ.get("CC_APPROVE_ID") == data["ids"]["staging" if g == "canary" else "canary"],
          "Review the prior deployment and supply the confirmed decision")
    canary = g == "canary"
    previous = "staging" if canary else "canary"
    check(g not in data["ids"] and data["deployments"][previous]["status"] == "Succeeded", "Check deployment IDs")
    if not canary:
        check(data["sample"] == summary() and data["monitor"][-1]["request"] == 300, "Review measurements")
    cfg = a.verify_group(g)
    check(cfg["deploymentStyle"]["deploymentOption"] == "WITH_TRAFFIC_CONTROL"
          and cfg["loadBalancerInfo"]["targetGroupInfoList"] == [dict(name="cc-r2-w4-"+g)] and
          cfg["lastSuccessfulDeployment"]["deploymentId"] == data["groupsBefore"][g]["lastSuccessfulDeployment"]["deploymentId"],
          "Review integration and previous release")
    rows = a.ec.describe_instances(Filters=[dict(Name="tag:Project", Values=[a.TAG["Project"]]),
                                           dict(Name="tag:Env", Values=[g])])["Reservations"]
    check({i["InstanceId"] for r in rows for i in r["Instances"] if i["State"]["Name"] != "terminated"} ==
          set(a.FLEET[g]) and a.inventory() == data["fleetOnALB"], "Fleet changed")
    snapshot(g+"Gate", list(data["ids"]), 0 if canary else 10)
    prior = data["ids"][previous]
    reason = "Staging hooks passed and canary weight zero" if canary else "300 valid responses, both versions, 5+ minutes"
    data[g+"Gate"].update(operator=operator, decision="approve", time=now(), reason=reason,
                          sourceId=prior, approvalChannel="chat", execution="CloudShell script",
                          commit=a.head(), sha256=data["zipChecks"][-1]["sha256"], previousId=cfg["lastSuccessfulDeployment"]["deploymentId"])
    save()
    result = a.cd.create_deployment(applicationName=a.APP, deploymentGroupName=g, revision=data["revision"],
        description=f"week4-good-1 source={a.head()} staging={data['ids']['staging']} approved after {prior}")
    data["ids"][g] = result["deploymentId"]
    save()
    print("Created", g, data["ids"][g], flush=True)
    finish(g)


def finish(g):
    collect(g)
    snapshot(g+"Check", list(data["ids"]), 10 if g == "production" else 0)
    if g == "production":
        data["finalRule"] = a.shift(0)
        save()
        time.sleep(5)
        data["finalResponse"] = a.request()
        check(data["finalResponse"] == dict(http=200, body=dict(status="ok", version=NEW)), "Check final response")
        data["finalCheck"] = ready(0)
        save()
        print("Production 100%", data["finalResponse"])


def summary():
    with CSV.open() as f:
        rows = list(csv.DictReader(f))
    times = [datetime.fromisoformat(r["Time"]) for r in rows]
    duration = (times[-1]-times[0]).total_seconds()
    counts = Counter(r["Version"] for r in rows)
    check(len(rows) == 300 and set(counts) == {OLD, NEW} and duration >= 300 and all(
          r["HTTP"] == "200" and r["OK"] == "True" and int(r["Request"]) == n
          for n, r in enumerate(rows, 1)), "Sample rejected")
    return dict(file=CSV.name, sha256=hashlib.sha256(CSV.read_bytes()).hexdigest(), first=rows[0]["Time"],
                last=rows[-1]["Time"], seconds=duration, counts=dict(counts), http200=len(rows),
                canaryPercent=round(100*counts[NEW]/len(rows), 2))


def sample():
    check("canaryCheck" in data and "production" not in data["ids"] and not CSV.exists(), "Review sample state")
    snapshot("beforeSampling", ["staging", "canary"], 0)
    data["dashboard"] = a.cw.get_dashboard(DashboardName="cc-r2-week3")["DashboardName"]
    data["monitor"] = []
    try:
        data["samplingRule"] = a.shift(10)
        save()
        time.sleep(5)
        with CSV.open("x", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["Time", "Request", "HTTP", "Version", "OK"])
            for n in range(1, 301):
                code, version, ok = 0, "ERROR", False
                try:
                    res = a.request()
                    code, version = res["http"], res["body"]["version"]
                    ok = code == 200 and version in (OLD, NEW) and res["body"]["status"] == "ok"
                except Exception as e:
                    code = getattr(e, "code", 0)
                    raise
                finally:
                    out.writerow([datetime.now(a.TZ).isoformat(timespec="milliseconds"), n, code, version, ok])
                    f.flush()
                check(ok, "Invalid ALB response")
                if n == 1 or n % 10 == 0:
                    state = ready(10)
                    data["monitor"].append(dict(time=now(), request=n, weights=state["rule"]["weights"],
                        alarmsOK=len(state["alarms"]), targets=state["targets"]))
                    save()
                    print(now(), n, "OK", flush=True)
                if n < 300:
                    time.sleep(1.02)
        data["sample"] = summary()
        save()
        print(data["sample"])
    except BaseException:
        if a.target_states()["production"] == dict.fromkeys(a.FLEET["production"], "healthy"):
            data["rejectRule"] = a.shift(0)
            save()
        raise


def display():
    rule, targets, alarms = a.rule(), a.target_states(), a.alarms()
    print("ELBv2 describe-rules | cc-r2-week4 | HTTP :80 | default forward")
    print("Listener", data["listener"].split("/")[-1], "| Rule", rule["ruleArn"].split("/")[-1],
          "| Stickiness", rule["stickiness"])
    for g in a.GROUPS:
        print(f"cc-r2-w4-{g:12} weight {rule['weights'][g]:3}   {list(targets[g].values()).count('healthy')}/2 healthy")
    print("CloudWatch cc-r2-week3 |", list(alarms.values()).count("OK"), "/ 11 alarms OK")
    print("CodeCommit main", a.head())
    for g, did in data.get("ids", {}).items():
        info = a.cd.get_deployment(deploymentId=did)["deploymentInfo"]
        print(f"{g:12} {did}   {info['status']}   {info['deploymentOverview']['Succeeded']} instance(s)")
    if "sample" in data:
        stats = summary()
        print("Sample at 10/90 | HTTP 200:", stats["http200"], "|", stats["seconds"], "s | Canary", stats["canaryPercent"], "%")
        print("Counts", stats["counts"])
    print("ALB /health", a.request())


def insights():
    ids = list(data["ids"].values()) + list(data.get("faultDeployments", {}))
    group = "/aws/events/cc-r2-deployments"
    query = ("fields @timestamp as eventTime, detail.deploymentId as deploymentId, "
             "detail.state as state, detail.deploymentGroup as groupName "
             f"| filter detail.application = '{a.APP}' and detail.deploymentId in {json.dumps(ids)} "
             "| sort @timestamp asc | limit 50")
    qid = a.logs.start_query(logGroupName=group, startTime=int(datetime.fromisoformat(data["startedAt"]).timestamp()),
                             endTime=int(time.time())+1, queryString=query)["queryId"]
    r = a.wait(lambda: a.logs.get_query_results(queryId=qid),
               lambda r: r["status"] not in ("Running", "Scheduled"), 90, 2)
    check(r["status"] == "Complete", "Query failed")
    rows = [{c["field"]: c["value"] for c in row if not c["field"].startswith("@")} for row in r["results"]]
    data["logsInsights"] = dict(queryId=qid, logGroup=group, results=rows)
    save()
    for row in rows:
        print(*row.values())
    check(all({r["state"] for r in rows if r["deploymentId"] == did} == {"START", "FAILURE" if data.get("faultDeployments", {}).get(did, {}).get("status") == "Failed" else "SUCCESS"}
              for did in ids), "Check event delivery")


if __name__ == "__main__":
    a.execute(dict(staging=staging, canary=lambda: promote("canary"), sample=sample,
                   production=lambda: promote("production"), display=display, logs=insights))
