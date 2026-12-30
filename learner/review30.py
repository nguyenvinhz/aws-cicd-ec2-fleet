"""Run in CloudShell beside alb29.py and the original demo JSON.

python3 -Bu review30.py
python3 -Bu review30.py --stop-fleet   # explicitly authorized session only
"""
import argparse
import hashlib
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

import alb29 as aws
from alb29 import check, now

SOURCE_SHA = "7376cf0cf1bec86bd0548def3e4527ebc6e18254fbefa3c801ec4a706b935568"
OUT = Path("review-2026-12-30.json")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def stop_if_running(report):
    fleet = aws.wait(aws.inventory, lambda rows: all(v["state"] != "pending" for v in rows.values()))
    report["beforeStop"] = fleet
    running = [i for i, row in fleet.items() if row["state"] == "running"]
    if running:
        check(aws.idle() and aws.head() == aws.data["releaseCommit"], "Check current release")
        check(all(row["groups"] == [aws.ORIGINAL] for row in fleet.values()), "Unexpected security groups")
        response = aws.ec.stop_instances(InstanceIds=running)
        report["stop"] = dict(time=now(), ids=running, requestId=response["ResponseMetadata"]["RequestId"])
    print("Requested stop for", len(running), "of 5 project instances")


def read_zip(record):
    loc = record["revision"]["s3Location"]
    obj = aws.s3.get_object(Bucket=loc["bucket"], Key=loc["key"], ExpectedBucketOwner=aws.ACCOUNT)
    raw = obj["Body"].read()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        config = json.loads(archive.read("app/config.json"))
        result = dict(time=now(), bucket=loc["bucket"], key=loc["key"], size=len(raw),
                      eTag=obj["ETag"].strip('"'), sha256=digest(raw), commit=archive.comment.decode(),
                      appSpecSha256=digest(archive.read("appspec.yml")),
                      config=aws.pick(config, "version healthy preinstall_fail"),
                      encryption=obj.get("ServerSideEncryption"), requestId=obj["ResponseMetadata"]["RequestId"])
    result["matches"] = (result["sha256"] == record["sha256"] and result["commit"] == record["commit"]
                         and result["eTag"] == loc["eTag"])
    print(config["version"], result["sha256"], "match", result["matches"])
    return result


def deployed(source):
    ids = list(source["ids"].values()) + list(source["faultDeployments"])
    info = aws.cd.batch_get_deployments(deploymentIds=ids)["deploymentsInfo"]
    check({item["deploymentId"] for item in info} == set(ids), "Incomplete deployment history")
    return {item["deploymentId"]: aws.pick(item, "applicationName deploymentGroupName status revision "
                                          "creator createTime completeTime rollbackInfo") for item in info}


def delivery(source):
    start = datetime.fromisoformat(source["faults"]["blocked"]["start"])
    end = datetime.fromisoformat(source["faults"]["unhealthy"]["done"])
    topic = source["monitoring"]["sns"].split(":")[-1]
    metrics = {}
    for name in ("NumberOfMessagesPublished", "NumberOfNotificationsDelivered", "NumberOfNotificationsFailed"):
        points = aws.cw.get_metric_statistics(
            Namespace="AWS/SNS", MetricName=name, Dimensions=[dict(Name="TopicName", Value=topic)],
            StartTime=start, EndTime=end, Period=60, Statistics=["Sum"])["Datapoints"]
        metrics[name] = sorted(points, key=lambda p: p["Timestamp"])
    return dict(topic=topic, start=start, end=end, metrics=metrics)


def retained():
    volumes = aws.ec.describe_volumes(Filters=[dict(Name="attachment.instance-id", Values=aws.IDS)])["Volumes"]
    storage = {v["VolumeId"]: dict(sizeGiB=v["Size"], type=v["VolumeType"],
                                  instances=[a["InstanceId"] for a in v["Attachments"]]) for v in volumes}
    groups = {}
    for name in aws.FLEET:
        group = aws.verify_group(name)
        groups[name] = dict(id=group["deploymentGroupId"], style=group["deploymentStyle"],
                            targets=group.get("loadBalancerInfo", {}).get("targetGroupInfoList", []),
                            latest=group["lastSuccessfulDeployment"]["deploymentId"])
    monitoring = aws.data["monitoring"]
    pages = aws.session.client("sns").get_paginator("list_subscriptions_by_topic").paginate(TopicArn=monitoring["sns"])
    confirmed = sum(s["Protocol"] == "email" and s["SubscriptionArn"].startswith("arn:aws:sns:")
                    for page in pages for s in page["Subscriptions"])
    rule = aws.session.client("events").describe_rule(Name=monitoring["rule"])
    log_name = aws.data["logsInsights"]["logGroup"]
    filters = aws.logs.describe_metric_filters(logGroupName=log_name)["metricFilters"]
    return dict(volumes=storage, temporary=aws.present(), main=aws.head(), idle=aws.idle(), groups=groups,
                alarms=aws.alarms(), dashboard=aws.cw.get_dashboard(DashboardName=monitoring["dashboard"])["DashboardName"],
                rule=aws.pick(rule, "Name State"), logGroup=log_name,
                metricFilters=[f["filterName"] for f in filters], sns=monitoring["sns"], confirmed=confirmed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop-fleet", action="store_true")
    args = parser.parse_args()
    source = aws.data
    check(not OUT.exists(), "Keep the existing review")
    check(digest(aws.FILE.read_bytes()) == SOURCE_SHA, "Unexpected demo file")
    report = dict(startedAt=now(), accountId=aws.ACCOUNT, region=aws.REGION, sourceSha256=SOURCE_SHA)
    print(report["startedAt"], aws.ACCOUNT, aws.REGION, "Week 4 review")
    if args.stop_fleet:
        stop_if_running(report)
    release = dict(revision=source["revision"], commit=source["releaseCommit"], sha256=source["watcher"][2]["sha256"])
    report["archives"] = {k: read_zip(v) for k, v in dict(release=release, **source["faults"]).items()}
    report["deployments"] = deployed(source)
    report["snsDelivery"] = delivery(source)
    if args.stop_fleet:
        aws.wait(aws.inventory, lambda rows: all(v["state"] == "stopped" for v in rows.values()), 600, 8)
    report["retained"] = retained()
    report["fleet"] = aws.inventory()
    report["finishedAt"] = now()
    with OUT.open("x", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2, default=str)
        fp.write("\n")
    print(report["finishedAt"], "deployments", len(report["deployments"]), "temporary", report["retained"]["temporary"])
    for instance, row in report["fleet"].items():
        print(instance, row["env"], row["state"], *row["groups"])
    print(digest(OUT.read_bytes()), OUT)
    check(all(item["matches"] for item in report["archives"].values()), "Check S3 artifacts")


if __name__ == "__main__":
    main()
