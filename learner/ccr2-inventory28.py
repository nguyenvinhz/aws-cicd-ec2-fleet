import hashlib
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
ACCOUNT = "471112951492"
APP = "cloudcomputing-r2-demo"
BUCKET = "cloudcomputing-r2-vinh-20261209-48b359"
VERSION = "week3-good-1"
SHA = "ab159a5a8c23e4430882e4d69401802f49abb18c"
DIGEST = "0a848bd994b34fc701873bd1416af1a2dbcc03898b164a69b72dd305115541ef"
KEY = f"revisions/{SHA}/1797987911332341325.zip"
FLEET = {
    "staging": ("i-011eacd0817586d31",),
    "canary": ("i-0593ce6472b2a703d", "i-0398e84f3cf67d151"),
    "production": ("i-08e27b4d0dc7daee2", "i-0a78bb03ea8b5f887"),
}
BASELINE_IDS = {"staging":"d-CZATGAPIN","canary":"d-FE01T5PIN","production":"d-NKY372QIN"}
INSTANCE_IDS = [i for ids in FLEET.values() for i in ids]
TAGS = {"Project":"CloudComputing-R2","Owner":"NguyenQuangVinh"}
GROUP_ID = "sg-05d1e943a621b4b88"
ALARM_TYPES = ("Instance", "System")
FAILURES = "cc-r2-deployment-failures"
RULE = "cc-r2-deployments"
CLOUD_LOG = "/aws/events/cc-r2-deployments"
SNS_TOPIC = f"arn:aws:sns:{REGION}:{ACCOUNT}:cc-r2-alerts"
DASH = "cc-r2-week3"
ACTIVE_DEPLOY_STATES = ["Created","Queued","InProgress","Ready","Baking"]
OUT = Path("inventory-2026-12-28.json")
TZ = timezone(timedelta(hours=7))

def check(condition, message):
    if not condition:
        raise RuntimeError(message)

def now():
    return datetime.now(TZ).isoformat(timespec="seconds")

def save():
    raw = json.dumps(record, ensure_ascii=False, indent=2, default=str) + "\n"
    check(not re.search(r"@|https?://|(?:AKIA|ASIA)[A-Z0-9]{16}|\.pem\b|secretaccesskey|sessiontoken", raw, re.I),
          "Unexpected sensitive content in output")
    temp = OUT.with_suffix(".tmp")
    temp.write_bytes(raw.encode("utf-8"))
    temp.replace(OUT)

def fields(obj, *keys):
    return {key: obj[key] for key in keys if key in obj}

def read_fleet():
    result = {}
    groups = ec2.describe_instances(Filters=[
        dict(Name="tag:Project", Values=[TAGS["Project"]]),
        dict(Name="instance-state-name", Values=["pending","running","stopping","stopped"])
    ])["Reservations"]
    for reservation in groups:
        for instance in reservation["Instances"]:
            ident = instance["InstanceId"]
            tag = {x["Key"]: x["Value"] for x in instance["Tags"]}
            check(all(tag.get(k) == v for k, v in TAGS.items()), "Owner or project differs")
            check(tag["Env"] in FLEET and ident in FLEET[tag["Env"]], "Unexpected instance")
            check(instance["VpcId"] == "vpc-053560c848e1971c3" and instance["InstanceType"] == "t3.micro",
                  "Unexpected VPC or EC2 type")
            check(instance["IamInstanceProfile"]["Arn"].endswith("/LabInstanceProfile"), "Unexpected profile")
            check([s["GroupId"] for s in instance["SecurityGroups"]] == [GROUP_ID], "Unexpected security groups")
            result[ident] = dict(state=instance["State"]["Name"], env=tag["Env"], name=tag["Name"],
                                 az=instance["Placement"]["AvailabilityZone"], securityGroup=GROUP_ID,
                                 instanceProfile="LabInstanceProfile", **TAGS)
    check(set(result) == set(INSTANCE_IDS), "Fleet differs from baseline")
    return result

def idle():
    return all(not cd.list_deployments(
        applicationName=APP, deploymentGroupName=g, includeOnlyStatuses=ACTIVE_DEPLOY_STATES
    )["deployments"] for g in FLEET)

def wait(read, ready, seconds=300, interval=6):
    end = time.monotonic() + seconds
    while True:
        value = read()
        if ready(value):
            return value
        check(time.monotonic() < end, "Timed out waiting for " + read.__name__)
        time.sleep(interval)

def require_path():
    expected = {"repository":APP,"branch":"main","commit":SHA}
    source = cc.get_branch(repositoryName=APP, branchName="main")["branch"]["commitId"]
    check(source == SHA, "Source differs from expected known release")
    access = s3.get_public_access_block(Bucket=BUCKET)["PublicAccessBlockConfiguration"]
    check(len(access) == 4 and all(access.values()), "S3 public access guard differs")
    obj = s3.get_object(Bucket=BUCKET, Key=KEY)
    data = obj["Body"].read()
    check(hashlib.sha256(data).hexdigest() == DIGEST, "Baseline ZIP hash differs")
    record["release"] = dict(**expected, s3Bucket=BUCKET, key=KEY, sha256=DIGEST, blockPublicAccess=access)

    choice = dict(selected="CloudShell watcher and manual promotions", releaseCreated=False)
    try:
        pipelines = [p["name"] for page in cp.get_paginator("list_pipelines").paginate() for p in page["pipelines"]]
        project_matches = []
        for p in pipelines:
            info = cp.get_pipeline(name=p)["pipeline"]
            if any(a.get("configuration",{}).get("RepositoryName")==APP or a.get("configuration",{}).get("ApplicationName")==APP for stage in info["stages"] for a in stage["actions"]):
                project_matches.append(p)
        choice.update(codePipelineList="allowed", matchingPipelines=project_matches)
        check(not project_matches, "Review configured pipeline before using watcher")
    except ClientError as error:
        choice.update(codePipelineCheck=error.response["Error"]["Code"], operation=error.operation_name)
    try:
        role = iam.get_role(RoleName="LabRole")["Role"]
        principals = set()
        for statement in role["AssumeRolePolicyDocument"]["Statement"]:
            if statement["Effect"] == "Allow":
                service = statement.get("Principal",{}).get("Service",[])
                principals.update([service] if isinstance(service,str) else service)
        choice["labRoleCodePipelineTrust"] = "codepipeline.amazonaws.com" in principals
    except ClientError as error:
        choice["trustReview"] = error.response["Error"]["Code"]
    record["deploymentPath"] = choice
    save()

def expected_alarms(group):
    return {f"cc-r2-{i}-{metric}" for i in FLEET[group] for metric in ALARM_TYPES}

def describe_group(g):
    d = cd.get_deployment_group(applicationName=APP, deploymentGroupName=g)["deploymentGroupInfo"]
    check(d["serviceRoleArn"]==f"arn:aws:iam::{ACCOUNT}:role/LabRole","Unexpected role")
    tagset = d["ec2TagSet"]["ec2TagSetList"]
    check({frozenset((t["Key"],t["Value"],t["Type"]) for t in subset) for subset in tagset}
          == {frozenset({("Project",TAGS["Project"],"KEY_AND_VALUE")}),frozenset({("Env",g,"KEY_AND_VALUE")})}
          and not d.get("autoScalingGroups"), "Unexpected deployment selector")
    check(d["deploymentConfigName"]=="CodeDeployDefault.OneAtATime" and
          d["deploymentStyle"]==dict(deploymentType="IN_PLACE",deploymentOption="WITHOUT_TRAFFIC_CONTROL") and
          not d.get("loadBalancerInfo",{}).get("targetGroupInfoList"), "Unexpected deployment style")
    rollback = d["autoRollbackConfiguration"]
    check(rollback["enabled"] and set(rollback["events"]) >= {"DEPLOYMENT_FAILURE","DEPLOYMENT_STOP_ON_ALARM"},"Unexpected rollback")
    alarm = d["alarmConfiguration"]
    check(alarm["enabled"] and not alarm.get("ignorePollAlarmFailure") and
          {x["name"] for x in alarm["alarms"]} == expected_alarms(g), "Unexpected group alarms")
    last = d["lastSuccessfulDeployment"]["deploymentId"]
    check(last == BASELINE_IDS[g], "Unexpected latest deployment for " + g)
    info = cd.get_deployment(deploymentId=last)["deploymentInfo"]
    loc = info["revision"]["s3Location"]
    check(info["status"]=="Succeeded" and loc["bucket"]==BUCKET and loc["key"]==KEY,"Unexpected baseline revision")
    return dict(deploymentId=last, revision=fields(loc,"bucket","key","bundleType","eTag"), **fields(
        d,"deploymentGroupName","deploymentStyle","deploymentConfigName","ec2TagSet",
        "alarmConfiguration","autoRollbackConfiguration","serviceRoleArn"))

def alarm_states():
    names = sorted(set().union(*(expected_alarms(g) for g in FLEET)) | {FAILURES})
    rows = cw.describe_alarms(AlarmNames=names)["MetricAlarms"]
    check({a["AlarmName"] for a in rows} == set(names),"Alarm list does not match baseline")
    check(all(a["ActionsEnabled"] and SNS_TOPIC in a["AlarmActions"] for a in rows),"Missing SNS alarm action")
    return {a["AlarmName"]:a["StateValue"] for a in rows}

def monitoring():
    dash = cw.get_dashboard(DashboardName=DASH)["DashboardName"]
    rule = events.describe_rule(Name=RULE)
    targets = events.list_targets_by_rule(Rule=RULE)["Targets"]
    check(rule["State"] == "ENABLED" and any(x["Arn"].endswith(":log-group:"+CLOUD_LOG) for x in targets),"Unexpected rule or logs target")
    filters = logs.describe_metric_filters(logGroupName=CLOUD_LOG)["metricFilters"]
    check(any(x["filterPattern"].replace(" ","")=='{$.detail.state="FAILURE"}' and
              any(z["metricName"]=="DeploymentFailures" and z["metricNamespace"]=="CloudComputingR2/CodeDeploy"
                  for z in x["metricTransformations"]) for x in filters),"Missing deployment failure metric")
    topics = sns.get_paginator("list_subscriptions_by_topic").paginate(TopicArn=SNS_TOPIC)
    status = Counter()
    for page in topics:
        for sub in page["Subscriptions"]:
            if sub["Protocol"]=="email":
                status["pending" if sub["SubscriptionArn"]=="PendingConfirmation" else "confirmed"] += 1
    check(status["confirmed"] >= 1,"Email subscription is not confirmed")
    record["monitoring"] = dict(dashboard=dash, rule=fields(rule,"Name","State"), logGroup=CLOUD_LOG,
                                failuresMetric="CloudComputingR2/CodeDeploy DeploymentFailures",
                                sns=dict(topic=SNS_TOPIC, emailSubscriptions=dict(status)))
    save()

def managed_status():
    rows = ssm.describe_instance_information(Filters=[dict(Key="InstanceIds",Values=INSTANCE_IDS)])["InstanceInformationList"]
    return {r["InstanceId"]:fields(r,"PingStatus","AgentVersion") for r in rows}

def preflight():
    record.update(startedAt=now(), fleetInitial=read_fleet())
    check(idle(),"Deployments still in progress")
    save()
    record["groups"] = {g:describe_group(g) for g in FLEET}
    require_path()
    monitoring()
    print("Validated fleet, groups, baseline ZIP and monitoring", flush=True)
    initial = record["fleetInitial"]
    check(all(v["state"] in ("running","stopped","pending") for v in initial.values()),"Fleet is changing state")
    launch = [i for i, v in initial.items() if v["state"]=="stopped"]
    if launch:
        record["startRequestId"]=ec2.start_instances(InstanceIds=launch)["ResponseMetadata"]["RequestId"]
        save()
    print("Waiting for EC2 checks and SSM", flush=True)
    ec2.get_waiter("instance_status_ok").wait(InstanceIds=INSTANCE_IDS,WaiterConfig=dict(Delay=10,MaxAttempts=52))
    record["managedInstances"] = wait(managed_status,lambda d: len(d)==5 and all(v["PingStatus"]=="Online" for v in d.values()),
                                      480,10)
    record["fleetDuring"] = read_fleet()
    save()
    probes = [ "set -e", "systemctl is-active codedeploy-agent", "systemctl is-active cc-r2-demo.service",
               """curl -fSs --max-time 5 -w '\\n%{http_code}' http://127.0.0.1:8080/health""" ]
    cid = ssm.send_command(DocumentName="AWS-RunShellScript", InstanceIds=INSTANCE_IDS,
                           Parameters={"commands":probes})["Command"]["CommandId"]
    record["ssmCommandId"] = cid
    save()
    def invocations():
        return ssm.list_command_invocations(CommandId=cid,Details=True)["CommandInvocations"]
    terminal = {"Success","Failed","TimedOut","Cancelled"}
    rows = wait(invocations,lambda a: len(a)==5 and all(x["Status"] in terminal for x in a),150,4)
    record["health"]={}
    for i in rows:
        row = i["CommandPlugins"][0]
        check(i["Status"]=="Success","Health check unsuccessful on "+i["InstanceId"])
        agent_status, service, body, http = row["Output"].strip().splitlines()
        check(agent_status==service=="active" and int(http)==200 and json.loads(body)==dict(status="ok",version=VERSION),
              "Incorrect baseline health for "+i["InstanceId"])
        record["health"][i["InstanceId"]]=dict(deploymentService=agent_status, applicationService=service,
                                              http=int(http),body=json.loads(body))
    save()
    print("5 EC2 passed status checks, 5 SSM Online and 5 HTTP 200; waiting for all alarms OK", flush=True)
    record["alarms"] = wait(alarm_states,lambda a: set(a.values())=={"OK"},600,15)
    record["checkedAt"]=now()
    save()
    display()

def display():
    current=read_fleet()
    check(all(x["state"]=="running" for x in current.values()),"Screenshot before stopping five machines")
    print(f"Lab inventory | Account {ACCOUNT} | Region {REGION} | {now()}")
    print("Environment  Instance ID             EC2       SSM     /health")
    for env, instances in FLEET.items():
        for i in instances:
            h=record["health"][i]
            print(f"{env:12} {i:23} {current[i]['state']:9} {record['managedInstances'][i]['PingStatus']:7} {h['http']}  {h['body']['version']}")
    print("CodeDeploy:", " | ".join(f"{g} {d['deploymentId']}" for g,d in record["groups"].items()))
    print(f"Alarms OK: {Counter(record['alarms'].values())['OK']}/11 | Email subscriptions confirmed: "
          f"{record['monitoring']['sns']['emailSubscriptions']['confirmed']}")
    print(f"Demo route: {record['deploymentPath']['selected']}")
    print("ZIP SHA-256 verified | No new deployment")

def stop():
    check(idle(),"Deployments still in progress")
    states=read_fleet()
    check(all(v["state"] in ("running","stopping","stopped") for v in states.values()),"Fleet is changing state")
    running = [i for i,row in states.items() if row["state"]=="running"]
    record["shutdown"] = dict(requestedAt=now(), before={i:r["state"] for i,r in states.items()})
    if running:
        record["shutdown"]["stopRequestId"] = ec2.stop_instances(InstanceIds=running)["ResponseMetadata"]["RequestId"]
    save()
    print("Waiting for five EC2 to stop", flush=True)
    stopped = wait(read_fleet, lambda f: all(r["state"]=="stopped" for r in f.values()),600,8)
    record["shutdown"].update(instanceStates={i:r["state"] for i,r in stopped.items()}, checkedAt=now())
    check(idle(),"A deployment appeared during shutdown")
    save()
    print(f"Lab inventory | Account {ACCOUNT} | Region {REGION} | {now()}")
    for i,row in stopped.items():
        print(f"{row['env']:12} {i:23} {row['state']}")

session=boto3.Session(region_name=REGION)
check(session.client("sts").get_caller_identity()["Account"]==ACCOUNT,"Wrong Learner Lab account")
ec2,cd,cw,ssm,cc,s3,cp,iam,events,logs,sns=map(session.client, (
    "ec2","codedeploy","cloudwatch","ssm","codecommit","s3","codepipeline","iam","events","logs","sns"))
record=json.loads(OUT.read_bytes()) if OUT.is_file() else dict(accountId=ACCOUNT,region=REGION,application=APP)
check(record["accountId"]==ACCOUNT and record["region"]==REGION,"Wrong inventory file")
mode=sys.argv[1]
if mode=="preflight":
    check(not OUT.exists(),"Existing inventory; preserve before rerun")
try:
    {"preflight":preflight,"display":display,"stop":stop}[mode]()
except (ClientError,RuntimeError) as exc:
    error=(dict(operation=exc.operation_name,code=exc.response["Error"]["Code"],requestId=exc.response["ResponseMetadata"]["RequestId"])
           if isinstance(exc, ClientError) else dict(reason=str(exc)))
    record.setdefault("errors",[]).append(dict(at=now(),mode=mode,**error))
    save()
    print(error)
    raise SystemExit(1)
