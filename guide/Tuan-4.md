# Hướng dẫn Tuần 4 — Kiểm thử tổng thể và hoàn thiện bài nộp

Dùng [kế hoạch Tuần 4](../work/Tuan-4.md) và [kết quả Tuần 3](../docs/bang-chung/tuan-3/ket-qua.md) để chuẩn bị một buổi demo. Ghi riêng người duyệt và cách thực thi từng lệnh trong log. Các tên phiên bản trong guide dùng cho buổi thử, còn deployment ID và kết quả phải lấy từ lần chạy thực tế.

Luồng demo đi từ Staging thành công đến hai lần duyệt và đo Canary. Sau khi đưa lưu lượng về Production, chạy hai ca lỗi riêng trên Staging, đối chiếu cảnh báo rồi dọn Lab.

## 1. Mở Lab và kiểm kê đầu buổi

1. Mở **AWS Academy → Learner Lab → Start Lab**. Khi phiên sẵn sàng, bấm **AWS**, chọn **N. Virginia (us-east-1)** và mở CloudShell. Kiểm tra thời gian Lab còn lại trước khi bắt đầu triển khai.
2. Chạy phần cấu hình bên dưới trong Bash của CloudShell. `OUT` là thư mục lưu minh chứng của buổi. Nếu mở thêm terminal, dùng lại đúng đường dẫn `OUT` đã in.

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
APP=cloudcomputing-r2-demo
BUCKET=cloudcomputing-r2-vinh-20261209-48b359
OUT="$HOME/tuan4-$(TZ=Asia/Ho_Chi_Minh date +%Y%m%d-%H%M%S)"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
mkdir -p "$OUT"
printf 'Account=%s Region=%s Time=%s\n' "$ACCOUNT" "$AWS_REGION" \
  "$(TZ=Asia/Ho_Chi_Minh date -Iseconds)" | tee "$OUT/context.txt"
printf 'OUT=%s\n' "$OUT"
```

3. Đối chiếu tài khoản `471112951492`, VPC `vpc-053560c848e1971c3` và tag `Project=CloudComputing-R2`, `Owner=NguyenQuangVinh`. Nếu tài khoản hoặc danh sách máy khác với baseline, dừng trước khi thay đổi tài nguyên. Tiếp tục với `LabRole` và `LabInstanceProfile` có sẵn. [Baseline Tuần 1](../docs/bang-chung/tuan-1/baseline-tuan-1.md)
4. Lưu cấu hình trước khi tạo ALB. Lệnh `fleet` sẽ dùng lại sau khi dừng máy.

```bash
fleet() {
  aws ec2 describe-instances --filters \
    Name=tag:Project,Values=CloudComputing-R2 \
    Name=instance-state-name,Values=pending,running,stopping,stopped \
    --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name,AZ:Placement.AvailabilityZone,Subnet:SubnetId,SG:SecurityGroups,Profile:IamInstanceProfile.Arn,Tags:Tags}' \
    --output json
}

fleet > "$OUT/ec2-before.json"
aws s3api get-public-access-block --bucket "$BUCKET" > "$OUT/s3-public-access.json"
for group in staging canary production; do
  aws deploy get-deployment-group --application-name "$APP" \
    --deployment-group-name "$group" > "$OUT/group-$group-before.json"
  aws deploy list-deployments --application-name "$APP" \
    --deployment-group-name "$group" --include-only-statuses Created Queued InProgress Ready Baking
done
```

| Nhóm | Máy phải khớp | Cấu hình cần đối chiếu |
|---|---|---|
| Staging | `i-011eacd0817586d31` | 2 alarm EC2. Dùng riêng cho hai ca thử lỗi. |
| Canary | `i-0593ce6472b2a703d`, `i-0398e84f3cf67d151` | 4 alarm EC2. |
| Production | `i-08e27b4d0dc7daee2`, `i-0a78bb03ea8b5f887` | 4 alarm EC2. Giữ bản tốt trong lúc đo Canary. |

5. Kiểm tra đúng bộ chọn tag `Project` và `Env` ở từng deployment group, `In-place / OneAtATime`, rollback khi lỗi hoặc dừng do alarm, và S3 Block Public Access bật cả bốn mục. Ghi ID `lastSuccessfulDeployment` của từng nhóm để khôi phục khi cần.
6. Trong **EC2 → Instances**, chỉ bật các máy đang dừng trong bảng. Chờ cả 5 máy qua status checks. Vào **Connect → Session Manager** trên từng máy và chạy:

```bash
systemctl is-active codedeploy-agent cc-r2-demo.service
curl -i --max-time 5 http://127.0.0.1:8080/health
```

   Lưu HTTP 200, `status=ok` và phiên bản thực tế. Hai máy Production phải có cùng bản tốt. `week3-good-1` là bản tốt cuối Tuần 3, dùng kết quả vừa đo để xác nhận.
7. Trong **CloudWatch**, mở dashboard `cc-r2-week3`. Kiểm tra 10 alarm EC2, alarm `cc-r2-deployment-failures`, rule EventBridge `cc-r2-deployments` và log group `/aws/events/cc-r2-deployments`. Trong **SNS**, kiểm tra topic `cc-r2-alerts` có subscription `Confirmed`. Chờ alarm của các máy đang chạy về `OK`. Chụp ảnh trước khi triển khai. Nếu cấu hình thiếu, đối chiếu hướng dẫn Tuần 3 để khôi phục đúng phần cần dùng. [Cấu hình giám sát Tuần 3](Tuan-3.md#2-cấu-hình-cloudwatch-và-sns)

## 2. Dựng ALB tạm và kiểm tra bản tốt

Trong **EC2**, tạo tài nguyên theo bảng. Nếu đã có tài nguyên Tuần 4, đối chiếu ID, tag và cấu hình trước khi dùng lại. Gắn tag `Project=CloudComputing-R2` và `Owner=NguyenQuangVinh` cho tài nguyên hỗ trợ tag. Ghi lại ID, ARN và security group gốc trước khi gắn nhóm bổ sung.

| Tài nguyên | Cấu hình |
|---|---|
| Security group `cc-r2-w4-alb-sg` | Inbound HTTP 80 chỉ từ IPv4 công khai của máy đo dạng `/32`. Outbound TCP 8080 tới security group đích. |
| Security group `cc-r2-w4-target-sg` | Inbound TCP 8080 từ security group ALB. Gắn bổ sung cho đúng 4 máy Canary và Production. Giữ security group gốc. |
| Target groups `cc-r2-w4-canary` và `cc-r2-w4-production` | Target type `Instances`, HTTP 8080, health check `/health`, thành công HTTP 200. Đăng ký đúng 2 máy mỗi nhóm. |
| ALB `cc-r2-week4` | Internet-facing, IPv4, gắn security group ALB. Dùng hai subnet `subnet-09b0a7b77062cf95b` và `subnet-0b1e0e412b9480017` nếu route table vẫn có đường tới Internet Gateway. |
| Listener HTTP 80 | Default rule chuyển tới cả hai target group, **Canary 0 / Production 100**. Tắt stickiness ở listener action và target groups. |

1. Dùng CloudShell làm máy đo thì chạy `curl -fsS https://checkip.amazonaws.com` ngay trong CloudShell và dùng IP trả về với hậu tố `/32`. Nếu dùng PowerShell trên máy mình, lấy IP từ máy đó. Khi kết nối lỗi, kiểm tra lại nguồn truy cập, DNS và target health.
2. Trong **CodeDeploy → Applications → Deployment groups → Edit**, gắn `cc-r2-w4-canary` cho nhóm `canary` và `cc-r2-w4-production` cho nhóm `production`. Giữ `In-place / OneAtATime`, đặt load balancer cho hai nhóm này và kiểm tra alarm, rollback sau khi lưu. Staging vẫn độc lập. [Tích hợp CodeDeploy với ALB](https://docs.aws.amazon.com/codedeploy/latest/userguide/integrations-aws-elastic-load-balancing.html)
3. Chờ ALB `active` và 4 target `healthy`. Từ máy đo gọi `http://<DNS-ALB>/health`, xác nhận HTTP 200 với bản Production cũ. Chụp listener 0/100 và hai target group trước khi triển khai. Nếu Lab từ chối tạo hay gắn ALB, lưu mã lỗi và tạm dừng phần chia lưu lượng.

## 3. Đưa một bản tốt lên Staging

**Buổi 29/12 dùng CloudShell** để theo dõi một lần push lên CodeCommit rồi duyệt từng nhóm. [Kiểm kê ngày 28/12](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md#giám-sát-và-đường-triển-khai) cho thấy có thể liệt kê pipeline nhưng dự án chưa có pipeline và `LabRole` chưa tin cậy CodePipeline. Giữ nguyên IAM.

Nếu Lab đã có pipeline được phép sử dụng, đối chiếu luồng **CodeCommit → Staging → Duyệt Canary → Canary → Duyệt Production → Production**. Cả ba bước CodeDeploy phải nhận cùng `SourceArtifact`. Giữ execution ở bước duyệt Production trong lúc đo `10/90`. Ghi execution ID, commit, artifact và từng deployment ID của cùng execution. Dùng các điều kiện ở mục 4 và 6 để bấm **Review → Approve/Reject**. Với luồng này, bỏ qua các lệnh watcher và các lượt tạo deployment thành công thủ công. [Manual approval trong CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/approvals-action-add.html)

### Chuẩn bị bản phát hành trên CodeCommit

Trong CloudShell, tạo clone mới. Trường hợp thư mục đã tồn tại, chọn một tên khác để giữ kết quả cũ.

```bash
git -c credential.helper= -c 'credential.helper=!aws codecommit credential-helper $@' \
  -c credential.UseHttpPath=true clone \
  "https://git-codecommit.$AWS_REGION.amazonaws.com/v1/repos/$APP" "$HOME/cc-week4"
cd "$HOME/cc-week4"
git config --local --add credential.helper ""
git config --local --add credential.helper '!aws codecommit credential-helper $@'
git config --local credential.UseHttpPath true
git config --local user.name "Nguyễn Quang Vinh"
git status --short --branch
git remote get-url origin
git ls-files -s scripts/*.sh
```

Kiểm tra email dùng cho Git đã được cấu hình trong clone trước khi commit. Xác nhận `origin` là CodeCommit, nhánh `main` và các hook có mode `100755`. Nếu clone đang có mode `100644`, dùng `git update-index --chmod=+x -- scripts/*.sh` và xem lại phần được stage. [Cấu hình xác thực Git cho CodeCommit](https://docs.aws.amazon.com/codecommit/latest/userguide/setting-up-https-unixes.html)

Sửa `app/config.json` thành bản thử tốt có version riêng. Chọn tên khác nếu `week4-good-1` đã chạy trên Production.

```json
{"version": "week4-good-1", "preinstall_fail": false, "healthy": true}
```

```bash
bash scripts/predeploy-test.sh > "$OUT/predeploy-good.log" 2>&1
cat "$OUT/predeploy-good.log"
```

Chỉ tiếp tục khi lệnh test trả mã 0, đủ 4 bài test với kết quả `OK` và dòng `[predeploy] PASS`. Xem diff và commit.

```bash
git add -- app/config.json
git diff --cached --check
git diff --cached --stat
git commit -m "prepare week 4 release for canary"
RELEASE_SHA="$(git rev-parse HEAD)"
printf '%s\n' "$RELEASE_SHA" | tee "$OUT/release-commit.txt"
```

### Chạy watcher và lấy đúng artifact

1. Trong CloudShell dùng **Actions → Upload file** để tải [watch-staging.py](../learner/watch-staging.py) từ repo GitHub lên thư mục home. Script có thể chạy từ home và tự lấy source mới từ CodeCommit. Mở terminal CloudShell thứ hai, điền lại `OUT` từ mục 1, rồi chạy:

```bash
read -r -p 'Duong dan OUT da in o muc 1: ' OUT
if [ -d "$OUT" ] && [ -f "$HOME/watch-staging.py" ]; then
  (set -o pipefail; python3 -u -B "$HOME/watch-staging.py" | tee "$OUT/watch-staging.jsonl")
else
  printf 'Kiem tra lai OUT va file watch-staging.py\n' >&2
fi
```

2. Chờ `waiting`. Trong terminal của clone, chạy `git push origin main`. Xác nhận `detected` khớp `RELEASE_SHA`. Từ các dòng `uploaded` và `created` ghi bucket, key, SHA-256 và deployment ID. Chờ `succeeded`. Một lần push chỉ đi qua một trigger.
3. Lấy deployment ID và tải lại ZIP vào `OUT` để kiểm tra SHA-256. Giữ giá trị ETag của object dùng cho hai lần duyệt sau.

```bash
read -r -p 'Deployment ID Staging o dong created: ' STAGE_ID
read -r -p 'S3 key o dong uploaded: ' RELEASE_KEY
read -r -p 'SHA-256 o dong uploaded: ' RELEASE_HASH
aws deploy get-deployment --deployment-id "$STAGE_ID" > "$OUT/staging-good.json"
aws s3 cp "s3://$BUCKET/$RELEASE_KEY" "$OUT/release.zip"
printf '%s  %s\n' "$RELEASE_HASH" "$OUT/release.zip" | sha256sum -c -
ETAG="$(aws s3api head-object --bucket "$BUCKET" --key "$RELEASE_KEY" \
  --query ETag --output text | tr -d '"')"
```

4. Đối chiếu `deploymentInfo.revision.s3Location` trong `staging-good.json` với artifact vừa kiểm tra. Qua Session Manager, gọi `/health` trên Staging. Điều kiện đạt gồm đúng một máy, hook `BeforeInstall` và `ValidateService` thành công, HTTP 200 và đúng bản mới. Lưu log từng hook theo mục 8.

## 4. Duyệt từ Staging sang Canary

1. Trước khi duyệt, kiểm tra kết quả test, deployment Staging, `/health`, SHA-256 của ZIP, 11 alarm `OK` và listener vẫn 0/100. Xác nhận hai máy Production trả cùng bản cũ. Nếu thiếu một điều kiện, dừng ở Staging và ghi lý do.
2. Ghi quyết định duyệt vào bảng ở mục 8 ngay khi trực tiếp thực hiện. Dùng giờ Việt Nam từ `TZ=Asia/Ho_Chi_Minh date -Iseconds`, tên người duyệt **Nguyễn Quang Vinh**, ID Staging, commit và SHA-256.
3. Khi dùng CloudShell, chạy lệnh sau từ terminal đã đặt `STAGE_ID`, `RELEASE_KEY`, `RELEASE_SHA` và `ETAG`. Kiểm tra cả bốn giá trị trước khi chạy.

```bash
CANARY_ID="$(aws deploy create-deployment --application-name "$APP" \
  --deployment-group-name canary \
  --s3-location "bucket=$BUCKET,key=$RELEASE_KEY,bundleType=zip,eTag=$ETAG" \
  --description "week4 source=$RELEASE_SHA staging=$STAGE_ID operator=NguyenQuangVinh" \
  --query deploymentId --output text)"
printf '%s\n' "$CANARY_ID"
```

4. Trong CodeDeploy, chờ deployment kết thúc và kiểm tra **2/2 máy** thành công. Mở Session Manager để xác nhận hai máy Canary trả HTTP 200 và bản mới. Hai máy Production vẫn trả bản cũ, listener vẫn 0/100. Ghi lại log cho cả hai nhóm.

## 5. Chia lưu lượng 10/90 và đo

1. Trong **ALB → Listeners and rules → Default rule**, chỉnh **Canary 10 / Production 90**, stickiness tắt. Chụp rule, target health và dashboard. Dùng tab thứ hai để theo dõi 4 target và cảnh báo trong khi đo.
2. Từ CloudShell đã được cho phép, nhập DNS của ALB và hai phiên bản thực tế. Nếu máy đo chạy PowerShell, có thể dùng [mẫu đo Tuần 3](Tuan-3.md#chuyển-10-lưu-lượng-sang-canary) với hai version mới. Chọn một máy đo cho mỗi lượt.

```bash
read -r -p 'DNS cua ALB, khong kem http://: ' ALB_DNS
read -r -p 'Version cu tren Production: ' OLD_VERSION
read -r -p 'Version moi tren Canary: ' NEW_VERSION
SAMPLE="$OUT/canary-$(TZ=Asia/Ho_Chi_Minh date +%Y%m%d-%H%M%S).csv"

(
  set -o pipefail
  python3 -u - "$ALB_DNS" "$OLD_VERSION" "$NEW_VERSION" "$SAMPLE" <<'PY' | tee "$SAMPLE.summary.txt"
import csv
import json
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

dns, old, new, file = sys.argv[1:]
if not dns or not old or not new or old == new:
    raise SystemExit("Nhap DNS va hai phien ban khac nhau")
tz = timezone(timedelta(hours=7))
start = time.monotonic()
counts = Counter()

with open(file, "x", encoding="utf-8", newline="") as handle:
    rows = csv.writer(handle)
    rows.writerow(["Time", "Request", "HTTP", "Version", "OK"])
    for index in range(1, 301):
        code, body = 0, {}
        try:
            with urlopen(f"http://{dns}/health", timeout=5) as res:
                code = res.status
                body = json.load(res)
        except HTTPError as exc:
            code = exc.code
        except (URLError, TimeoutError, ValueError):
            pass
        if not isinstance(body, dict):
            body = {}
        version = body.get("version", "ERROR")
        ok = code == 200 and body.get("status") == "ok" and version in (old, new)
        rows.writerow([datetime.now(tz).isoformat(), index, code, version, ok])
        handle.flush()
        if not ok:
            print(f"Request {index}: HTTP {code}, version={version}. Dung do.")
            raise SystemExit(1)
        counts[version] += 1
        if index % 30 == 0:
            print(f"{index}/300 request OK")
        if index != 300:
            time.sleep(1.02)

elapsed = time.monotonic() - start
print(f"Duration={elapsed:.3f}s Canary={counts[new]} Production={counts[old]}")
print(f"Canary percentage={100 * counts[new] / 300:.2f}%")
if elapsed < 300 or not counts[new] or not counts[old]:
    raise SystemExit("Du lieu chua du de duyet Production")
PY
)
if [ -f "$SAMPLE" ]; then
  sha256sum "$SAMPLE" | tee "$SAMPLE.sha256"
fi
```

3. Nếu có HTTP lỗi, timeout, sai version, target lỗi hoặc alarm chuyển `ALARM`, dừng phép đo và giữ CSV đã thu. Nếu xác minh Production cũ còn khỏe, đưa listener về 0/100 và thử lại `/health`. Giữ bước duyệt Production ở trạng thái chưa duyệt. Khi Production cũng lỗi, xác định nhóm còn khỏe và kiểm tra rollback trước khi đổi rule. [Cách ALB xử lý target group không khỏe](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-action-types.html)
4. Khi chạy lại, dùng tệp CSV mới để giữ kết quả từng lượt. Dùng 300 dòng HTTP 200 trong ít nhất 5 phút có cả hai version. Ghi số yêu cầu thực tế của từng nhóm và lỗi nếu có. Tỷ lệ mẫu có thể lệch so với trọng số 10/90.

## 6. Duyệt Production và hoàn tất lượt tốt

1. Xác nhận 2/2 máy Canary chạy đúng bản mới, mục 5 đạt yêu cầu, 4 target khỏe, alarm ở `OK`, bucket/key/ETag và SHA-256 khớp lần duyệt đầu. Ghi quyết định thứ hai với ID Canary và ID bản Production cũ.
2. Khi chạy luồng CloudShell, triển khai đúng ZIP đã dùng ở Staging và Canary:

```bash
PROD_ID="$(aws deploy create-deployment --application-name "$APP" \
  --deployment-group-name production \
  --s3-location "bucket=$BUCKET,key=$RELEASE_KEY,bundleType=zip,eTag=$ETAG" \
  --description "week4 source=$RELEASE_SHA canary=$CANARY_ID operator=NguyenQuangVinh" \
  --query deploymentId --output text)"
printf '%s\n' "$PROD_ID"
```

3. Kiểm tra từng máy Production đạt `Succeeded` và `/health` trả HTTP 200 đúng bản mới. Xác nhận cả 4 target khỏe rồi đặt listener về **Canary 0 / Production 100**. Chụp rule, gọi lại `/health` qua ALB và lưu kết quả. Vì hai nhóm cùng version sau bước này, dùng rule listener để xác nhận toàn bộ lưu lượng về Production.
4. Nếu deployment thất bại, lưu trạng thái và xem `rollbackInfo`. Chờ rollback rồi kiểm tra phiên bản thực tế trên từng máy trước khi thay đổi trọng số.

## 7. Thử lỗi trên Staging và kiểm tra cảnh báo

Chỉ chạy sau khi lượt tốt đã hoàn tất. Lưu lịch sử Canary và Production trước ca lỗi rồi dùng lại lệnh sau sau hai ca để so sánh. Kiểm tra ba nhóm đã rảnh và ghi revision tốt của Staging. Với pipeline đã cấu hình, giữ các ca lỗi ngoài nhánh nguồn tự động.

```bash
for group in canary production; do
  aws deploy list-deployments --application-name "$APP" \
    --deployment-group-name "$group" --query deployments --output json \
    > "$OUT/$group-before-faults.json"
done
```

### Chuẩn bị revision thử riêng

Từ clone CodeCommit đã dùng ở mục 3, tạo worktree tạm trên CloudShell từ `RELEASE_SHA`. Mỗi cấu hình thử được commit trong worktree tạm để đóng ZIP. Giữ commit và ZIP trong phiên thực hành để đối chiếu. Các commit thử không cần đẩy vào `main` trên CodeCommit.

```bash
TRIAL="$(mktemp -d "$HOME/cc-w4-staging-XXXXXX")"
git worktree add --detach "$TRIAL" "$RELEASE_SHA"
```

| Ca thử | Nội dung `app/config.json` trong `TRIAL` | Kết quả cần thấy |
|---|---|---|
| Chặn trước khi cài | `{"version":"week4-blocked","preinstall_fail":true,"healthy":true}` | `BeforeInstall` trả 42, `Install` bị bỏ qua. Bản tốt vẫn trả 200. |
| Khôi phục sau khi cài | `{"version":"week4-unhealthy","preinstall_fail":false,"healthy":false}` | Gate trước cài đạt, `ValidateService` gặp HTTP 503. CodeDeploy tạo lượt rollback đúng revision tốt. |

Thay cấu hình theo từng hàng, làm xong và lưu log ca chặn trước khi sang ca 503. Dùng `(cd "$TRIAL" && bash scripts/predeploy-test.sh)` để kiểm tra trước. Ca chặn cần mã 42, ca 503 cần mã 0 trước khi deploy. Sau đó chạy đoạn dưới cho từng ca, mỗi lần một nhãn.

```bash
read -r -p 'Nhan ca thu (blocked hoac unhealthy): ' CASE
unset TEST_SHA TEST_KEY
if [[ "$CASE" == blocked || "$CASE" == unhealthy ]] &&
   git -C "$TRIAL" add -- app/config.json &&
   git -C "$TRIAL" commit -m "test staging $CASE in week 4"; then
  TEST_SHA="$(git -C "$TRIAL" rev-parse HEAD)"
  TEST_ZIP="$OUT/staging-$CASE-$TEST_SHA.zip"
  TEST_KEY="staging-tests/$TEST_SHA/$(date -u +%Y%m%dT%H%M%S)-$CASE.zip"
  if git -C "$TRIAL" archive --format=zip --output="$TEST_ZIP" "$TEST_SHA" \
       app scripts systemd tests appspec.yml README.md .gitattributes &&
     aws s3api put-object --bucket "$BUCKET" --key "$TEST_KEY" --body "$TEST_ZIP" \
       --server-side-encryption AES256 --tagging 'Project=CloudComputing-R2&Owner=NguyenQuangVinh'; then
    sha256sum "$TEST_ZIP" | tee "$TEST_ZIP.sha256"
  else
    unset TEST_KEY
  fi
else
  printf 'Kiem tra lai nhan ca thu va thay doi trong worktree\n' >&2
fi
```

Chỉ khi upload thành công, kiểm tra bucket/key và xác nhận group đích là **Staging** rồi chạy:

```bash
if [[ "$TEST_KEY" == staging-tests/* ]] &&
   BAD_ID="$(aws deploy create-deployment --application-name "$APP" \
     --deployment-group-name staging \
     --s3-location "bucket=$BUCKET,key=$TEST_KEY,bundleType=zip" \
     --description "week4 staging test=$CASE source=$TEST_SHA" \
     --query deploymentId --output text)"; then
  printf 'Case=%s Commit=%s S3=%s/%s Deployment=%s\n' \
    "$CASE" "$TEST_SHA" "$BUCKET" "$TEST_KEY" "$BAD_ID" | tee "$TEST_ZIP.source.txt"
else
  printf 'Kiem tra lai upload va phan hoi CodeDeploy\n' >&2
fi
```

- **Ca chặn:** Mở `BAD_ID`, lưu `BeforeInstall` lỗi mã 42 và `Install` bị bỏ qua. Xác nhận `/health` vẫn trả đúng bản tốt. Nếu có lượt rollback, lưu ID và kết quả thật. `NO_INSTANCES` với bản cũ vẫn khỏe được ghi đúng theo trạng thái đó.
- **Ca 503:** Lưu lỗi HTTP 503 từ `ValidateService`. Xem `rollbackInfo.rollbackDeploymentId`, theo dõi ID mới và lưu log cả hai lượt. Chỉ ghi tự động khôi phục thành công khi rollback `Succeeded`, ZIP khớp bản tốt và `/health` trả 200 đúng version. Nếu phải triển khai ZIP tốt thủ công, ghi rõ lượt phục hồi đó. [Rollback trong CodeDeploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments-rollback-and-redeploy.html)
- Sau mỗi ca, mở dashboard `cc-r2-week3`, kiểm tra `DeploymentFailures`, lịch sử alarm và thư SNS. Lưu giờ sự kiện, giờ chuyển `ALARM`, deployment ID và ảnh. Chờ alarm về `OK` trước bước triển khai tiếp theo. Các alarm kiểm tra EC2 được dùng để dừng triển khai khi máy lỗi, còn alarm đếm lỗi deployment được dùng để thông báo sự kiện thất bại.
- Sau hai ca, lấy danh sách Canary/Production vào tệp `<group>-after-faults.json` bằng cùng truy vấn ở đầu mục. So sánh từng danh sách với `<group>-before-faults.json`. Kiểm tra lại bản tốt trên CodeCommit `main` và ba môi trường.

## 8. Thu minh chứng và đối chiếu

Chạy đoạn sau cho mọi deployment cần ghi vào báo cáo, gồm lượt tốt, bị chặn, lỗi 503 và rollback. Lấy ID thật trên CodeDeploy rồi nhập khi được hỏi.

```bash
read -r -p 'Deployment ID can luu: ' ID
aws deploy get-deployment --deployment-id "$ID" > "$OUT/$ID.json"
aws deploy list-deployment-instances --deployment-id "$ID" > "$OUT/$ID-instances.json"
for instance in $(aws deploy list-deployment-instances --deployment-id "$ID" \
    --query instancesList --output text); do
  aws deploy get-deployment-instance --deployment-id "$ID" --instance-id "$instance" \
    > "$OUT/$ID-$instance-hooks.json"
done
```

Trong **CloudWatch → Logs Insights**, chọn `/aws/events/cc-r2-deployments`, đặt khoảng thời gian đúng buổi và chạy truy vấn sau. Thay ID mẫu bằng các ID thực tế. Xuất kết quả hoặc lưu ảnh cùng JSON của các deployment.

```text
fields @timestamp, detail.deploymentId, detail.deploymentGroup, detail.state
| filter detail.application = "cloudcomputing-r2-demo"
| filter detail.deploymentId in ["ID_THUC_TE_1", "ID_THUC_TE_2"]
| sort @timestamp asc
```

Lập bảng kết quả trong `docs/bang-chung/tuan-4/ket-qua.md` khi có minh chứng. Với mỗi lượt, ghi commit nguồn, tên hoặc key ZIP, SHA-256, môi trường, deployment ID, trạng thái, ID rollback nếu có và liên kết ảnh/JSON. Đối chiếu `START` và trạng thái cuối theo từng deployment. Mỗi lần duyệt cần một dòng có dữ liệu thực tế:

| Giờ UTC+7 | Chuyển nhóm | Người thao tác (`operator`) | Deployment nguồn | Commit và SHA-256 ZIP | Quyết định và căn cứ | Deployment sau khi duyệt |
|---|---|---|---|---|---|---|
| | Staging → Canary | Nguyễn Quang Vinh | | | | |
| | Canary → Production | Nguyễn Quang Vinh | | | | |

Điền tên khi bạn trực tiếp duyệt. Dùng cùng cách ghi người thao tác trong bảng kết quả, báo cáo và log. Nếu có execution của CodePipeline, ghi execution ID và giữ lịch sử phê duyệt tương ứng.

Ảnh AWS cần thấy Account ID, region và thời gian. Che email, thông tin đăng nhập và URL xác nhận SNS. Tải tệp từ CloudShell bằng **Actions → Download file** với đường dẫn đầy đủ trong `OUT`. Chép bằng chứng đã rà soát vào repo. [Cách tải tệp từ CloudShell](https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html)

## 9. Ghi chi phí, dọn Lab và kết thúc phiên

1. Chờ deployment và rollback kết thúc. Kiểm tra `main` trên CodeCommit còn ở bản tốt và dừng trigger thử nghiệm còn chạy. Tải log, ảnh, CSV, bảng duyệt và số liệu chi phí trước khi dọn.
2. Ghi thời điểm, mức tín dụng hiển thị trước và sau buổi trên trang Learner Lab. Nếu có quyền xem Cost Explorer, lưu khoảng ngày, đơn vị tiền tệ và nhóm dịch vụ. Nếu Lab chỉ hiển thị mức tín dụng đã dùng, ghi theo đúng nguồn đó. EC2 đã dừng vẫn có thể còn chi phí từ EBS và các tài nguyên giữ lại. [Trạng thái EC2 và chi phí](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html)
3. Kiểm tra `Project`, `Owner`, region và ARN trước khi dọn. Gỡ hai target group Tuần 4 khỏi CodeDeploy. Khôi phục cấu hình đã lưu từ mục 1. Nếu cấu hình đầu buổi là `WITHOUT_TRAFFIC_CONTROL` và không có target group, xác nhận trường `loadBalancerInfo` cũng rỗng. Nếu Console vẫn giữ tên cũ, đặt rõ danh sách rỗng cho đúng hai nhóm sau khi kiểm tra cấu hình gốc:

   ```bash
   for group in canary production; do
     aws deploy update-deployment-group --application-name "$APP" \
       --current-deployment-group-name "$group" \
       --deployment-style deploymentType=IN_PLACE,deploymentOption=WITHOUT_TRAFFIC_CONTROL \
       --load-balancer-info '{"targetGroupInfoList":[]}'
   done
   ```

4. Trong EC2 Console, xóa ALB Tuần 4 cùng listener, chờ AWS bỏ tham chiếu rồi xóa hai target group tạm. Bỏ security group bổ sung khỏi đúng 4 máy và giữ security group gốc. Xóa hai security group tạm sau khi tháo các rule tham chiếu giữa chúng. Khi gặp `ResourceInUse`, đợi tài nguyên phụ thuộc được giải phóng và kiểm tra lại.
5. Trong **EC2 → Instances**, chọn đúng 5 máy của dự án và **Stop instance**. Chờ cả 5 hiện `Stopped`. Chạy lại `fleet > "$OUT/ec2-after.json"` và chụp trạng thái. Lưu danh sách tài nguyên còn giữ và lý do.
6. Nếu môn học yêu cầu xóa toàn bộ tài nguyên demo cuối đợt, làm sau khi đã sao lưu đầy đủ bản nộp và minh chứng. Đối chiếu danh sách được phép xóa theo thứ tự ở [kế hoạch Tuần 4](../work/Tuan-4.md#tối-ưu-chi-phí-và-cleanup). Giữ repository, ZIP và log còn cần cho việc chấm cho đến khi đã có bản lưu có thể mở lại.
7. Tải `ec2-after.json` và ảnh cuối buổi trước khi bấm **End Lab** trên AWS Academy. Kiểm tra trang Learner Lab hiện `Terminated` và `00:00`.

## 10. Chốt bài nộp

- **README và sơ đồ.** Rà lại hướng dẫn chạy app, lệnh test, các hook, luồng từ commit đến ZIP và cách đọc bảng minh chứng. Cập nhật sơ đồ nếu cách chạy thực tế khác thiết kế dự kiến.
- **Báo cáo và nhật ký.** Khi có kết quả, ghi ngày UTC+7, thời lượng thực tế và cùng một SHA minh chứng cho mỗi ngày ở báo cáo và worklog. Mỗi ngày làm việc có ít nhất một commit gồm nội dung thực tế. Kiểm tra link commit, deployment ID, ZIP, người thao tác, ảnh và số liệu trước khi nộp.
- **Video.** Dùng [các mốc ngày 31/12](../docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112) để tìm phần push, lỗi và rollback trên Staging. Dùng [bảng ngày 29/12](../docs/bang-chung/tuan-4/ket-qua.md#bảng-minh-chứng) cho hai lần duyệt, Canary và SNS.

### Chuẩn bị vấn đáp

| Câu hỏi | Ý chính cần giải thích |
|---|---|
| Sau khi push, ai tạo deployment? | [Watcher](../learner/watch-staging.py) trên CloudShell phát hiện commit mới, đóng ZIP, tải lên S3 và gọi CodeDeploy cho Staging. CodeDeploy dùng `LabRole` để tìm máy theo tag. EC2 dùng `LabInstanceProfile` để lấy bản phát hành. |
| Vì sao 4 bài test đạt mà vẫn có lượt lỗi? | Bốn bài test chạy trên bản tốt. Để thử HTTP 503, Staging nhận một ZIP lỗi riêng. `ValidateService` phát hiện lỗi sau cài đặt. Ca mã 42 ngày 29/12 bị `BeforeInstall` chặn trước khi cài. |
| Làm sao biết rollback tự động? | Ở 07:35, `Initiated by` ghi `CodeDeploy rollback`. Lượt này có ID mới, trỏ đến lượt lỗi và dùng lại ZIP tốt. Ở 08:00, `/health` trả 200 và đúng phiên bản ban đầu. |
| Hai lần duyệt kiểm tra gì? | Lần đầu kiểm tra Staging, mã băm ZIP, target và alarm. Lần sau kiểm tra thêm [300 phản hồi](../docs/bang-chung/tuan-4/canary-2026-12-29.csv) trước khi đưa cùng ZIP lên Production. |
| Vì sao Canary nhận 33 thay vì 30 yêu cầu? | Trọng số 10/90 quy định xác suất chọn nhóm cho mỗi yêu cầu. Mẫu ngày 29/12 có 33/300 lượt Canary, tức 11%. |
| Sau khi dừng máy còn chi phí nào? | 50 GiB EBS, các ZIP trên S3 và log CloudWatch vẫn được lưu. Đọc [chi phí theo kỳ](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-và-tài-nguyên-giữ-lại) riêng với credit lũy kế của Lab. |

### Checklist sau khi tự chạy

**Chuẩn bị cục bộ ngày 27/12** · [Kết quả kiểm tra và danh sách chuẩn bị demo](../docs/bang-chung/tuan-4/kiem-tra-2026-12-27.md)

- [x] Rà góp ý Tuần 3 và chuẩn bị danh sách kiểm tra cho buổi demo Tuần 4.
- [x] Đọc AppSpec, đối chiếu 5 hook và kiểm tra cú pháp các đoạn Bash trong guide.
- [x] Chạy 4 bài test ứng dụng và thử gate trên bản sao cục bộ, gồm mã 42, cấu hình HTTP 503 và chặn cấu hình lỗi ở Canary/Production.

**Kiểm kê Lab ngày 28/12** · [Kết quả kiểm kê](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md) · [Nhật ký JSON](../docs/bang-chung/tuan-4/inventory-2026-12-28.json)

- [x] Mở Lab tại `us-east-1`. Đối chiếu ID và tag `Project`, `Owner`, `Env` của 1 máy Staging, 2 máy Canary và 2 máy Production.
- [x] Xác nhận 5/5 máy `Online` qua SSM. Dịch vụ CodeDeploy và ứng dụng đều `active`. Cả 5 lần gọi `/health` trả HTTP 200 với `week3-good-1`.
- [x] Đối chiếu 3 deployment ID với Tuần 3. Cả ba nhóm dùng cùng ZIP trên S3, khớp SHA-256 và commit trên nhánh `main` của CodeCommit. Bốn mục Block Public Access đều bật.
- [x] Kiểm tra từng nhóm CodeDeploy triển khai theo `OneAtATime`, gắn lần lượt 2/4/4 alarm và bật rollback khi triển khai lỗi hoặc bị alarm dừng.
- [x] Kiểm tra dashboard, rule EventBridge và log group. Xác nhận 11/11 alarm `OK` lúc 21:43:11 và 1 đăng ký email SNS đã xác nhận. Lưu [ảnh đầu buổi](../docs/bang-chung/tuan-4/inventory-2026-12-28.jpg).
- [x] Kiểm tra quyền CodePipeline và `LabRole`. Chọn [watcher trên CloudShell](../learner/watch-staging.py) và hai lần duyệt thủ công cho buổi demo.
- [x] Lưu [ảnh 5 máy đã dừng](../docs/bang-chung/tuan-4/shutdown-2026-12-28.jpg) và đối chiếu SHA-256 của JSON. Sau khi End Lab, AWS Academy hiển thị `Terminated` và `00:00`.
- [x] Ghi [tài nguyên giữ lại và lý do](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md#tài-nguyên-giữ-lại) cho buổi demo.
- [x] Kiểm tra [các mốc credit](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md#theo-dõi-credit). Không đủ số đọc để tách riêng phiên 28/12. [Cost Explorer](../docs/bang-chung/tuan-4/costs-2026-12-27-29.csv) ghi chi phí theo ngày UTC của toàn tài khoản.

**Demo trên Lab ngày 29/12** · [Kết quả](../docs/bang-chung/tuan-4/ket-qua.md) · [Nhật ký JSON](../docs/bang-chung/tuan-4/demo-2026-12-29.json)

- [x] Đối chiếu commit CodeCommit `eeb4eb3`, AppSpec, 5 hook và 3 nhóm triển khai. 4/4 bài kiểm thử đạt.
- [x] [Hai lần duyệt](../docs/bang-chung/tuan-4/ket-qua.md#quyết-định-duyệt) lúc 11:03:27 và 11:13:17. Staging `d-HUSSHOPMN`, Canary `d-LL5NI0RMN` và Production `d-WLQNJGQMN` dùng cùng ZIP và đều thành công.
- [x] Kiểm tra rule [0/100](../docs/bang-chung/tuan-4/alb-before-2026-12-29.jpg) → [10/90](../docs/bang-chung/tuan-4/alb-canary-2026-12-29.jpg) → [0/100](../docs/bang-chung/tuan-4/alb-after-2026-12-29.jpg). [CSV](../docs/bang-chung/tuan-4/canary-2026-12-29.csv) có 300/300 HTTP 200 trong 311,931 giây. Canary nhận 33 yêu cầu (11%), Production nhận 267 (89%).
- [x] Thử [mã 42](../docs/bang-chung/tuan-4/blocked-2026-12-29.jpg) và [HTTP 503](../docs/bang-chung/tuan-4/unhealthy-2026-12-29.jpg) riêng trên Staging. Hai lần tự khôi phục thành công. Lịch sử Canary và Production giữ nguyên.
- [x] Đối chiếu [dashboard](../docs/bang-chung/tuan-4/dashboard-2026-12-29.jpg), 14 sự kiện CloudWatch của 7 ID và hai thư SNS [lúc 11:17:37](../docs/bang-chung/tuan-4/sns-2026-12-29.jpg) và [lúc 11:35:37](../docs/bang-chung/tuan-4/sns-unhealthy-2026-12-29.jpg).
- [x] Xác nhận đủ 11 alarm `OK`, gỡ ALB, 2 nhóm đích và 2 security group tạm. [Cả 5 EC2 đã dừng](../docs/bang-chung/tuan-4/cleanup-2026-12-29.jpg) và dùng lại nhóm mạng gốc.
- [x] Ghi [credit và tài nguyên giữ lại](../docs/bang-chung/tuan-4/ket-qua.md#dọn-tài-nguyên-và-theo-dõi-credit). [End Lab](../docs/bang-chung/tuan-4/budget-after-2026-12-29.jpg) lúc 11:53, trạng thái `Terminated`, đồng hồ `00:00`. Mức lũy kế 4,50/50 USD chưa tách được chi phí của riêng phiên này.

**Đối chiếu ngày 30/12** · [Bảng minh chứng](../docs/bang-chung/tuan-4/ket-qua.md#đối-chiếu-ngày-3012) · [JSON kiểm kê](../docs/bang-chung/tuan-4/review-2026-12-30.json)

- [x] Đọc lại 7 deployment trên CodeDeploy. Đối chiếu 14 sự kiện CloudWatch, hai lần duyệt của Nguyễn Quang Vinh và hai cặp ID lỗi → rollback.
- [x] Tính lại SHA-256 của [3 ZIP trên S3](../docs/bang-chung/tuan-4/s3-review-2026-12-30.jpg) và CSV 300 dòng. Kiểm tra 31 mốc 10/90, 33 yêu cầu Canary và 267 yêu cầu Production.
- [x] So giờ chuyển alarm với hai thư và chỉ số SNS ngày 29/12. Đã giao 2 thông báo, không có lần giao lỗi.
- [x] Xuất [chi phí 27–29/12 UTC](../docs/bang-chung/tuan-4/costs-2026-12-27-29.csv) theo ngày và dịch vụ. Đối chiếu [credit và tài nguyên giữ lại](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-và-tài-nguyên-giữ-lại).
- [x] Xác nhận 5 EC2 đã dừng, giữ 50 GiB EBS và không còn ALB, nhóm đích hay security group tạm. [End Lab](../docs/bang-chung/tuan-4/budget-after-2026-12-30.jpg) lúc 14:14, trạng thái `Terminated`, đồng hồ `00:00`.

**Hoàn thiện báo cáo và video ngày 31/12** · [Sơ đồ và README](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/52a3902cb081b6f037ca4406f0ab088975148c9b) · [Mốc video](../docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112)

- [x] Vẽ lại [sơ đồ Draw.io](../docs/bang-chung/tuan-4/kien-truc-tuan-4.drawio) theo luồng đã chạy và xuất [PNG](../docs/bang-chung/tuan-4/kien-truc-tuan-4.png).
- [x] Cập nhật [README](../README.md) với cách chạy ứng dụng, kiểm tra hook, triển khai theo nhóm và khôi phục bản tốt.
- [x] Chạy lại 4 bài kiểm thử và [kiểm tra minh chứng cục bộ](../learner/check-week4.py). Rà số liệu, liên kết và [câu hỏi vấn đáp](#chuẩn-bị-vấn-đáp).
- [x] Quay push lên CodeCommit, triển khai thành công, thử HTTP 503 và rollback trên Staging. Kiểm tra `/health` trước và sau khi thử lỗi.
- [x] Hoàn thành `demo_cloud_cicd.mp4` dài 8 phút 58 giây. Đã mở được trang video trên Drive khi chưa đăng nhập. Gắn liên kết vào báo cáo.
- [x] Ghi cùng commit GitHub `52a3902` và thời lượng 1 giờ 30 phút theo kế hoạch trong báo cáo và nhật ký.
- [x] Nguyễn Quang Vinh xác nhận đã dừng cả 5 EC2 và End Lab sau khi quay.

**Chốt bài nộp dự kiến 01/01/2027 · Đã rà soát sớm vào ngày 31/12/2026**

- [x] Đối chiếu [bốn nhật ký](../docs/bang-chung/tuan-4/ket-qua.md#tổng-kết-bốn-tuần) với báo cáo. Tuần 4 có 5 ngày, mỗi ngày dùng cùng một SHA GitHub trong hai bảng. Tổng 8 giờ 15 phút, không cộng thêm 45 phút dự kiến của ngày 01/01.
- [x] Kiểm tra các tệp trên nhánh `main`, đường dẫn trong báo cáo, quyền xem video và các mốc triển khai. Đối chiếu 7 lượt ngày 29/12 riêng với 3 lượt Staging trong video.
- [x] Rà lại [việc dọn Lab](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-và-tài-nguyên-giữ-lại). Ghi mức lũy kế [5,40/50 USD](../docs/bang-chung/tuan-4/budget-video-2026-12-31.png) tại 00:00 của video ngày 31/12 và tách riêng ước tính Cost Explorer.
- [x] Hoàn thiện báo cáo theo mẫu các tuần trước, kèm liên kết mã nguồn, sơ đồ, video, minh chứng và khai báo công cụ.
