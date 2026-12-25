# Hướng dẫn Tuần 3 — Triển khai Canary và giám sát trên AWS

Tiếp tục từ [kết quả Staging Tuần 2](../docs/bang-chung/tuan-2/ket-qua.md), dùng CodeDeploy để cài cùng một bản ứng dụng lên Canary và Production. Dùng ALB để chia lưu lượng, CloudWatch để theo dõi lỗi và SNS để gửi thông báo.

## 1. Kiểm tra tài nguyên và chọn cách triển khai

Mở Learner Lab tại `us-east-1`. Chạy các lệnh Bash trong CloudShell và đối chiếu với [tài nguyên Tuần 1](../docs/bang-chung/tuan-1/baseline-tuan-1.md).

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
APP=cloudcomputing-r2-demo
BUCKET=cloudcomputing-r2-vinh-20261209-48b359
OUT="$HOME/tuan-3-$(TZ=Asia/Ho_Chi_Minh date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
printf '%s  %s  %s\n' "$ACCOUNT" "$AWS_REGION" "$(TZ=Asia/Ho_Chi_Minh date -Iseconds)" | tee "$OUT/context.txt"
```

Chỉ tiếp tục khi đúng tài khoản `471112951492`. Dùng `LabRole` và `LabInstanceProfile` có sẵn.

```bash
aws ec2 describe-instances --filters Name=tag:Project,Values=CloudComputing-R2 \
  --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name,Type:InstanceType,AZ:Placement.AvailabilityZone,Tags:Tags}' \
  --output json | tee "$OUT/ec2-start.json"
aws s3api get-public-access-block --bucket "$BUCKET"
for group in staging canary production; do
  aws deploy get-deployment-group --application-name "$APP" --deployment-group-name "$group" \
    --query 'deploymentGroupInfo.{Group:deploymentGroupName,Role:serviceRoleArn,Tags:ec2TagSet,Style:deploymentStyle,Config:deploymentConfigName,Alarms:alarmConfiguration,Rollback:autoRollbackConfiguration,Last:lastSuccessfulDeployment}' \
    --output json | tee "$OUT/group-$group.json"
done
```

| Deployment group | EC2 cần khớp | Vai trò |
|---|---|---|
| `staging` | `i-011eacd0817586d31` | Chạy test và thử lỗi, không nhận traffic từ ALB. |
| `canary` | `i-0593ce6472b2a703d`, `i-0398e84f3cf67d151` | Nhận bản mới trước. |
| `production` | `i-08e27b4d0dc7daee2`, `i-0a78bb03ea8b5f887` | Giữ bản tốt trong lúc quan sát. |

- Mỗi nhóm dùng hai tag group riêng cho `Project=CloudComputing-R2` và `Env=<tên nhóm>`. Kiểm tra `Owner=NguyenQuangVinh`, cấu hình in-place `CodeDeployDefault.OneAtATime` và bốn cờ S3 Block Public Access.
- Chỉ bật máy cần dùng. Khi EC2 qua status checks và SSM Online, vào **EC2 → Connect → Session Manager**. Chạy `systemctl is-active codedeploy-agent` trên từng máy và kiểm tra kết quả `active`.
- Gắn `Project` và `Owner` cho tài nguyên mới. Nếu thiếu quyền, lưu thao tác và mã lỗi, dừng phần bị chặn và báo GVHD. Giữ nguyên quyền của `LabRole`.

### Chọn một trong hai cách triển khai

**CloudShell như Tuần 2.** Trong bản clone CodeCommit, kiểm tra nhánh `main` và quyền `100755` của các hook bằng `git ls-files -s scripts/*.sh`. Trước mỗi lần push, chạy `python3 -B learner/watch-staging.py` ở terminal riêng và chờ `waiting`. [Script](../learner/watch-staging.py) chỉ triển khai một lần lên Staging. Người vận hành duyệt và triển khai thủ công lên Canary và Production.

**CodePipeline nếu Lab cho phép.** [Tuần 1 chưa xác nhận quyền dùng LabRole](../docs/bang-chung/tuan-1/baseline-tuan-1.md#kiểm-tra-quyền-lab). Khi GVHD xác nhận và có đủ quyền, tắt watcher, thiết lập luồng sau khi đã có bản nền.

```text
CodeCommit main → Staging → Manual Approval → Canary → Manual Approval → Production
```

Cả ba action CodeDeploy dùng chung ZIP `SourceArtifact`. Giữ lần duyệt thứ hai trong lúc đo lưu lượng. Lưu execution ID, commit, deployment ID và [lịch sử duyệt](https://docs.aws.amazon.com/codepipeline/latest/userguide/approvals.html). Khi pipeline hoạt động, bỏ qua thao tác tạo deployment thủ công.

## 2. Cấu hình CloudWatch và SNS

### Cảnh báo EC2

1. Trong **SNS → Topics**, tạo Standard topic `cc-r2-alerts`, đăng ký Email và xác nhận qua thư. Kiểm tra trạng thái `Confirmed`.
2. Trong **CloudWatch → Alarms → Create alarm → EC2 → Per-Instance Metrics**, tạo hai alarm cho từng máy với `StatusCheckFailed_Instance` và `StatusCheckFailed_System`. Đặt tên `cc-r2-<instance-id>-Instance` hoặc `cc-r2-<instance-id>-System`. Chọn `Maximum >= 1` trong 1 phút, gửi SNS khi chuyển sang `ALARM`.
3. Trong **CodeDeploy → Deployment group → Edit**, gắn alarm theo đúng máy, gồm 2 cho Staging, 4 cho Canary và 4 cho Production. Bật dừng khi có alarm, không bỏ qua lỗi đọc alarm. Bật rollback cho `DEPLOYMENT_FAILURE` và `DEPLOYMENT_STOP_ON_ALARM`. [Cấu hình alarm trong CodeDeploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-create-alarms.html)
4. Đọc lại cấu hình nhóm bằng lệnh ở mục 1. Chờ alarm của các máy đang chạy về `OK` trước khi triển khai.

### Cảnh báo triển khai thất bại

Tạo log group Standard `/aws/events/cc-r2-deployments`. Trong **EventBridge → Rules**, tạo rule `cc-r2-deployments` trên default event bus với mẫu sau.

```json
{
  "source": ["aws.codedeploy"],
  "detail-type": ["CodeDeploy Deployment State-change Notification"],
  "detail": {
    "application": ["cloudcomputing-r2-demo"],
    "deploymentGroup": ["staging", "canary", "production"]
  }
}
```

Chọn target **CloudWatch Logs** và chuyển nguyên sự kiện vào log group vừa tạo. Trong **Metric filters → Create metric filter**, cấu hình các giá trị sau.

| Thiết lập | Giá trị |
|---|---|
| Filter pattern | `{ $.detail.state = "FAILURE" }` |
| Namespace / metric | `CloudComputingR2/CodeDeploy` / `DeploymentFailures` |
| Giá trị mỗi lần khớp | `1` |
| Alarm | `Sum >= 1` trong 5 phút, missing data `notBreaching`, gửi SNS |

Tạo [metric filter](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/MonitoringLogData.html) trước khi thử lỗi vì bộ lọc chỉ đếm sự kiện mới. Alarm này thông báo sau khi deployment thất bại. Alarm EC2 ở trên có thể dừng deployment đang chạy.

### Dashboard

Tạo dashboard `cc-r2-week3` với trạng thái alarm, hai metric EC2, `DeploymentFailures` và widget Logs Insights. Chọn log group của EventBridge rồi nhập truy vấn sau.

```text
fields @timestamp, detail.deploymentId, detail.deploymentGroup, detail.state, detail.application, detail.revision
| sort @timestamp desc
| limit 30
```

Nếu thiếu revision, tra ZIP theo deployment ID ở mục 8. Thêm liên kết tới lịch sử CodeDeploy và CodePipeline nếu có. Chụp dashboard lúc bình thường và khi có lỗi.

## 3. Triển khai bản nền lên Canary và Production

[Log ngày 17/12](../docs/bang-chung/tuan-2/staging-2026-12-17.json) ghi nhận `week2-good-2` đã qua Staging, còn Canary và Production chưa có deployment. Nếu hai nhóm đã có bản tốt, ghi lại ID và phiên bản rồi bỏ qua bước cài lần đầu.

Bật cả 5 máy. Kiểm tra deployment `d-HE7KAR4FN` của Tuần 2 và đối chiếu ZIP với mục `artifacts.E` trong log.

```bash
aws deploy get-deployment --deployment-id d-HE7KAR4FN \
  --query 'deploymentInfo.{Status:status,Group:deploymentGroupName,Revision:revision}' --output json
KEY=revisions/7a766fe6bb9ffc3e33e9fa5738bbe30785f50f3f/1797518652356050071.zip
aws s3 cp "s3://$BUCKET/$KEY" "$OUT/baseline.zip"
sha256sum "$OUT/baseline.zip"
```

SHA-256 cần khớp `07c6f87c821c27f65db1e9669e04197dfa0c63f3a21c9c7b9534509aee28fffb`. Nếu ZIP hoặc phiên bản trên Staging đã thay đổi, xác minh lại bản tốt trước khi duyệt.

### Cách triển khai và kiểm tra từng nhóm

1. Trên Staging, kiểm tra `Succeeded`, kết quả test, `ValidateService` và `/health`. Qua Session Manager, chạy `curl -i --max-time 5 http://127.0.0.1:8080/health`. Kết quả cần có HTTP 200, `status=ok` và đúng phiên bản.
2. Duyệt Canary. Trong **CodeDeploy → Applications → cloudcomputing-r2-demo → Create deployment**, chọn group `canary` và giữ nguyên bucket, key, Version ID hoặc ETag của ZIP đã kiểm tra trên Staging. Ghi SHA và ID Staging vào mô tả.
3. Kiểm tra cả hai máy `Succeeded`, `BeforeInstall` và `ValidateService` đạt, rồi gọi `/health` trên từng máy. Với [OneAtATime](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployment-configurations.html), cả nhóm vẫn có thể thành công khi máy cuối lỗi.
4. Khi hai máy Canary đều chạy đúng bản nền, duyệt Production và lặp lại bước 2–3 cho group `production`. Lưu riêng hai deployment ID mới. Lần cài đầu chưa có bản trước đó để tự rollback.

## 4. Kiểm tra Staging và cảnh báo

### Thử lỗi BeforeInstall

**Chạy cả hai phép thử ngày 22/12.** Tải [verify-staging.py](../learner/verify-staging.py) lên CloudShell rồi chạy `python3 -u verify-staging.py day22`. Bản sao đặt tên `lab22.py` dùng cùng tham số `day22`. Chế độ này yêu cầu lịch sử còn đúng 9 lượt Staging, 1 Canary và 1 Production như [ngày 21/12](../docs/bang-chung/tuan-3/baseline-2026-12-21.json). Script giữ một máy Staging để thử, chờ alarm về `OK` giữa hai lần và dừng 5 EC2 của dự án khi các nhóm không còn triển khai.

Chụp dashboard `cc-r2-week3` khi thấy `Capture`, kiểm tra thư SNS và tải `staging-2026-12-22.json` khi thấy `Download`. Đối chiếu `tests`, `logsInsights`, `shutdown.instanceStates` và mục `errors` nếu có. Nếu dùng chế độ này, bỏ qua các lệnh tạo deployment riêng dưới đây.

**Chạy từng bước.** Chỉ bật Staging. Lưu lịch sử của ba nhóm trước khi thử. Chạy lại khối này với `PHASE=after` sau khi rollback kết thúc.

```bash
PHASE=before
for group in staging canary production; do
  aws deploy list-deployments --application-name "$APP" --deployment-group-name "$group" \
    --output json | tee "$OUT/$group-$PHASE.json"
done
```

**Thử trên bản sao ZIP, giữ nguyên `main`.** Tải [verify-staging.py](../learner/verify-staging.py) vào CloudShell bằng **Actions → Upload file**. Chờ Staging qua status checks và hai alarm EC2 của Staging về `OK`. Chạy lần lượt hai lệnh sau, chỉ chạy lệnh thứ hai khi thấy `Staging ready`.

```bash
python3 -B verify-staging.py check
python3 -B verify-staging.py before-install
```

Script kiểm tra SHA-256 của ZIP ngày 17/12, chỉ đổi `preinstall_fail` trong bản sao rồi tạo một deployment trên Staging. Tải file `staging-*-before-install.json` về thư mục bằng chứng. Kiểm tra thư SNS riêng. Nếu đã có deployment ID mà script dừng giữa chừng, tra ID đó trong CodeDeploy trước khi chạy lại.

**Nếu thử qua CodeCommit**, làm bước 1 thay cho lệnh `before-install`. Dùng bước 2–4 để đối chiếu kết quả của cả hai cách. Bước 5 chỉ áp dụng khi đã push bản lỗi.

1. Trong `app/config.json` của clone CodeCommit, đặt `preinstall_fail=true` và giữ `healthy=true`. Kiểm tra [mã thoát 42 như Tuần 2](Tuan-2.md#8-tình-huống-b--gate-lỗi-trước-cài-đặt), rồi commit và push theo luồng đã chọn ở mục 1. Bỏ qua lệnh `publish_staging` để tránh triển khai trùng.
2. Xác nhận Staging `Failed` tại `BeforeInstall` và bỏ qua `Install`. Lấy ID khôi phục ở `rollbackInfo.rollbackDeploymentId` nếu có. Khi rollback hoàn tất, kiểm tra `/health` và phiên bản cũ.
3. So sánh lịch sử trước và sau. Canary và Production phải giữ nguyên danh sách ID. Nếu dùng CodePipeline, kiểm tra execution dừng trước bước duyệt đầu tiên.
4. Tra đúng ID lỗi trong Logs Insights. Đối chiếu sự kiện `FAILURE`, metric `DeploymentFailures`, lịch sử alarm và thư báo lỗi SNS.
5. Hoàn tác commit gây lỗi bằng `git revert --no-edit <SHA-bản-lỗi>`, chạy `bash scripts/predeploy-test.sh` và push bản sửa. Nếu tạo deployment mới, lưu ID và dừng tại bước duyệt đầu.

### Thử dừng deployment bằng alarm

Sau khi rollback thành công và alarm lỗi triển khai về `OK`, dùng `python3 -B verify-staging.py alarm` trên CloudShell hoặc thực hiện thủ công như dưới đây. Chỉ chọn một cách. Lệnh này tạo một deployment riêng với ZIP tốt và mô phỏng alarm EC2 của Staging.

Chọn alarm EC2 của **Staging** đang `OK`, đã gắn với group và chỉ có action gửi SNS. Nếu Lab cho phép mô phỏng, triển khai lại bản tốt lên Staging. Khi deployment ở `InProgress`, chạy lệnh sau với đúng tên alarm.

```bash
ALARM=cc-r2-i-011eacd0817586d31-Instance
aws cloudwatch set-alarm-state --alarm-name "$ALARM" --state-value ALARM \
  --state-reason "Week 3 - controlled Staging deployment test"
aws cloudwatch describe-alarm-history --alarm-name "$ALARM" \
  --history-item-type StateUpdate --max-items 10 --output json | tee "$OUT/staging-alarm-history.json"
```

Kiểm tra lý do dừng, ID rollback, `/health` và trạng thái alarm sau khi về `OK`. [SetAlarmState](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_SetAlarmState.html) có thể chỉ có hiệu lực vài giây. Chỉ kết luận CodeDeploy đã dừng khi có trạng thái `Stopped` và lý do tương ứng.

Nếu deployment đã `Succeeded` trước khi CodeDeploy dừng được, giữ nguyên log của lần đó. [Script thử lại ngày 22/12](../learner/retry-staging-alarm.py) chỉ dùng khi lượt gần nhất là `d-T6F4B0GIN`, có log `staging-2026-12-22.json` cùng script gốc và chỉ Staging đang chạy. Chạy `python3 -u retry-staging-alarm.py` trong CloudShell. Bản sao ZIP thêm 90 giây chờ cuối `BeforeInstall`, giữ nguyên ứng dụng. Script mô phỏng alarm tối đa hai lần khi deployment đang chạy rồi lưu `alarm-2026-12-22.json`.

Hai script trả mã thoát khác 0 nếu chưa xác nhận được cả `Stopped` và rollback `Succeeded`. Ngày 22/12, lần đầu chạy xong trước khi bị dừng. Lần hai bị dừng trước khi cài và rollback báo `NO_INSTANCES`. Đọc [kết quả từng lượt](../docs/bang-chung/tuan-3/ket-qua.md#kiểm-tra-staging-ngày-22122026) trước khi quyết định thử lại.

## 5. Cấu hình Application Load Balancer

Trong buổi 23/12, CloudShell là máy đo. [alb23.py](../learner/alb23.py) kiểm tra bản nền, tạo ALB và dọn tài nguyên. [release23.py](../learner/release23.py) kiểm tra ZIP, thu log và đo 300 yêu cầu thay cho đoạn PowerShell ở mục 6. Hai lệnh `canary` và `production` cần được chạy riêng sau khi duyệt từng bước. Các script này dùng ID và lịch sử của Lab đầu buổi 23/12.

Người trực tiếp thao tác có thể đặt `CC_RELEASE_OPERATOR` trước khi chạy lệnh duyệt. Ví dụ, khi Nguyễn Quang Vinh tự chạy bước Canary, dùng `CC_RELEASE_OPERATOR='Nguyễn Quang Vinh' python3 -B release23.py canary`. Nếu bỏ trống, log ghi `Not specified`.

Bật cả 5 máy và kiểm tra bản nền. Dùng VPC `vpc-053560c848e1971c3` của Tuần 1.

| Thành phần | Cấu hình |
|---|---|
| Security group `cc-r2-alb` | Cho phép HTTP 80 từ IPv4 công khai của máy đo (`/32`) và kết nối TCP 8080 tới các máy đích. |
| Security group của máy đích | Cho phép TCP 8080 từ `cc-r2-alb`. Chỉ gắn bổ sung cho 4 máy Canary và Production. Giữ nguyên nhóm chung. |
| Target groups | Tạo `cc-r2-canary` và `cc-r2-production` kiểu Instances, HTTP 8080. Mỗi nhóm nhận đúng hai ID ở mục 1. Health check `/health`, mã `200`. |
| ALB `cc-r2-week3` | Internet-facing, IPv4, gắn `cc-r2-alb`. Kiểm tra hai subnet `subnet-09b0a7b77062cf95b` và `subnet-0b1e0e412b9480017` ở hai AZ có đường ra Internet Gateway. |
| Listener HTTP 80 | Default action **Forward to target groups**. Đặt Canary 0, Production 100, tắt stickiness. Kiểm tra không có rule khác chuyển hướng `/health`. |

Trong CodeDeploy, bật [load balancing](https://docs.aws.amazon.com/codedeploy/latest/userguide/integrations-aws-elastic-load-balancing.html) cho từng nhóm Canary và Production với target group tương ứng. Giữ `OneAtATime`. Chờ 4 target `healthy`, mở `http://<DNS-ALB>/health` trên máy đo và chụp rule **0/100**. Nếu Lab chặn ALB, lưu lỗi và dừng phần chia lưu lượng.

## 6. Triển khai bản mới và đo lưu lượng

### Duyệt từ Staging sang Canary

1. Đổi `version` trong `app/config.json` thành `week3-good-1`, giữ `healthy=true` và `preinstall_fail=false`. Chạy `bash scripts/predeploy-test.sh`. Commit và push lên CodeCommit theo mục 1.
2. Đối chiếu SHA trong `detected`, ZIP và SHA-256 trong `uploaded`, deployment ID trong `created`. Nếu dùng CodePipeline, lấy commit và artifact của cùng execution.
3. Duyệt khi Staging `Succeeded`, test và hook đạt, `/health` trả 200 đúng phiên bản, các alarm liên quan ở `OK` và Canary vẫn nhận 0% lưu lượng.
4. Triển khai cùng ZIP lên Canary. Kiểm tra từng máy theo mục 3. Hai máy Canary phải trả bản mới, hai máy Production vẫn trả bản cũ.

### Chuyển 10% lưu lượng sang Canary

Trong **Listeners and rules**, đổi trọng số **Canary / Production** thành **10/90**. Chụp rule và theo dõi target health cùng dashboard trong lúc đo.

Chạy PowerShell trên máy đã cho phép ở mục 5. Nhập tên DNS của ALB, bỏ phần `http://`. Thay hai phiên bản nếu cần. Kết quả được lưu vào CSV.

```powershell
$alb = Read-Host 'DNS cua ALB'
$old = 'week2-good-2'
$new = 'week3-good-1'
if ($old -eq $new) { throw 'Can hai phien ban khac nhau' }
$file = "canary-$(Get-Date -Format yyyyMMdd-HHmmss).csv"
for ($i = 1; $i -le 300; $i++) {
    $version = 'ERROR'
    $code = 0
    $ok = $false
    try {
        $res = Invoke-WebRequest -Uri "http://$alb/health" -UseBasicParsing -DisableKeepAlive -TimeoutSec 5
        $code = [int]$res.StatusCode
        $body = $res.Content | ConvertFrom-Json -ErrorAction Stop
        $version = $body.version
        $ok = $code -eq 200 -and $body.status -eq 'ok' -and $version -in @($old, $new)
    } catch {
        if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
    }
    [pscustomobject]@{
        Time = (Get-Date -Format o)
        Request = $i
        HTTP = $code
        Version = $version
        OK = $ok
    } | Export-Csv -Path $file -NoTypeInformation -Append -Encoding UTF8
    if (-not $ok) { Write-Warning 'Dung do, dua Canary ve 0% ngay'; break }
    Start-Sleep -Seconds 1
}
$rows = @(Import-Csv -Path $file)
$rows | Group-Object Version, HTTP, OK | Select-Object Count, Name
$hits = @($rows | Where-Object { $_.OK -eq 'True' -and $_.Version -eq $new }).Count
"Canary $hits / $($rows.Count) = $([math]::Round(100 * $hits / $rows.Count, 2))%"
```

Nếu gặp lỗi, target mất trạng thái khỏe hoặc alarm chuyển `ALARM`, xử lý ngay theo mục 7. Đoạn PowerShell chỉ ghi nhận phản hồi. [ALB không tự chuyển toàn bộ lưu lượng sang nhóm khỏe](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-action-types.html) khi nhóm còn lại mất hết target khỏe.

### Duyệt từ Canary sang Production

| Kiểm tra | Điều kiện để duyệt lần 2 |
|---|---|
| Mẫu đo | Đủ 300 yêu cầu trong ít nhất 5 phút, có cả hai phiên bản. Ghi số phản hồi mỗi phiên bản và tỷ lệ đo được, không ép kết quả bằng đúng 10%. |
| Chất lượng | Không lỗi HTTP, timeout, sai version hoặc sai `status`. Cả 4 target khỏe, alarm liên quan `OK`. |
| Nguồn bản phát hành | ZIP, SHA hoặc execution vẫn khớp lần duyệt đầu. Lưu ID bản Production cũ để có thể khôi phục. |

Khi đạt, duyệt và triển khai cùng ZIP lên Production. Kiểm tra cả hai máy rồi đưa trọng số về **0/100**, chụp rule và gọi lại `/health` qua ALB. Lúc này cả hai nhóm cùng phiên bản nên cần đối chiếu rule để xác nhận lưu lượng đã về Production.

## 7. Xử lý lỗi và rollback

- **Lỗi khi đo Canary.** Nếu bản Production cũ vẫn khỏe, đưa Canary về 0% ngay, từ chối duyệt và kiểm tra lại `/health` qua ALB. Nếu Canary đã `Succeeded` nhưng cần khôi phục, triển khai lại ZIP tốt trước đó cho nhóm này.
- **Deployment thất bại hoặc bị alarm dừng.** Kiểm tra `rollbackInfo`, chờ [CodeDeploy khôi phục](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments-rollback-and-redeploy.html) rồi kiểm tra phiên bản trên từng máy. Lưu ID rollback riêng. Nếu Production lỗi, xác minh nhóm còn khỏe trước khi đổi trọng số.

## 8. Lưu bằng chứng và kết thúc buổi

Chạy trong CloudShell cho mỗi deployment, kể cả lần thất bại và rollback.

```bash
read -r -p 'Deployment ID: ' ID
aws deploy get-deployment --deployment-id "$ID" \
  --query 'deploymentInfo.{ID:deploymentId,Application:applicationName,Group:deploymentGroupName,Status:status,Created:createTime,Completed:completeTime,Revision:revision,Error:errorInformation,Rollback:rollbackInfo}' \
  --output json | tee "$OUT/$ID.json"
aws deploy list-deployment-instances --deployment-id "$ID" \
  --output json | tee "$OUT/$ID-instances.json"
for instance in $(aws deploy list-deployment-instances --deployment-id "$ID" --query instancesList --output text); do
  aws deploy get-deployment-instance --deployment-id "$ID" --instance-id "$instance" \
    --output json > "$OUT/$ID-$instance-hooks.json"
done
```

Lưu log, ảnh và CSV vào `docs/bang-chung/tuan-3/`. Lập bảng `ket-qua.md` theo [mẫu Tuần 2](../docs/bang-chung/tuan-2/ket-qua.md), ghi commit, ZIP, nhóm, deployment ID, trạng thái, ID rollback và liên kết JSON. Với mỗi lần duyệt, ghi người duyệt, thời gian, lý do và ID liên quan.

Ảnh AWS cần thấy Account ID, region và thời gian. Che thông tin đăng nhập, địa chỉ email và URL SNS trước khi đưa vào Git.

1. Chờ triển khai và rollback hoàn tất. Kiểm tra `main` đã về bản tốt và dừng các trigger không còn dùng.
2. Đối chiếu ID, tag `Project` và `Owner`. Gỡ tích hợp ALB khỏi các deployment group trước khi xóa ALB và target group thử nghiệm. Tháo security group bổ sung, giữ nhóm gốc và bản ZIP tốt.
3. Dừng cả 5 EC2, chạy lại lệnh kiểm kê ở mục 1 với tên tệp `ec2-end.json`. Kiểm tra trạng thái `stopped` và ghi chi phí tài nguyên còn giữ.

## Checklist hoàn thành Tuần 3

- [x] Kiểm tra quyền của `LabRole` và chọn CloudShell. Cả 5 EC2 đều có SSM `Online` và CodeDeploy agent `active`.
- [x] Gắn 2 alarm cho Staging, 4 cho Canary và 4 cho Production. Cả ba nhóm đã bật rollback khi triển khai lỗi hoặc bị dừng do alarm.
- [x] Cấu hình EventBridge, CloudWatch Logs và alarm `DeploymentFailures`. Kiểm tra rule và bộ lọc với 5 mẫu sự kiện.
- [x] Xác nhận đăng ký email SNS `cc-r2-alerts`. [Dashboard ngày 20/12](../docs/bang-chung/tuan-3/monitoring-2026-12-20.jpg) hiển thị 11/11 alarm `OK` trước khi dừng cả 5 EC2. [Log AWS](../docs/bang-chung/tuan-3/monitoring-2026-12-20.json)
- [x] Triển khai bản nền `week2-good-2` lên Canary (`d-TNNZYOJHN`) và Production (`d-X3R53LJHN`). Cả 5 EC2 trả HTTP 200 đúng phiên bản tại `/health`. [Ảnh và log ngày 21/12](../docs/bang-chung/tuan-3/ket-qua.md)
- [x] Staging chặn `d-6RZOFNFIN` tại `BeforeInstall` với mã 42. Rollback `d-K29NB0GIN` thành công, Canary và Production giữ nguyên lịch sử. [Ảnh](../docs/bang-chung/tuan-3/staging-2026-12-22.jpg) · [Log](../docs/bang-chung/tuan-3/staging-2026-12-22.json)
- [x] Đối chiếu `FAILURE` của `d-6RZOFNFIN` với `DeploymentFailures = 1`, [dashboard](../docs/bang-chung/tuan-3/dashboard-2026-12-22.jpg) và [thư SNS](../docs/bang-chung/tuan-3/sns-2026-12-22.jpg) lúc 22:26:58 ngày 22/12.
- [x] Mô phỏng alarm EC2. CodeDeploy dừng `d-TK22M3GIN` với `ALARM_ACTIVE`. Rollback `d-8QRVJPFIN` báo `Failed / NO_INSTANCES`, bản tốt vẫn trả HTTP 200. [Ảnh](../docs/bang-chung/tuan-3/alarm-2026-12-22.jpg) · [Thư SNS](../docs/bang-chung/tuan-3/sns-alarm-2026-12-22.jpg) · [Log và trạng thái 5 máy đã dừng](../docs/bang-chung/tuan-3/alarm-2026-12-22.json)
- [x] [Hai lần duyệt](../docs/bang-chung/tuan-3/ket-qua.md#hai-lần-duyệt) cho `week3-good-1`. Staging `d-CZATGAPIN`, Canary `d-FE01T5PIN` và Production `d-NKY372QIN` dùng [cùng một ZIP](../docs/bang-chung/tuan-3/alb-2026-12-23.json).
- [x] ALB [0/100](../docs/bang-chung/tuan-3/alb-before-2026-12-23.jpg) → [10/90](../docs/bang-chung/tuan-3/alb-canary-2026-12-23.jpg) → [0/100](../docs/bang-chung/tuan-3/alb-after-2026-12-23.jpg). [300 phản hồi HTTP 200](../docs/bang-chung/tuan-3/canary-2026-12-23.csv), gồm 37 từ Canary (12,33%) và 263 từ Production.
- [x] Đã rà soát [ảnh và log của 10 deployment](../docs/bang-chung/tuan-3/ket-qua.md#rà-soát-ngày-25122026), xác nhận 5 EC2 đã dừng và chốt [worklog 19–25/12](../work/Tuan-3.md#worklog-tuần-3).
