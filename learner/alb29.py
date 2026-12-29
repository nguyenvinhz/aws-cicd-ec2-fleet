"""CloudShell, us-east-1. Manage only the temporary ALB for the 29 December Lab."""
import ipaddress
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ACCOUNT, REGION = "471112951492", "us-east-1"
APP = "cloudcomputing-r2-demo"
BASE = "ab159a5a8c23e4430882e4d69401802f49abb18c"
VPC = "vpc-053560c848e1971c3"
SUBNETS = ["subnet-09b0a7b77062cf95b", "subnet-0b1e0e412b9480017"]
ORIGINAL = "sg-05d1e943a621b4b88"
FLEET = {"staging": ["i-011eacd0817586d31"],
         "canary": ["i-0593ce6472b2a703d", "i-0398e84f3cf67d151"],
         "production": ["i-08e27b4d0dc7daee2", "i-0a78bb03ea8b5f887"]}
GROUPS = ("canary", "production")
IDS = sum(FLEET.values(), [])
ACTIVE = ["Created", "Queued", "InProgress", "Ready", "Baking"]
TAG = {"Project": "CloudComputing-R2", "Owner": "NguyenQuangVinh", "Run": "week4-20261229"}
FILE = Path("demo-2026-12-29.json")
TZ = timezone(timedelta(hours=7))


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def pick(row, keys):
    return {key: row[key] for key in keys.split() if key in row}


def wait(read, done, seconds=300, delay=5):
    end = time.monotonic() + seconds
    while True:
        value = read()
        if done(value):
            return value
        check(time.monotonic() < end, "Timeout waiting for " + read.__name__)
        time.sleep(delay)


def save():
    raw = json.dumps(data, indent=2, default=str)
    check(not re.search(r"@|https?://|(?:AKIA|ASIA)[A-Z0-9]{16}|\.pem\b|secretaccesskey|sessiontoken", raw, re.I),
          "Sensitive field in report")
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(raw + "\n", encoding="utf-8")
    tmp.replace(FILE)


def tags(**extra):
    return [dict(Key=k, Value=v) for k, v in dict(TAG, **extra).items()]


def group(g):
    return cd.get_deployment_group(applicationName=APP, deploymentGroupName=g)["deploymentGroupInfo"]


def history(**options):
    return {g: cd.list_deployments(applicationName=APP, deploymentGroupName=g, **options)["deployments"]
            for g in FLEET}


def idle():
    return not any(history(includeOnlyStatuses=ACTIVE).values())


def head():
    return cc.get_branch(repositoryName=APP, branchName="main")["branch"]["commitId"]


def inventory():
    rows = ec.describe_instances(InstanceIds=IDS)["Reservations"]
    result = {}
    for row in rows:
        for i in row["Instances"]:
            t = {v["Key"]: v["Value"] for v in i["Tags"]}
            key = i["InstanceId"]
            check(i["VpcId"] == VPC and i["SubnetId"] in SUBNETS and key in FLEET[t["Env"]]
                  and t["Project"] == TAG["Project"] and t["Owner"] == TAG["Owner"]
                  and i["IamInstanceProfile"]["Arn"].endswith("/LabInstanceProfile"), "Unexpected instance")
            result[key] = dict(env=t["Env"], subnet=i["SubnetId"], state=i["State"]["Name"],
                               groups=sorted(s["GroupId"] for s in i["SecurityGroups"]))
    check(set(result) == set(IDS), "Incomplete fleet")
    return result


def alarms():
    names = ["cc-r2-deployment-failures"] + [f"cc-r2-{i}-{k}" for i in IDS for k in ("Instance", "System")]
    a = cw.describe_alarms(AlarmNames=names)["MetricAlarms"]
    check(len(a) == 11 and all(x["ActionsEnabled"] for x in a), "Missing alarms")
    return {x["AlarmName"]: x["StateValue"] for x in a}


def health():
    commands = ["set -e", "systemctl is-active --quiet cc-r2-demo", "systemctl is-active --quiet codedeploy-agent",
                "curl -fsS --max-time 5 -w '\\n%{http_code}' http://127.0.0.1:8080/health"]
    cid = ssm.send_command(DocumentName="AWS-RunShellScript", InstanceIds=IDS,
                           Parameters={"commands": commands})["Command"]["CommandId"]
    rows = wait(lambda: ssm.list_command_invocations(CommandId=cid, Details=True)["CommandInvocations"],
                lambda a: len(a) == 5 and all(x["Status"] not in ("Pending", "InProgress", "Delayed") for x in a), 90, 2)
    values = {}
    for row in rows:
        check(row["Status"] == "Success", "SSM probe failed")
        body, code = row["CommandPlugins"][0]["Output"].strip().rsplit("\n", 1)
        values[row["InstanceId"]] = dict(http=int(code), body=json.loads(body))
    return dict(time=now(), commandId=cid, responses=values)


def validate(probe, upgraded=()):
    for g, machines in FLEET.items():
        version = "week4-good-1" if g in upgraded else "week3-good-1"
        for i in machines:
            check(probe["responses"][i] == dict(http=200, body=dict(status="ok", version=version)), "Check health " + i)


def verify_group(g):
    x = group(g)
    selectors = x["ec2TagSet"]["ec2TagSetList"]
    check([len(s) for s in selectors] == [1, 1] and
          {(v["Key"], v["Value"], v["Type"]) for s in selectors for v in s} ==
          {("Env", g, "KEY_AND_VALUE"), ("Project", TAG["Project"], "KEY_AND_VALUE")}
          and not x.get("autoScalingGroups") and not x.get("onPremisesInstanceTagSet", {}).get("onPremisesTagSetList")
          and x["serviceRoleArn"] == f"arn:aws:iam::{ACCOUNT}:role/LabRole"
          and x["deploymentConfigName"] == "CodeDeployDefault.OneAtATime"
          and x["deploymentStyle"]["deploymentType"] == "IN_PLACE", "Wrong deployment group " + g)
    a = x["alarmConfiguration"]
    check(a["enabled"] and not a["ignorePollAlarmFailure"] and
          {i["name"] for i in a["alarms"]} == {f"cc-r2-{i}-{k}" for i in FLEET[g] for k in ("Instance", "System")}
          and x["autoRollbackConfiguration"]["enabled"] and
          {"DEPLOYMENT_FAILURE", "DEPLOYMENT_STOP_ON_ALARM"} <= set(x["autoRollbackConfiguration"]["events"]),
          "Check rollback or alarms " + g)
    return pick(x, "deploymentGroupId deploymentStyle loadBalancerInfo deploymentConfigName alarmConfiguration "
                   "autoRollbackConfiguration lastSuccessfulDeployment")


def routes():
    subnets = ec.describe_subnets(SubnetIds=SUBNETS)["Subnets"]
    check(len({s["AvailabilityZone"] for s in subnets}) == 2 and all(
        s["VpcId"] == VPC and s["AvailableIpAddressCount"] >= 8 for s in subnets), "Check public subnets")
    tables = ec.describe_route_tables(Filters=[dict(Name="vpc-id", Values=[VPC])])["RouteTables"]
    main = next(t for t in tables if any(a.get("Main") for a in t["Associations"]))
    result = {}
    for s in subnets:
        subnet = s["SubnetId"]
        table = next((t for t in tables if any(a.get("SubnetId") == subnet for a in t["Associations"])), main)
        gateway = next((r["GatewayId"] for r in table["Routes"] if r.get("DestinationCidrBlock") == "0.0.0.0/0"
                        and r["State"] == "active" and r.get("GatewayId", "").startswith("igw-")), None)
        check(gateway, "Missing gateway " + subnet)
        result[subnet] = dict(zone=s["AvailabilityZone"], routeTable=table["RouteTableId"], gateway=gateway)
    return result


def monitoring():
    topic = f"arn:aws:sns:{REGION}:{ACCOUNT}:cc-r2-alerts"
    subs = session.client("sns").list_subscriptions_by_topic(TopicArn=topic)["Subscriptions"]
    count = sum(s["Protocol"] == "email" and s["SubscriptionArn"] != "PendingConfirmation" for s in subs)
    rule = session.client("events").describe_rule(Name="cc-r2-deployments")
    dashboard = cw.get_dashboard(DashboardName="cc-r2-week3")["DashboardName"]
    online = ssm.describe_instance_information(Filters=[dict(Key="InstanceIds", Values=IDS)])["InstanceInformationList"]
    status = {i["InstanceId"]: i["PingStatus"] for i in online}
    check(count and rule["State"] == "ENABLED" and status == dict.fromkeys(IDS, "Online"), "Check SSM and monitoring")
    guard = s3.get_public_access_block(Bucket="cloudcomputing-r2-vinh-20261209-48b359")["PublicAccessBlockConfiguration"]
    check(len(guard) == 4 and all(guard.values()), "Unexpected S3 settings")
    return dict(sns=topic, confirmed=count, dashboard=dashboard, rule=rule["Name"], ssm=status, publicBlock=guard)


def preflight():
    check(not data.get("security") and not data.get("ready"), "Existing report")
    data.update(startedAt=now(), historyBefore=history(), fleetBefore=inventory(), baseCommit=head(),
                groupsBefore={g: verify_group(g) for g in FLEET}, routes=routes())
    save()
    check(head() == BASE and idle() and all(i["state"] == "running" and i["groups"] == [ORIGINAL]
          for i in data["fleetBefore"].values()), "Unexpected Lab state")
    check(not any(x["LoadBalancerName"] == "cc-r2-week4" for x in elb.describe_load_balancers()["LoadBalancers"])
          and not any(t["TargetGroupName"] in ["cc-r2-w4-canary", "cc-r2-w4-production"]
                      for t in elb.describe_target_groups()["TargetGroups"]), "Name already in use")
    for g, cfg in data["groupsBefore"].items():
        check(not cfg.get("loadBalancerInfo", {}).get("targetGroupInfoList") and cfg["deploymentStyle"]["deploymentOption"] == "WITHOUT_TRAFFIC_CONTROL", "Existing traffic control")
        check(cfg["lastSuccessfulDeployment"]["deploymentId"] ==
              dict(staging="d-CZATGAPIN", canary="d-FE01T5PIN", production="d-NKY372QIN")[g], "Baseline changed")
    data["monitoring"] = monitoring()
    save()
    print("Baseline and guards verified. Waiting for EC2 alarms.", flush=True)
    data["alarmsBefore"] = wait(alarms, lambda a: set(a.values()) == {"OK"}, 600, 15)
    data["baseline"] = health()
    validate(data["baseline"])
    data["ready"] = True
    save()
    print("Ready: 5 machines, 11 alarms, 2 public subnets")


def target_states():
    result = {}
    for g in GROUPS:
        t = elb.describe_target_health(TargetGroupArn=data["targets"][g])["TargetHealthDescriptions"]
        result[g] = {v["Target"]["Id"]: v["TargetHealth"]["State"] for v in t}
    return result


def healthy(t):
    return all(t[g] == dict.fromkeys(FLEET[g], "healthy") for g in GROUPS)


def action(percent):
    targets = [dict(TargetGroupArn=data["targets"][g], Weight=w) for g, w in zip(GROUPS, (percent, 100-percent))]
    return [dict(Type="forward", ForwardConfig=dict(TargetGroups=targets, TargetGroupStickinessConfig={"Enabled": False}))]


def rule():
    rows = elb.describe_rules(ListenerArn=data["listener"])["Rules"]
    check(len(rows) == 1 and rows[0]["IsDefault"] and len(rows[0]["Actions"]) == 1, "Unexpected ALB rule")
    config = rows[0]["Actions"][0]["ForwardConfig"]
    check(not config.get("TargetGroupStickinessConfig", {}).get("Enabled"), "Stickiness active")
    weights = {v["TargetGroupArn"]: v["Weight"] for v in config["TargetGroups"]}
    return dict(time=now(), ruleArn=rows[0]["RuleArn"], stickiness=False,
                weights={g: weights[a] for g, a in data["targets"].items()})


def shift(percent):
    check(percent in (0, 10), "Invalid weights")
    elb.modify_listener(ListenerArn=data["listener"], DefaultActions=action(percent))
    return wait(rule, lambda r: r["weights"] == dict(canary=percent, production=100-percent), 45, 2)


def request():
    with urllib.request.urlopen("http://" + data["dns"] + "/health", timeout=5) as res:
        return dict(http=res.status, body=json.load(res))


def attach(g, enabled):
    before = verify_group(g)
    check(before["deploymentGroupId"] == data["groupsBefore"][g]["deploymentGroupId"], "Group changed")
    options = dict(applicationName=APP, currentDeploymentGroupName=g,
                   deploymentStyle=dict(deploymentType="IN_PLACE", deploymentOption=(
                       "WITH_TRAFFIC_CONTROL" if enabled else "WITHOUT_TRAFFIC_CONTROL")))
    if enabled:
        options["loadBalancerInfo"] = dict(targetGroupInfoList=[dict(name="cc-r2-w4-"+g)])
    else:
        # WITHOUT_TRAFFIC_CONTROL alone leaves the previous target group attached.
        options["loadBalancerInfo"] = dict(targetGroupInfoList=[])
    cd.update_deployment_group(**options)
    after = verify_group(g)
    check(after["deploymentStyle"] == options["deploymentStyle"], "Deployment style mismatch")
    if enabled:
        check(after["loadBalancerInfo"]["targetGroupInfoList"] == [dict(name="cc-r2-w4-"+g)], "Wrong mapping")
    return after


def initial_probe():
    try:
        return request()
    except OSError:
        return None


def setup():
    check(data.get("ready") and not data.get("security") and idle() and head() == BASE, "Review previous run")
    with urllib.request.urlopen("https://checkip.amazonaws.com", timeout=6) as res:
        ip = ipaddress.IPv4Address(res.read().strip().decode())
    check(ip.is_global, "Check measurement address")
    data.update(security={}, targets={}, linked={}, source="CloudShell /32", targetPort=8080)
    groups = data["security"]
    for key, name in (("front", "cc-r2-w4-alb-sg"), ("back", "cc-r2-w4-target-sg")):
        groups[key] = ec.create_security_group(GroupName=name, Description="Week 4 temporary "+key, VpcId=VPC,
            TagSpecifications=[dict(ResourceType="security-group", Tags=tags())])["GroupId"]
        save()
        perms = ec.describe_security_groups(GroupIds=[groups[key]])["SecurityGroups"][0]["IpPermissionsEgress"]
        if perms:
            ec.revoke_security_group_egress(GroupId=groups[key], IpPermissions=perms)
    front, back = groups["front"], groups["back"]
    port = dict(IpProtocol="tcp", FromPort=8080, ToPort=8080)
    ec.authorize_security_group_egress(GroupId=front, IpPermissions=[dict(**port, UserIdGroupPairs=[dict(GroupId=back)])])
    ec.authorize_security_group_ingress(GroupId=back, IpPermissions=[dict(**port, UserIdGroupPairs=[dict(GroupId=front)])])
    ec.authorize_security_group_ingress(GroupId=front, IpPermissions=[
        dict(IpProtocol="tcp", FromPort=80, ToPort=80, IpRanges=[dict(CidrIp=str(ip)+"/32")])])
    for g in GROUPS:
        for i in FLEET[g]:
            check(inventory()[i]["groups"] == [ORIGINAL], "Security groups changed")
            ec.modify_instance_attribute(InstanceId=i, Groups=[ORIGINAL, back])
    data["fleetOnALB"] = inventory()
    save()
    lb = elb.create_load_balancer(Name="cc-r2-week4", Subnets=SUBNETS, SecurityGroups=[front],
        Scheme="internet-facing", Type="application", IpAddressType="ipv4", Tags=tags())["LoadBalancers"][0]
    data.update(alb=lb["LoadBalancerArn"], dns=lb["DNSName"])
    save()
    for g in GROUPS:
        arn = elb.create_target_group(Name="cc-r2-w4-"+g, TargetType="instance", Protocol="HTTP", Port=8080, VpcId=VPC,
            HealthCheckProtocol="HTTP", HealthCheckPath="/health", Matcher={"HttpCode":"200"},
            HealthCheckIntervalSeconds=10, HealthCheckTimeoutSeconds=5, HealthyThresholdCount=2, UnhealthyThresholdCount=2,
            Tags=tags(Env=g))["TargetGroups"][0]["TargetGroupArn"]
        data["targets"][g] = arn
        save()
        elb.modify_target_group_attributes(TargetGroupArn=arn, Attributes=[
            dict(Key="deregistration_delay.timeout_seconds", Value="15"), dict(Key="stickiness.enabled", Value="false")])
        elb.register_targets(TargetGroupArn=arn, Targets=[dict(Id=i) for i in FLEET[g]])
    data["listener"] = elb.create_listener(LoadBalancerArn=data["alb"], Protocol="HTTP", Port=80,
        DefaultActions=action(0), Tags=tags())["Listeners"][0]["ListenerArn"]
    save()
    print("Provisioning", data["dns"], flush=True)
    elb.get_waiter("load_balancer_available").wait(LoadBalancerArns=[data["alb"]], WaiterConfig=dict(Delay=8, MaxAttempts=55))
    data["initialTargets"] = wait(target_states, healthy)
    data["initialRule"] = rule()
    save()
    for g in GROUPS:
        data["linked"][g] = attach(g, True)
        save()
    data["initialResponse"] = wait(initial_probe, bool, 160, 6)
    check(data["initialResponse"] == dict(http=200, body=dict(status="ok", version="week3-good-1")), "ALB not healthy")
    save()
    print("ALB ready", data["initialRule"]["weights"], data["initialResponse"])


def retry():
    """Retry just the initial DNS/HTTP check without re-creating infrastructure."""
    check(head() == BASE and idle() and set(data["linked"]) == set(GROUPS), "Check rollout state")
    current = dict(time=now(), rule=rule(), targets=target_states(), alarms=alarms())
    check(current["rule"]["weights"] == dict(canary=0, production=100) and healthy(current["targets"])
          and set(current["alarms"].values()) == {"OK"}, "Check baseline")
    data["initialResponse"] = request()
    check(data["initialResponse"] == dict(http=200, body=dict(status="ok", version="week3-good-1")), "Check ALB")
    data["retryCheck"] = current
    save()
    print(data["initialResponse"])


def owned(tags):
    actual = {x["Key"]: x["Value"] for x in tags}
    return all(actual.get(k) == v for k, v in TAG.items())


def present():
    lbs = [i["LoadBalancerArn"] for i in elb.describe_load_balancers()["LoadBalancers"] if i["LoadBalancerArn"] == data.get("alb")]
    tgs = [i["TargetGroupArn"] for i in elb.describe_target_groups()["TargetGroups"] if i["TargetGroupArn"] in data.get("targets", {}).values()]
    sgs = ec.describe_security_groups(Filters=[dict(Name="group-id", Values=list(data.get("security", {}).values()))])["SecurityGroups"] if data.get("security") else []
    return dict(loadBalancers=lbs, targetGroups=tgs, securityGroups=[i["GroupId"] for i in sgs])


def cleanup():
    check(idle() and head() in (BASE, data.get("releaseCommit")), "Check active work and main")
    before = inventory()
    front, back = (data.get("security", {}).get(k) for k in ("front", "back"))
    check(all(set(row["groups"]) in ([{ORIGINAL}] if row["env"] == "staging" else
          [{ORIGINAL}, {ORIGINAL, back}]) for row in before.values()), "Unexpected security groups")
    left = present()
    resources = left["loadBalancers"] + left["targetGroups"]
    if resources:
        items = elb.describe_tags(ResourceArns=resources)["TagDescriptions"]
        check(len(resources) == len(items) and all(owned(item["Tags"]) for item in items), "ELB tags changed")
    for sg in left["securityGroups"]:
        row = ec.describe_security_groups(GroupIds=[sg])["SecurityGroups"][0]
        check(row["VpcId"] == VPC and owned(row["Tags"]) and row["GroupName"] ==
              ("cc-r2-w4-alb-sg" if sg == front else "cc-r2-w4-target-sg"), "Security group tags changed")
    result = data.setdefault("cleanup", dict(started=now(), before=left, restored={}))
    save()
    for g in GROUPS:
        cfg = verify_group(g)
        if (cfg["deploymentStyle"]["deploymentOption"] == "WITH_TRAFFIC_CONTROL" or
                cfg.get("loadBalancerInfo", {}).get("targetGroupInfoList")):
            check(cfg["loadBalancerInfo"]["targetGroupInfoList"] == [{"name": "cc-r2-w4-"+g}], "Unexpected integration")
            cfg = attach(g, False)
        check(cfg["deploymentStyle"] == data["groupsBefore"][g]["deploymentStyle"] and
              not cfg.get("loadBalancerInfo", {}).get("targetGroupInfoList"), "Check target group detachment")
        result["restored"][g] = cfg
        save()
    print("Restored deployment groups", flush=True)
    if left["loadBalancers"]:
        elb.delete_load_balancer(LoadBalancerArn=data["alb"])
        elb.get_waiter("load_balancers_deleted").wait(LoadBalancerArns=[data["alb"]],
                                                       WaiterConfig=dict(Delay=5, MaxAttempts=90))
    for arn in left["targetGroups"]:
        # A deleted ALB can still hold its target groups briefly.
        def remove_target():
            try:
                elb.delete_target_group(TargetGroupArn=arn)
                return True
            except ClientError as e:
                if e.response["Error"]["Code"] != "ResourceInUse":
                    raise
                return False
        wait(remove_target, bool, 180, 8)
    print("Removed ALB and target groups", flush=True)
    for i, row in before.items():
        if back in row["groups"]:
            check(set(inventory()[i]["groups"]) == {ORIGINAL, back}, "Groups changed")
            ec.modify_instance_attribute(InstanceId=i, Groups=[ORIGINAL])
    wait(inventory, lambda fleet: all(v["groups"] == [ORIGINAL] for v in fleet.values()))
    if front in left["securityGroups"]:
        perms = ec.describe_security_groups(GroupIds=[front])["SecurityGroups"][0]["IpPermissionsEgress"]
        if perms:
            ec.revoke_security_group_egress(GroupId=front, IpPermissions=perms)
    if back in left["securityGroups"]:
        perms = ec.describe_security_groups(GroupIds=[back])["SecurityGroups"][0]["IpPermissions"]
        if perms:
            ec.revoke_security_group_ingress(GroupId=back, IpPermissions=perms)
    for sg in left["securityGroups"]:
        def remove():
            try:
                ec.delete_security_group(GroupId=sg)
                return True
            except ClientError as e:
                if e.response["Error"]["Code"] != "DependencyViolation":
                    raise
                return False
        wait(remove, bool, 480, 8)
    result.update(remaining=wait(present, lambda r: not any(r.values())), completed=now())
    save()
    print("Remaining temporary resources", result["remaining"])


def stop():
    check(data["cleanup"]["completed"] and not any(present().values()) and idle(), "Check temporary resources")
    fleet = inventory()
    check(all(x["groups"] == [ORIGINAL] for x in fleet.values()), "Unexpected security groups")
    running = [i for i, x in fleet.items() if x["state"] == "running"]
    if running:
        data["stopRequest"] = dict(time=now(), id=ec.stop_instances(InstanceIds=running)["ResponseMetadata"]["RequestId"])
        save()
    print("Waiting for EC2 to stop", flush=True)
    fleet = wait(inventory, lambda f: all(x["state"] == "stopped" for x in f.values()), 600, 8)
    for r in ec.describe_instances(InstanceIds=IDS)["Reservations"]:
        for i in r["Instances"]:
            fleet[i["InstanceId"]].update(type=i["InstanceType"], zone=i["Placement"]["AvailabilityZone"],
                tags={t["Key"]: t["Value"] for t in i["Tags"] if t["Key"] in ("Project", "Owner", "Env", "Name")})
    volumes = ec.describe_volumes(Filters=[dict(Name="attachment.instance-id", Values=IDS)])["Volumes"]
    data["shutdown"] = dict(time=now(), fleet=fleet, history=history(), main=head(), idle=idle(),
                            volumes=[pick(v, "VolumeId VolumeType Size") for v in volumes])
    save()
    print(now(), {i: row["state"] for i, row in fleet.items()})


def execute(actions):
    name = sys.argv[1]
    try:
        print(now(), ACCOUNT, REGION, name, flush=True)
        actions[name]()
    except Exception as e:
        msg = pick(e.response["Error"], "Code") if isinstance(e, ClientError) else {"Code": type(e).__name__}
        if isinstance(e, ClientError):
            msg.update(operation=e.operation_name, requestId=e.response["ResponseMetadata"]["RequestId"])
        elif isinstance(e, RuntimeError):
            msg.update(reason=str(e))
        data.setdefault("errors", []).append(dict(time=now(), phase=name, **msg))
        save()
        raise


session = boto3.Session(region_name=REGION)
check(session.client("sts").get_caller_identity()["Account"] == ACCOUNT, "Unexpected account")
ec, cd, cw, cc, ssm, elb, s3, logs = map(session.client, (
    "ec2", "codedeploy", "cloudwatch", "codecommit", "ssm", "elbv2", "s3", "logs"))
data = json.loads(FILE.read_bytes()) if FILE.exists() else dict(accountId=ACCOUNT, region=REGION, application=APP)
check((data["accountId"], data["region"], data["application"]) == (ACCOUNT, REGION, APP), "Wrong state file")

if __name__ == "__main__":
    execute(dict(check=preflight, setup=setup, retry=retry, cleanup=cleanup, stop=stop))
