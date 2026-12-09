#!/usr/bin/env bash
set -u

region=us-east-1
project=CloudComputing-R2
repo=cloudcomputing-r2-demo
bucket=${1:-}

if ! command -v aws >/dev/null 2>&1; then
  printf '%s\n' 'Cần AWS CLI và phiên Learner Lab đang hoạt động.' >&2
  exit 1
fi

export AWS_PAGER=""
printf 'Thời gian: %s\nRegion: %s\n' "$(date -Iseconds)" "$region"
account="$(aws sts get-caller-identity --region "$region" --query Account --output text)" || exit 1
printf 'Account ID: %s\n' "$account"

failed=0
check() {
  printf '\n--- %s ---\n' "$1"
  shift
  if ! aws --region "$region" "$@"; then
    failed=1
    printf '%s\n' 'Không đọc được kết quả. Xem lỗi của thao tác ở trên.' >&2
  fi
}

check 'CodeCommit repositories' codecommit list-repositories
check 'CodeDeploy applications' deploy list-applications --query applications
check 'CodePipeline · quyền đọc' codepipeline list-pipelines --query 'pipelines[].name'
check 'ALB · quyền đọc' elbv2 describe-load-balancers --query 'LoadBalancers[?Type==`application`].[LoadBalancerName,VpcId]'
check 'Target groups · quyền đọc' elbv2 describe-target-groups --query 'TargetGroups[].[TargetGroupName,VpcId,Port]'
check 'LabInstanceProfile' iam get-instance-profile --instance-profile-name LabInstanceProfile \
  --query 'InstanceProfile.{Name:InstanceProfileName,Roles:Roles[].RoleName}'
check 'EC2 dự án' ec2 describe-instances \
  --filters "Name=tag:Project,Values=$project" 'Name=instance-state-name,Values=pending,running,stopping,stopped' \
  --query 'Reservations[].Instances[].{Id:InstanceId,Type:InstanceType,AZ:Placement.AvailabilityZone,State:State.Name,Profile:IamInstanceProfile.Arn,Tags:Tags,Volumes:BlockDeviceMappings[].Ebs.VolumeId}'
check 'EBS dự án' ec2 describe-volumes --filters "Name=tag:Project,Values=$project" \
  --query 'Volumes[].{Id:VolumeId,Type:VolumeType,SizeGiB:Size,AZ:AvailabilityZone,State:State,Tags:Tags}'
check 'CodeCommit main và commit ID' codecommit get-branch --repository-name "$repo" --branch-name main
if [[ -n "$bucket" ]]; then
  check 'S3 region' s3api get-bucket-location --bucket "$bucket"
  check 'S3 Block Public Access' s3api get-public-access-block --bucket "$bucket"
  check 'S3 mã hóa' s3api get-bucket-encryption --bucket "$bucket"
  check 'S3 Object Ownership' s3api get-bucket-ownership-controls --bucket "$bucket"
  check 'S3 tags' s3api get-bucket-tagging --bucket "$bucket"
fi

printf '\n%s\n' 'Các lệnh liệt kê chỉ xác minh quyền đọc. Xác nhận agent trong shell của từng EC2 bằng systemctl is-active codedeploy-agent.'
exit "$failed"
