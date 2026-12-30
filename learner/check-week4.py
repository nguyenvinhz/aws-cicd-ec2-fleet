"""Check the saved December 29–30 evidence offline with Python 3. No AWS credentials needed."""
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs/bang-chung/tuan-4"


def check(condition, label):
    if not condition:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def traffic(demo):
    sample = demo["sample"]
    path = BASE / "canary-2026-12-29.csv"
    check(sha(path) == sample["sha256"], "CSV digest")
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check([int(r["Request"]) for r in rows] == list(range(1, 301)), "Missing or repeated requests")
    check(all(r["HTTP"] == "200" and r["OK"] == "True" for r in rows), "HTTP responses")
    times = [datetime.fromisoformat(r["Time"]) for r in rows]
    check(all(a < b for a, b in zip(times, times[1:])), "Request order")
    elapsed = (times[-1] - times[0]).total_seconds()
    counts = Counter(r["Version"] for r in rows)
    check(counts == sample["counts"] and elapsed == sample["seconds"] and elapsed >= 300, "Sampling summary")
    check(sample["http200"] == len(rows) and sample["canaryPercent"] == 100 * counts["week4-good-1"] / len(rows)
          and times[0] == datetime.fromisoformat(sample["first"]) and times[-1] == datetime.fromisoformat(sample["last"]),
          "Canary ratio and timestamps")
    check([m["request"] for m in demo["monitor"]] == [1, *range(10, 301, 10)], "Checkpoints")
    for point in demo["monitor"]:
        check(point["weights"] == {"canary": 10, "production": 90} and point["alarmsOK"] == 11,
              f"Checkpoint {point['request']}")
        for group in ("canary", "production"):
            expected = {i: "healthy" for i, v in demo["fleetBefore"].items() if v["env"] == group}
            check(point["targets"][group] == expected, f"Targets at {point['request']}")
    check([demo[key]["weights"] for key in ("initialRule", "samplingRule", "finalRule")] ==
          [dict(canary=n, production=100-n) for n in (0, 10, 0)], "Listener")
    print("HTTP 200", len(rows), dict(counts), elapsed, "seconds")


def deployment_history(demo, review):
    archives = review["archives"]
    release = dict(commit=demo["releaseCommit"], revision=demo["revision"], sha256=demo["watcher"][2]["sha256"])
    for case, record in dict(release=release, **demo["faults"]).items():
        archive = archives[case]
        loc = record["revision"]["s3Location"]
        check(all(archive[field] == loc[field] for field in ("bucket", "key", "eTag")), case)
        check(archive["commit"] == record["commit"] and archive["sha256"] == record["sha256"], case)
        check(archive["appSpecSha256"] == sha(ROOT / "appspec.yml") == demo["prepared"]["appSpecSha256"], "AppSpec")
        check(archive["config"]["healthy"] == (case != "unhealthy") and
              archive["config"]["preinstall_fail"] == (case == "blocked"), case)
    ids = demo["ids"]
    original = {**demo["faultDeployments"], **{ids[g]: row for g, row in demo["deployments"].items()}}
    current = review["deployments"]
    check(len(original) == 7 and original.keys() == current.keys(), "Deployment IDs")
    expected = Counter()
    for did, old in original.items():
        new = current[did]
        check(old["deploymentId"] == did and all(old[k] == new[k] for k in
              ("applicationName", "deploymentGroupName", "status", "createTime", "completeTime", "revision")), did)
        for state in ("START", {"Succeeded": "SUCCESS", "Failed": "FAILURE"}[old["status"]]):
            expected[did, old["deploymentGroupName"], state] += 1
    events = demo["logsInsights"]["results"]
    check(Counter((e["deploymentId"], e["groupName"], e["state"]) for e in events) == expected, "CloudWatch events")
    for target, source in (("canary", "staging"), ("production", "canary")):
        gate = demo[target+"Gate"]
        check(gate["operator"] == "Nguyễn Quang Vinh" and gate["decision"] == "approve" and
              gate["sourceId"] == ids[source] and gate["commit"] == release["commit"] and
              gate["sha256"] == release["sha256"], target)
        check(datetime.fromisoformat(current[ids[source]]["completeTime"]) <= datetime.fromisoformat(gate["time"])
              <= datetime.fromisoformat(current[ids[target]]["createTime"]), "Approval order")
        check(len(gate["alarms"]) == 11 and set(gate["alarms"].values()) == {"OK"}, "Alarm gate")
        print(gate["time"], gate["sourceId"], "->", ids[target])
    for name, hook, marker, install in (("blocked", "BeforeInstall", "exit code 42", "Skipped"),
                                        ("unhealthy", "ValidateService", "error: 503", "Succeeded")):
        trial = demo["faults"][name]
        failed, rollback = trial["id"], trial["rollbackId"]
        check(current[failed]["rollbackInfo"]["rollbackDeploymentId"] == rollback and
              current[rollback]["rollbackInfo"]["rollbackTriggeringDeploymentId"] == failed and
              current[rollback]["creator"] == "codeDeployRollback", name)
        steps = next(iter(original[failed]["instances"].values()))["events"]
        hooks = {e["lifecycleEventName"]: e for e in steps}
        check(hooks["Install"]["status"] == install and hooks[hook]["status"] == "Failed" and
              marker in str(hooks[hook]["diagnostics"]), hook)
        check(current[failed]["revision"] == trial["revision"] and trial["historyAfter"] == demo["beforeFaults"], name)
        responses = trial["healthAfter"]["responses"]
        check(len(responses) == 5 and all(r["http"] == 200 and r["body"]["version"] == "week4-good-1"
                                         for r in responses.values()), "Recovery")
    successful = [row for row in current.values() if row["status"] == "Succeeded"]
    check(len(successful) == 5 and all(row["revision"]["s3Location"]["key"] == archives["release"]["key"]
                                       for row in successful), "Release and rollback revisions")
    print(len(current), "deployments,", len(events), "events,", len(archives), "S3 archives")


def notifications(demo, review):
    history = demo["notifications"]["history"]
    alarms = [row["Timestamp"] for row in history if row.get("stateValue") == "ALARM"]
    sent = [row["Timestamp"] for row in history if row["HistorySummary"] ==
            "Successfully executed action " + demo["monitoring"]["sns"]]
    check(len(alarms) == 2 and [s[:19] for s in alarms] == [s[:19] for s in sent], "Alarm timestamps")
    # Compare the UTC times shown in the two saved messages with AWS/SNS minute buckets.
    check(sorted(t[:19] for t in sent) == ["2026-12-29 04:17:37", "2026-12-29 04:35:37"], "SNS mail times")
    metrics = review["snsDelivery"]["metrics"]
    for metric, value in (("MessagesPublished", 1), ("NotificationsDelivered", 1), ("NotificationsFailed", 0)):
        points = metrics["NumberOf"+metric]
        check(sorted((p["Timestamp"][:16], p["Sum"]) for p in points) ==
              sorted((t[:16], value) for t in sent), metric)
    print("SNS delivery verified at", *sorted(t[:19] for t in sent), "UTC")


def costs():
    with (BASE / "costs-2026-12-27-29.csv").open(encoding="utf-8", newline="") as stream:
        header, total, *days = csv.reader(stream)
    check([r[0] for r in days] == ["2026-12-27", "2026-12-28", "2026-12-29"], "UTC dates")
    for row in [total, *days]:
        check(len(row) == len(header) and sum(Decimal(v or 0) for v in row[1:-1]) == Decimal(row[-1]), row[0])
    for i in range(1, len(header)):
        check(sum(Decimal(row[i] or 0) for row in days) == Decimal(total[i]), header[i])
    print("Estimated USD", total[-1], "for", len(days), "UTC days")


def main():
    source = BASE / "demo-2026-12-29.json"
    demo = json.loads(source.read_bytes())
    path = BASE / "review-2026-12-30.json"
    check(sha(path) == "c48b51c2efff78644f19cd5fb3430226d202141b065203e19c82077f9e84ee48", "Review digest")
    review = json.loads(path.read_bytes())
    check(sha(source) == review["sourceSha256"] and all(demo[k] == review[k] for k in ("accountId", "region")),
          "Demo identity")
    traffic(demo)
    deployment_history(demo, review)
    notifications(demo, review)
    costs()
    retained = review["retained"]
    check(retained["main"] == demo["releaseCommit"] and retained["idle"] and
          not any(retained["temporary"].values()), "Temporary resources or release")
    check(review["fleet"].keys() == demo["fleetBefore"].keys() and all(
        row["state"] == "stopped" and row["groups"] == demo["fleetBefore"][i]["groups"]
        for i, row in review["fleet"].items()), "Fleet")
    check({v["VolumeId"]: v["Size"] for v in demo["shutdown"]["volumes"]} ==
          {i: v["sizeGiB"] for i, v in retained["volumes"].items()}, "EBS")
    print("Verified fleet, EBS and temporary resources")


if __name__ == "__main__":
    main()
