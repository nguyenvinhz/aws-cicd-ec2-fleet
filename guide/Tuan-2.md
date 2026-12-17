# Hướng dẫn Tuần 2 — Deploy Staging, pre-deploy gate và automatic rollback

Hướng dẫn này sử dụng [tài nguyên từ Tuần 1](../docs/bang-chung/tuan-1/baseline-tuan-1.md) để triển khai ứng dụng từ CodeCommit lên EC2 Staging bằng CodeDeploy in-place. Ba tình huống cần kiểm tra gồm triển khai thành công, chặn bản lỗi ở `BeforeInstall` và tự động rollback khi `ValidateService` thất bại.

## 1. Xác định tài nguyên và đường triển khai

### Tài nguyên kế thừa Tuần 1

| Thiết lập | Giá trị đã ghi trong baseline |
|---|---|
| Region duy nhất | `us-east-1` |
| CodeCommit / nhánh | `cloudcomputing-r2-demo` / `main` |
| Bucket S3 riêng tư | `cloudcomputing-r2-vinh-20261209-48b359` |
| EC2 Staging | `i-011eacd0817586d31`, tên `cc-r2-staging-1` |
| Tag chọn máy | `Project=CloudComputing-R2` **và** `Env=staging` |
| IAM | EC2 dùng `LabInstanceProfile`; CodeDeploy dùng `LabRole` có sẵn nếu được phép PassRole/assume role |
| Hệ điều hành | Amazon Linux 2023 x86_64 |
| Cổng / endpoint | HTTP `8080`, `/` hiển thị version, `/health` kiểm tra dịch vụ |

Đối chiếu lại các ID trong phiên Lab hiện tại. Nếu Lab đã reset hoặc tài nguyên không còn, xác minh và cập nhật baseline trước khi tiếp tục. Không tạo lại 5 EC2 chỉ để làm Tuần 2; chỉ cần khởi động máy Staging, giữ 4 máy Canary/Production ở trạng thái dừng.

### Chọn đường triển khai theo quyền Lab

| Điều kiện hiện tại | Cách thực hiện |
|---|---|
| CodeDeploy được phép, dùng CloudShell | Chọn một trong hai cách ở mục 6. Chạy script theo dõi `main` để tự deploy sau push, hoặc dùng `publish_staging` khi thử thủ công từng bước. |
| GVHD đã xác nhận và Lab cho phép CodePipeline với role có sẵn | Đọc mục 10 trước khi chạy các tình huống; dùng Source CodeCommit → Deploy Staging làm đường triển khai duy nhất. |
| CodeDeploy/PassRole/đọc artifact bị chặn | Dừng bước AWS phụ thuộc quyền đó, lưu lỗi và báo GVHD Huỳnh Xuân Phụng; vẫn có thể chuẩn bị source/test cục bộ. |

Baseline Tuần 1 ghi `LabRole` có trust cho CodeDeploy, **chưa có principal CodePipeline** và CodePipeline không xuất hiện trong danh sách dịch vụ Lab đã đối chiếu. Vì vậy chưa tự tạo pipeline. Không tạo IAM user, role, instance profile hoặc access key; giữ nguyên policy/trust của `LabRole`. Việc liệt kê được pipeline không chứng minh quyền tạo hoặc assume role. [Baseline quyền Lab](../docs/bang-chung/tuan-1/baseline-tuan-1.md#kiểm-tra-quyền-lab) · [Yêu cầu trust của CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/pipelines-create-service-role-cli.html)

## 2. Mở Lab, chuẩn bị CloudShell và Staging

Các khối `bash` dưới đây chạy trong **AWS CloudShell tại us-east-1**. Các lệnh ghi “trên EC2” chạy trong **Session Manager của máy Staging**. Không dán Bash vào PowerShell trên Windows. Chạy từng khối, dừng khi gặp lỗi ngoài lỗi được chủ động thử ở mục 8–9.

### Trong CloudShell

1. Start Lab, mở Console, chọn `us-east-1`; ghi Account ID, giờ bắt đầu và giờ hết hạn phiên.
2. Dùng danh tính tạm thời của Lab/CloudShell; không đưa credential vào source hoặc ảnh.
3. Khởi tạo biến cho phiên làm việc:

```bash
set -euo pipefail
export AWS_DEFAULT_REGION=us-east-1
export AWS_PAGER=""
LAB_REGION=us-east-1
REPOSITORY=cloudcomputing-r2-demo
ARTIFACT_BUCKET=cloudcomputing-r2-vinh-20261209-48b359
APPLICATION=cloudcomputing-r2-demo
STAGING_INSTANCE=i-011eacd0817586d31
SESSION_DIR="$(mktemp -d -t cc-r2-week2-XXXXXXXX)"
date -Iseconds
aws sts get-caller-identity --query Account --output text
printf 'Region=%s\nEvidence tạm=%s\n' "$LAB_REGION" "$SESSION_DIR"
aws ec2 describe-instances --instance-ids "$STAGING_INSTANCE" \
  --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name,Tags:Tags,Profile:IamInstanceProfile.Arn}'
```

Đối chiếu `Project`, `Owner`, `Env=staging` và `LabInstanceProfile` trước khi khởi động:

```bash
aws ec2 start-instances --instance-ids "$STAGING_INSTANCE"
aws ec2 wait instance-status-ok --instance-ids "$STAGING_INSTANCE"
```

### Trên EC2 Staging qua Session Manager

```bash
date -Iseconds
cat /etc/os-release
systemctl is-active codedeploy-agent
command -v python3
command -v curl
id ec2-user
```

Agent phải trả `active`. Nếu thiếu Python/curl, cài trên Amazon Linux 2023 bằng `sudo dnf install -y python3 curl-minimal`, rồi kiểm tra lại; không ép thay gói nếu dnf báo xung đột với curl đã có. Nếu agent lỗi, xử lý theo [guide Tuần 1](Tuan-1.md#cài-agent-trên-từng-ec2). EC2 cần đường HTTPS ra S3/CodeDeploy và kết nối SSM như baseline. Giữ security group không có inbound; kiểm tra web bằng `localhost` qua SSM, chưa cần mở cổng `8080` ra Internet.

## 3. Chuẩn bị source trong CodeCommit

### Clone repository trong CloudShell

Dùng thư mục clone riêng cho CodeCommit để không nhầm với repo GitHub lưu bài nộp. Nếu đã có clone thì vào đúng thư mục, kiểm tra `git remote -v`, trạng thái sạch và cập nhật `main`; không clone đè hoặc force-push.

```bash
git -c credential.helper='!aws codecommit credential-helper $@' \
  -c credential.UseHttpPath=true clone \
  "https://git-codecommit.${LAB_REGION}.amazonaws.com/v1/repos/${REPOSITORY}" \
  week2-codecommit
cd week2-codecommit
git config credential.helper '!aws codecommit credential-helper $@'
git config credential.UseHttpPath true
git switch main
git pull --ff-only origin main
git status --short
```

Kiểm tra `git var GIT_AUTHOR_IDENT`. Nếu thiếu danh tính Git, cấu hình tên Nguyễn Quang Vinh và email Git do bạn lựa chọn cho repo này; không dùng địa chỉ mẫu của người khác. Không đưa email vào ảnh bằng chứng.

Source dưới đây là mẫu tối thiểu để bạn tạo trong clone CodeCommit, kiểm tra và commit khi thực hành. Trước khi dùng `cat >`, kiểm tra các đường dẫn để không ghi đè source bạn đã tự viết. Mẫu sử dụng thư viện chuẩn Python, không cần pip hoặc tải dependency trong hook.

```text
app/
  server.py
  config.json
scripts/
  predeploy-test.sh
  prepare.sh
  install.sh
  start.sh
  validate.sh
systemd/
  cc-r2-demo.service
tests/
  test_app.py
appspec.yml
.gitattributes
README.md
```

### App demo và kiểm tra hành vi HTTP

Trong CloudShell, tại gốc clone:

```bash
mkdir -p app scripts systemd tests
cat > app/config.json <<'JSON'
{"version": "week2-good-1", "preinstall_fail": false, "healthy": true}
JSON
cat > app/server.py <<'PY'
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def load_config():
    return json.loads(Path(__file__).with_name("config.json").read_text(encoding="utf-8"))


def make_server(config, host="127.0.0.1", port=0):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                code, body = 200, {"version": config["version"]}
            elif self.path == "/health":
                code = 200 if config["healthy"] else 503
                body = {"status": "ok" if code == 200 else "error", "version": config["version"]}
            else:
                code, body = 404, {"error": "not found"}
            payload = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    with make_server(load_config(), host="0.0.0.0", port=8080) as server:
        server.serve_forever()
PY
cat > tests/test_app.py <<'PY'
import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from server import make_server


class AppTests(unittest.TestCase):
    def request(self, path, healthy=True):
        config = {"version": "unit-test", "healthy": healthy}
        with make_server(config) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}{path}"
                try:
                    response = urlopen(url, timeout=3)
                except HTTPError as error:
                    response = error
                with response:
                    return response.status, json.load(response)
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def test_version(self):
        code, body = self.request("/")
        self.assertEqual(code, 200)
        self.assertEqual(body["version"], "unit-test")

    def test_healthy(self):
        code, body = self.request("/health")
        self.assertEqual((code, body["status"]), (200, "ok"))

    def test_unhealthy_is_503(self):
        code, body = self.request("/health", healthy=False)
        self.assertEqual((code, body["status"]), (503, "error"))

    def test_unknown_path(self):
        code, _ = self.request("/missing")
        self.assertEqual(code, 404)
PY
```

### Hook kiểm tra trước khi thay file

Hook xác định revision mới theo vị trí script trong bundle, kiểm tra cấu hình/cú pháp và chạy test HTTP trên cổng tạm. Không kiểm tra nhầm source đang cài trong `/opt`. Cờ `preinstall_fail` dùng để minh họa gate; lỗi trả exit code `42` kèm log.

```bash
cat > scripts/predeploy-test.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[predeploy] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
echo "[predeploy] deployment=${DEPLOYMENT_ID:-local} group=${DEPLOYMENT_GROUP_NAME:-local}"
command -v python3
command -v curl
python3 - <<'PY'
import json
import os
from pathlib import Path

for name in ("app/server.py", "app/config.json", "tests/test_app.py", "systemd/cc-r2-demo.service"):
    if not Path(name).is_file():
        raise SystemExit(f"[predeploy] missing file: {name}")
config = json.loads(Path("app/config.json").read_text(encoding="utf-8"))
if not isinstance(config.get("version"), str) or not config["version"].strip():
    raise SystemExit("[predeploy] version must be a non-empty string")
for key in ("preinstall_fail", "healthy"):
    if type(config.get(key)) is not bool:
        raise SystemExit(f"[predeploy] {key} must be boolean")
if (config["preinstall_fail"] or not config["healthy"]) and os.environ.get("DEPLOYMENT_GROUP_NAME", "local") not in ("local", "staging"):
    raise SystemExit("[predeploy] failure demo is allowed only on staging")
for name in ("app/server.py", "tests/test_app.py"):
    compile(Path(name).read_text(encoding="utf-8"), name, "exec")
print(f"[predeploy] config valid version={config['version']}")
PY
python3 -B -m unittest discover -s tests -v
python3 - <<'PY'
import json
from pathlib import Path

if json.loads(Path("app/config.json").read_text(encoding="utf-8"))["preinstall_fail"]:
    raise SystemExit(42)
PY
echo "[predeploy] PASS"
SH
cat > scripts/prepare.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[prepare] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
echo "[prepare] gate passed; stop only cc-r2-demo"
if systemctl cat cc-r2-demo.service >/dev/null 2>&1; then
  systemctl stop cc-r2-demo.service
fi
SH
```

Đặt cả hai script trong `BeforeInstall`, **gate chạy trước `prepare.sh`**. Không khai báo `ApplicationStop` trong mẫu này để app tốt tiếp tục chạy khi gate thất bại. Sau khi gate đạt, `prepare.sh` mới dừng app để CodeDeploy thay file. Triển khai in-place có khoảng gián đoạn từ lúc dừng đến lúc khởi động lại. [Thứ tự lifecycle hooks EC2](https://docs.aws.amazon.com/codedeploy/latest/userguide/reference-appspec-file-structure-hooks.html)

### Service và các hook sau cài đặt

App chạy bằng tài khoản Linux `ec2-user` đã có; chỉ hook quản lý service chạy bằng root. Hook không sửa firewall, IAM, user data hay xóa dữ liệu ngoài thư mục ứng dụng.

```bash
cat > systemd/cc-r2-demo.service <<'UNIT'
[Unit]
Description=CloudComputing R2 demo
After=network.target

[Service]
User=ec2-user
Group=ec2-user
WorkingDirectory=/opt/cc-r2-demo
ExecStart=/usr/bin/python3 -B /opt/cc-r2-demo/server.py
Restart=on-failure
RestartSec=2
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
cat > scripts/install.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[install] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
echo "[install] configure cc-r2-demo.service"
install -m 0644 "$ROOT/systemd/cc-r2-demo.service" /etc/systemd/system/cc-r2-demo.service
systemctl daemon-reload
SH
cat > scripts/start.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[start] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
echo "[start] restart cc-r2-demo"
systemctl enable cc-r2-demo.service
systemctl restart cc-r2-demo.service
systemctl is-active --quiet cc-r2-demo.service
SH
cat > scripts/validate.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
trap 'rc=$?; echo "[validate] FAIL line=$LINENO exit=$rc" >&2; exit "$rc"' ERR
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
expected="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$ROOT/app/config.json")"
echo "[validate] expected version=$expected"
for attempt in {1..15}; do
  if response="$(curl -fsS --max-time 2 http://127.0.0.1:8080/health)"; then
    if python3 -c 'import json,sys; d=json.loads(sys.argv[2]); sys.exit(0 if d.get("status")=="ok" and d.get("version")==sys.argv[1] else 1)' "$expected" "$response"; then
      printf '[validate] PASS %s\n' "$response"
      exit 0
    fi
  fi
  echo "[validate] attempt=$attempt health/version not ready"
  sleep 2
done
echo "[validate] FAIL health/version mismatch exit=1" >&2
exit 1
SH
chmod +x scripts/*.sh
```

### AppSpec ở gốc revision

```bash
cat > appspec.yml <<'YAML'
version: 0.0
os: linux
files:
  - source: app/
    destination: /opt/cc-r2-demo
permissions:
  - object: /opt/cc-r2-demo
    pattern: "**"
    owner: root
    group: root
    mode: "755"
    type:
      - directory
  - object: /opt/cc-r2-demo
    pattern: "**"
    owner: root
    group: root
    mode: "644"
    type:
      - file
hooks:
  BeforeInstall:
    - location: scripts/predeploy-test.sh
      timeout: 120
      runas: root
    - location: scripts/prepare.sh
      timeout: 60
      runas: root
  AfterInstall:
    - location: scripts/install.sh
      timeout: 60
      runas: root
  ApplicationStart:
    - location: scripts/start.sh
      timeout: 60
      runas: root
  ValidateService:
    - location: scripts/validate.sh
      timeout: 90
      runas: root
YAML
```

Chỉ nội dung `app/` được copy vào `/opt/cc-r2-demo`; tests, hooks và unit file được đọc từ bundle. Quyền thư mục cho phép `ec2-user` đi vào, quyền file cho phép đọc nhưng không sửa source do root sở hữu. Không dùng `chmod -R 777` hoặc copy toàn bộ repo lên thư mục ứng dụng. [AppSpec files](https://docs.aws.amazon.com/codedeploy/latest/userguide/reference-appspec-file-structure-files.html) · [AppSpec permissions](https://docs.aws.amazon.com/codedeploy/latest/userguide/reference-appspec-file-structure-permissions.html)

## 4. Kiểm tra cục bộ và tạo commit tốt đầu tiên

Trong clone CodeCommit, thêm quy tắc `*.sh text eol=lf` vào `.gitattributes` nếu chưa có. Bổ sung `.gitignore` cho `__pycache__/` và `*.pyc` nếu cần. Cập nhật README đã có với: yêu cầu Python 3, lệnh `python3 -B app/server.py`, cổng `8080`, `/`, `/health`, cách chạy gate/test, vị trí cài `/opt/cc-r2-demo`, service `cc-r2-demo` và cách rollback theo guide này.

```bash
for hook in scripts/*.sh; do bash -n "$hook"; done
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
bash scripts/predeploy-test.sh
git diff --check
git add app scripts systemd tests appspec.yml README.md .gitattributes
git update-index --chmod=+x scripts/*.sh
git diff --cached --stat
git diff --cached
```

Nếu đã sửa `.gitignore`, thêm riêng file đó vào staging. Xác nhận không có secret hoặc file tạm, rồi commit và push:

```bash
git commit -m "Add week 2 demo app and CodeDeploy lifecycle gates"
git push origin main
git rev-parse HEAD
git ls-files --stage scripts/
aws codecommit get-branch --repository-name "$REPOSITORY" --branch-name main \
  --query branch.commitId --output text
```

Điều kiện đạt: test/gate trả `0`, hooks có mode Git `100755`, SHA của HEAD khớp CodeCommit `main`. Không chạy `prepare.sh`, `install.sh`, `start.sh` trên CloudShell vì chúng quản lý systemd của EC2. Cờ `healthy=false` sẽ được dùng ở mục 9: test vẫn kiểm tra hợp đồng HTTP, còn health của revision cài thật được kiểm tra tại `ValidateService`.

## 5. Tạo CodeDeploy application và ba deployment group

1. Mở **CodeDeploy → Applications → Create application**, tên `cloudcomputing-r2-demo`, compute platform **EC2/On-premises**. Gắn `Project=CloudComputing-R2`, `Owner=NguyenQuangVinh` nơi hỗ trợ tag. Nếu application đã có, đọc lại cấu hình thay vì tạo trùng.
2. Tạo deployment group `staging`, chọn **LabRole có sẵn**, deployment type **In-place**, environment **Amazon EC2 instances**. Nếu Console đề nghị tạo service role mới, chọn lại role có sẵn; nếu lỗi PassRole/assume role, dừng phần này và lưu lỗi.
3. Tạo **hai tag group riêng**: group thứ nhất `Project=CloudComputing-R2`, group thứ hai `Env=staging`. Đối chiếu số máy khớp là **1**, đúng `i-011eacd0817586d31`. Hai tag trong cùng một group có thể chọn theo OR, gây nhắm nhầm Canary/Production. [Cách kết hợp tag group của CodeDeploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/instances-tagging.html)
4. Chọn deployment configuration `CodeDeployDefault.OneAtATime`. Chưa bật load balancing/Auto Scaling cho bài thử Staging này. Bật **automatic rollback khi deployment thất bại** (`DEPLOYMENT_FAILURE`).
5. Tạo tương tự `canary` và `production` với `Project` và `Env` ở hai group riêng. Đối chiếu mỗi group khớp đúng **2 máy** theo baseline. Giữ các máy này dừng, chưa tạo deployment và chưa nối pipeline đến hai group này trong Tuần 2.
6. Đọc lại cấu hình Staging trong CloudShell và lưu bản kiểm tra:

```bash
aws deploy get-deployment-group --application-name "$APPLICATION" \
  --deployment-group-name staging \
  --query 'deploymentGroupInfo.{Name:deploymentGroupName,Role:serviceRoleArn,Tags:ec2TagSet,Style:deploymentStyle,Config:deploymentConfigName,Rollback:autoRollbackConfiguration}' \
  --output json | tee "$SESSION_DIR/staging-group.json"
aws ec2 describe-instances \
  --filters Name=tag:Project,Values=CloudComputing-R2 Name=tag:Env,Values=staging \
  --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name}'
```

Không bỏ qua việc đối chiếu instance khi selector được sửa. Nếu chọn sai máy, sửa selector và kiểm tra lại trước khi deploy.

## 6. Đóng gói đúng commit và deploy lên Staging

### Tự động triển khai sau một lần push trong Learner Lab

Dùng [watch-staging.py](../learner/watch-staging.py) trên CloudShell khi chỉ triển khai lên Staging. Chạy một tiến trình theo dõi trong một phiên Lab, với nhánh `main` chỉ nhận mã đã rà soát. Các hook trong ZIP chạy quyền root trên EC2. Khi đóng gói, dùng clone CodeCommit với các hook có quyền `100755`. Bản GitHub trên Windows lưu hook ở mode `100644`, nên phải kiểm tra quyền theo mục 4 nếu dùng bản đó để tạo revision mới. Đối chiếu các tag, trạng thái agent và quyền truy cập ở mục 2 và 5 trước khi chạy.

1. Mở hai terminal CloudShell tại `us-east-1`. Dùng bản clone **CodeCommit** có script, Git, AWS CLI và Python 3 với `boto3`. Chạy lệnh dưới đây ở terminal thứ nhất. Đợi dòng `waiting` và kiểm tra SHA ban đầu.

   ```bash
   AWS_DEFAULT_REGION=us-east-1 python3 -B learner/watch-staging.py
   ```

2. Ở terminal thứ hai, kiểm tra `git remote get-url origin` trỏ đến CodeCommit `cloudcomputing-r2-demo`. Tạo một commit đã kiểm thử trên `main` rồi chạy `git push origin main`. Không gọi thêm `publish_staging` và không chạy song song với một trigger khác.
3. Script đọc SHA mới nhất trên `main` mỗi 5 giây, tối đa 10 phút. Khi thấy thay đổi, nó kiểm tra account, tag, nhóm, trạng thái rollback, EC2 đích và bucket. Nó tải đúng commit vào kho Git tạm, đóng gói ZIP và gọi CodeDeploy một lần. Nếu SHA đổi lúc tải hoặc trước khi deploy, script dừng. Các sự kiện `detected`, `uploaded` và `created` cho biết commit, key S3, SHA-256 và deployment ID.
4. Chờ `succeeded` rồi kiểm tra `/health` theo mục 7. Nếu deployment thất bại, `boto3` báo `WaiterError` và script thoát khác 0. Tra `rollbackInfo.rollbackDeploymentId` và kiểm tra cả deployment khôi phục lẫn phiên bản trên máy trước khi push tiếp.

Script chỉ theo dõi **một lần thay đổi** rồi kết thúc. Khởi chạy lại trước lần thử kế tiếp. Nhiều push trong một chu kỳ có thể gộp vào SHA mới nhất. Script không chạy liên tục khi đóng phiên, không tạo IAM role và không gọi Canary hoặc Production.

### Triển khai thủ công để kiểm thử từng bước

Chỉ dùng cách này khi không bật tiến trình theo dõi hoặc pipeline. Source CodeCommit không phải loại revision trực tiếp của CodeDeploy EC2: lấy đúng commit từ CodeCommit, đóng gói ZIP, đưa lên S3 rồi triển khai revision S3. `appspec.yml` phải nằm ngay gốc ZIP, không bị bọc trong thư mục `week2-codecommit/`. [Cấu trúc revision](https://docs.aws.amazon.com/codedeploy/latest/userguide/application-revisions-plan.html) · [AWS CLI create-deployment](https://docs.aws.amazon.com/cli/latest/reference/deploy/create-deployment.html)

Định nghĩa hàm sau một lần trong CloudShell tại gốc clone. Hàm yêu cầu cây Git sạch và HEAD đúng CodeCommit `main`; `git archive` chỉ lấy nội dung đã commit. Mỗi lần tạo key mới chứa SHA và thời điểm; giữ artifact tốt để rollback, không ghi đè hoặc xóa nó giữa buổi thử.

```bash
publish_staging() {
  if [ -n "$(git status --porcelain)" ]; then
    echo "Git chưa sạch: kiểm tra và commit thay đổi trước" >&2
    return 1
  fi
  SOURCE_SHA="$(git rev-parse HEAD)"
  local remote_sha zip_path
  remote_sha="$(aws codecommit get-branch --repository-name "$REPOSITORY" \
    --branch-name main --query branch.commitId --output text)"
  if [ "$SOURCE_SHA" != "$remote_sha" ]; then
    echo "HEAD chưa khớp CodeCommit main" >&2
    return 1
  fi
  zip_path="$SESSION_DIR/${SOURCE_SHA}.zip"
  git archive --format=zip --output="$zip_path" "$SOURCE_SHA" \
    app scripts systemd tests appspec.yml README.md .gitattributes
  unzip -Z1 "$zip_path"
  ARTIFACT_KEY="revisions/${SOURCE_SHA}/$(date -u +%Y%m%dT%H%M%S%N).zip"
  aws s3 cp "$zip_path" "s3://${ARTIFACT_BUCKET}/${ARTIFACT_KEY}" --sse AES256
  DEPLOY_ID="$(aws deploy create-deployment --application-name "$APPLICATION" \
    --deployment-group-name staging \
    --s3-location "bucket=$ARTIFACT_BUCKET,key=$ARTIFACT_KEY,bundleType=zip" \
    --description "week2 source=$SOURCE_SHA" \
    --query deploymentId --output text)"
  {
    date -Iseconds
    aws sts get-caller-identity --query Account --output text
    printf 'Region=%s\nCommit=%s\nS3=%s/%s\nDeployment=%s\n' \
      "$LAB_REGION" "$SOURCE_SHA" "$ARTIFACT_BUCKET" "$ARTIFACT_KEY" "$DEPLOY_ID"
    sha256sum "$zip_path"
  } | tee "$SESSION_DIR/${DEPLOY_ID}-source.txt"
  aws s3api head-object --bucket "$ARTIFACT_BUCKET" --key "$ARTIFACT_KEY" \
    --query '{ETag:ETag,VersionId:VersionId,Size:ContentLength,SSE:ServerSideEncryption}' \
    --output json > "$SESSION_DIR/${DEPLOY_ID}-artifact.json"
}
```

Trước **mỗi** lần gọi hàm, xác nhận group vẫn chỉ chọn Staging, agent active, artifact bucket cùng region và phiên Lab còn đủ thời gian để hoàn tất cả deploy lẫn rollback. Không để hai deployment/pipeline execution chạy chồng nhau trong lúc thu bằng chứng.

## 7. Tình huống A — Deploy thành công

Với commit `week2-good-1` ở mục 4, trong CloudShell:

```bash
publish_staging
GOOD_SHA="$SOURCE_SHA"
GOOD_DEPLOY_ID="$DEPLOY_ID"
GOOD_ARTIFACT_KEY="$ARTIFACT_KEY"
aws deploy wait deployment-successful --deployment-id "$GOOD_DEPLOY_ID"
```

Nếu waiter hết thời gian hoặc trả lỗi, đọc trạng thái deployment trên Console; chưa ghi thành công. Chỉ tiếp tục gây lỗi sau khi deployment A thật sự `Succeeded`.

### Lưu trạng thái và log cho mỗi deployment

Định nghĩa hàm thu thông tin trong CloudShell; gọi sau khi deployment đã về trạng thái cuối:

```bash
collect_deployment() {
  local deployment_id="$1"
  aws deploy get-deployment --deployment-id "$deployment_id" \
    --query 'deploymentInfo.{ID:deploymentId,Group:deploymentGroupName,Status:status,Created:createTime,Completed:completeTime,Description:description,Revision:revision,Error:errorInformation,Rollback:rollbackInfo}' \
    --output json | tee "$SESSION_DIR/${deployment_id}-deployment.json"
  aws deploy list-deployment-instances --deployment-id "$deployment_id" \
    --output json > "$SESSION_DIR/${deployment_id}-instances.json"
  aws deploy get-deployment-instance --deployment-id "$deployment_id" \
    --instance-id "$STAGING_INSTANCE" --output json \
    > "$SESSION_DIR/${deployment_id}-hooks.json"
}
collect_deployment "$GOOD_DEPLOY_ID"
```

Trên EC2 Staging:

```bash
date -Iseconds
systemctl is-active cc-r2-demo.service
curl -i --max-time 5 http://127.0.0.1:8080/
curl -i --max-time 5 http://127.0.0.1:8080/health
```

Điều kiện đạt: CodeDeploy `Succeeded`, `/` trả version `week2-good-1`, `/health` HTTP `200`, status `ok`, cùng version. Lưu log của BeforeInstall, AfterInstall, ApplicationStart và ValidateService từ **Deployment → Instance → lifecycle event → View logs**. JSON hook có thể chỉ chứa phần cuối log; lưu thêm `scripts.log` trên EC2 nếu cần đầy đủ.

Trên EC2, thay `d-THAY_ID_THAT` bằng deployment ID đang đối chiếu:

```bash
DEPLOYMENT_TO_READ=d-THAY_ID_THAT
sudo find /opt/codedeploy-agent/deployment-root -type f \
  -path "*/${DEPLOYMENT_TO_READ}/logs/scripts.log" -exec cat {} \;
```

Đối chiếu ID trước khi sao chép log; không lấy log của deployment khác để chứng minh. [Chi tiết deployment](https://docs.aws.amazon.com/cli/latest/reference/deploy/get-deployment.html) · [Lifecycle events theo instance](https://docs.aws.amazon.com/cli/latest/reference/deploy/get-deployment-instance.html)

## 8. Tình huống B — Gate lỗi trước cài đặt

Chỉ làm trên Staging sau khi A đã thành công. Trong clone CodeCommit trên CloudShell, sửa cấu hình để tạo **commit mới**:

```bash
python3 - <<'PY'
import json
from pathlib import Path
path = Path("app/config.json")
config = json.loads(path.read_text(encoding="utf-8"))
config.update(version="week2-preinstall-fail", preinstall_fail=True, healthy=True)
path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
PY
if bash scripts/predeploy-test.sh; then
  echo "Sai kỳ vọng: gate phải fail; dừng để kiểm tra"
  exit 1
else
  rc=$?
  printf 'Gate local exit=%s; kỳ vọng 42\n' "$rc"
  test "$rc" -eq 42
fi
git add app/config.json
git commit -m "Demo staging pre-install rejection"
git push origin main
publish_staging
PREINSTALL_SHA="$SOURCE_SHA"
PREINSTALL_DEPLOY_ID="$DEPLOY_ID"
```

Theo dõi deployment trên Console đến trạng thái cuối rồi chạy:

```bash
collect_deployment "$PREINSTALL_DEPLOY_ID"
```

Điều kiện đạt: deployment `Failed`, `BeforeInstall` có `[predeploy] FAIL` và exit `42`; hook `prepare.sh` cùng các bước cài/chạy revision lỗi không được thực thi. Bản mới không được copy vào `/opt/cc-r2-demo`. Automatic rollback có thể tạo thêm một deployment do group đang bật rollback; chờ deployment đó kết thúc trước khi thao tác tiếp và lưu ID nếu có.

Qua SSM, đọc `/opt/cc-r2-demo/config.json`, gọi `/` và `/health`; đối chiếu vẫn là version tốt. Mẫu không có ApplicationStop nên gate chưa đạt sẽ chưa chủ động dừng dịch vụ tốt. Lưu thời gian đọc; nếu đã có rollback chạy, ghi rõ bằng chứng này được thu sau phục hồi. Kiểm tra lịch sử group Canary/Production không có deployment từ lần thử này.

### Revert và tái lập baseline tốt

Sau khi tất cả deployment B/rollback B đã kết thúc, trong CloudShell:

```bash
git revert --no-edit "$PREINSTALL_SHA"
bash scripts/predeploy-test.sh
git push origin main
publish_staging
GOOD_SHA="$SOURCE_SHA"
GOOD_DEPLOY_ID="$DEPLOY_ID"
GOOD_ARTIFACT_KEY="$ARTIFACT_KEY"
aws deploy wait deployment-successful --deployment-id "$GOOD_DEPLOY_ID"
collect_deployment "$GOOD_DEPLOY_ID"
```

Kiểm tra lại `/health` và version tốt qua SSM. Đây là baseline tốt ngay trước thử rollback; ghi lại SHA, key S3 và deployment ID mới. Không sửa test để bỏ qua lỗi; dùng commit revert/fix mô tả rõ nội dung.

## 9. Tình huống C — Lỗi sau cài đặt và automatic rollback

Từ baseline tốt vừa kiểm tra, giữ `preinstall_fail=false`, đặt `healthy=false` để app thật trả `/health` HTTP `503`. Gate vẫn kiểm tra cú pháp/cấu trúc và test hợp đồng HTTP; `ValidateService` phải bắt được health lỗi sau khi revision đã cài/chạy.

```bash
python3 - <<'PY'
import json
from pathlib import Path
path = Path("app/config.json")
config = json.loads(path.read_text(encoding="utf-8"))
config.update(version="week2-health-fail", preinstall_fail=False, healthy=False)
path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
PY
bash scripts/predeploy-test.sh
git add app/config.json
git commit -m "Demo staging unhealthy revision for automatic rollback"
git push origin main
publish_staging
FAILED_SHA="$SOURCE_SHA"
FAILED_DEPLOY_ID="$DEPLOY_ID"
```

Quan sát Console đến khi deployment lỗi `Failed`; lưu log ValidateService có HTTP `503`, các lần retry và exit `1`. Không tạo deployment thủ công trong lúc automatic rollback đang chạy. Trong CloudShell:

```bash
collect_deployment "$FAILED_DEPLOY_ID"
aws deploy get-deployment --deployment-id "$FAILED_DEPLOY_ID" \
  --query deploymentInfo.rollbackInfo --output json
```

Đợi trường `rollbackDeploymentId` có ID thật rồi lấy ID. Nếu chưa có, đọc lại trạng thái sau; không dùng chuỗi `None` làm deployment ID.

```bash
ROLLBACK_DEPLOY_ID="$(aws deploy get-deployment --deployment-id "$FAILED_DEPLOY_ID" \
  --query deploymentInfo.rollbackInfo.rollbackDeploymentId --output text)"
test -n "$ROLLBACK_DEPLOY_ID" && test "$ROLLBACK_DEPLOY_ID" != None
aws deploy wait deployment-successful --deployment-id "$ROLLBACK_DEPLOY_ID"
collect_deployment "$ROLLBACK_DEPLOY_ID"
```

CodeDeploy rollback bằng cách triển khai lại revision tốt thành **deployment mới có ID mới**. Đối chiếu `Revision.s3Location` của rollback với bucket/key/version của `$GOOD_DEPLOY_ID`, rồi kiểm tra trên EC2:

```bash
date -Iseconds
systemctl is-active cc-r2-demo.service
cat /opt/cc-r2-demo/config.json
curl -i --max-time 5 http://127.0.0.1:8080/
curl -i --max-time 5 http://127.0.0.1:8080/health
```

Chỉ ghi **automatic rollback thành công** khi có đủ: deployment gây lỗi `Failed` ở ValidateService, liên kết rollback ID, rollback `Succeeded`, revision đúng bản tốt và HTTP `200`/version tốt đã trở lại. Nếu phải tự tạo deployment phục hồi, ghi **phục hồi thủ công** và giữ nguyên trạng thái thử automatic rollback chưa đạt. [Cơ chế rollback và giới hạn hoàn tác tác động của hooks](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments-rollback-and-redeploy.html)

Sau khi lưu đủ bằng chứng và automatic rollback kết thúc, khôi phục source `main` để lần push sau không phát hành lại cấu hình lỗi:

```bash
git revert --no-edit "$FAILED_SHA"
bash scripts/predeploy-test.sh
git push origin main
```

Nếu đang dùng pipeline, push revert sẽ tạo execution mới; chờ và lưu trạng thái thật của execution đó. Nếu deploy trực tiếp, source đã sửa chưa đồng nghĩa có deployment mới; ghi rõ app đang phục vụ artifact được automatic rollback phục hồi.

## 10. Nhánh có điều kiện — Nối CodePipeline khi đã được phép

Chỉ làm khi có xác nhận GVHD và quyền thực tế cho phép dùng role Lab có sẵn. Nếu còn giữ baseline quyền Tuần 1 thì mục này **chưa thực hiện**. Không làm theo bước tạo role trong tài liệu AWS vì quy định Lab cấm tạo/sửa IAM.

1. Tạo pipeline cùng `us-east-1`, tên ví dụ `cloudcomputing-r2-staging`; chọn **Existing service role → LabRole** khi dịch vụ được phép assume role. Chọn bucket artifact riêng tư cùng region, giữ SSE-S3 và tag `Project`/`Owner` nơi hỗ trợ.
2. Source provider **AWS CodeCommit**, repository `cloudcomputing-r2-demo`, branch `main`, output artifact dạng **CodePipeline default ZIP**. Source có `appspec.yml` ở gốc; không chọn “Full clone” cho luồng deploy thẳng không có build stage.
3. Bỏ qua Build stage cho mẫu Python dùng thư viện chuẩn. Deploy provider **AWS CodeDeploy**, application `cloudcomputing-r2-demo`, group **staging**, input đúng artifact của Source. Chỉ có Source → Deploy Staging trong Tuần 2.
4. Đặt chế độ execution **QUEUED** nếu được hỗ trợ để các thử nghiệm không chạy chồng nhau. Kiểm tra không có execution cũ đang chạy trước mỗi lần thử.
5. Xác minh cơ chế phát hiện commit. Console có thể tạo EventBridge rule và yêu cầu role bổ sung; nếu đòi tạo role mới hoặc bị chặn, dừng bước đó và báo GVHD. Nếu cấu hình polling được phép, dùng `PollForSourceChanges=true`, không để EventBridge và polling đồng thời gây hai execution cho một push. Không dùng “Release change” thủ công làm bằng chứng tự động push → deploy.
6. Execution khởi tạo lúc tạo pipeline chỉ là bootstrap. Để chứng minh tự động hóa ở tình huống A, tạo một commit mới có thay đổi thật, ví dụ bổ sung README mô tả đường deploy qua pipeline, rồi push và xác nhận execution tự xuất hiện; giữ version app `week2-good-1`. Tiếp tục các thay đổi/commit/push B, revert tốt, C ở mục 8–9 nhưng **thay mỗi lệnh `publish_staging` bằng khối lấy thông tin deployment bên dưới**. Lấy ID từ action Deploy của đúng execution, đối chiếu Source commit với HEAD rồi mới gán biến. Lưu execution ID, Source commit ID và artifact thật; các dòng gán `GOOD_*`, `PREINSTALL_*`, `FAILED_*` sau đó dùng giá trị này.
7. Đợi deployment và mọi rollback của từng lần thử hoàn tất trước khi push tiếp. Đối chiếu Source commit → execution → artifact → deployment; rollback dùng artifact tốt trước đó. Không đóng gói/upload revision riêng để thay cho artifact pipeline rồi ghi rằng đã kiểm thử pipeline.

Khối thay thế `publish_staging` khi dùng pipeline; chỉ chạy sau khi action Deploy đã tạo deployment ID:

```bash
read -r -p "Deployment ID từ action Deploy của execution vừa đối chiếu: " DEPLOY_ID
SOURCE_SHA="$(git rev-parse HEAD)"
ARTIFACT_KEY="$(aws deploy get-deployment --deployment-id "$DEPLOY_ID" \
  --query deploymentInfo.revision.s3Location.key --output text)"
aws deploy get-deployment --deployment-id "$DEPLOY_ID" \
  --query 'deploymentInfo.{ID:deploymentId,Application:applicationName,Group:deploymentGroupName,Revision:revision}'
```

Xác nhận application/group đúng Staging và Source commit của execution khớp `$SOURCE_SHA`; không tiếp tục nếu ID thuộc execution khác. Với pipeline đã hoạt động, không chạy thêm `publish_staging` cho cùng commit.

Điều kiện đạt: một commit mới thực sự tự tạo execution, deploy Staging đúng source; khi gate/health lỗi, action Deploy thất bại và không có action Canary/Production. Nếu service role hoặc trigger bị chặn, lưu lỗi, trạng thái pipeline còn thiếu và phương án đã trao đổi với GVHD; tiếp tục phần deploy trực tiếp được phép, không ghi đã tự động hóa. [CodeCommit source action và phát hiện thay đổi](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html)

## 11. Lưu bằng chứng, worklog và kết thúc buổi

### Đối chiếu các lần triển khai trên Staging

| Tình huống | Source commit | Cách kích hoạt | Deployment ID | Hook/trạng thái | Bằng chứng app |
|---|---|---|---|---|---|
| A · Thành công | `42cdc4b5f90c` | Deploy trực tiếp | `d-ZY14GVSDN` | `Succeeded` | HTTP 200, `week2-good-1` |
| B · Pre-install lỗi | `383353f0f01b` | Deploy trực tiếp | `d-WGNF3WSDN` | `BeforeInstall` exit 42, `Failed` | `Install` bị bỏ qua |
| Rollback của B | `42cdc4b5f90c` | CodeDeploy tự tạo | `d-4H2K0ZSDN` | `Succeeded` | HTTP 200, `week2-good-1` |
| Bản tốt trước C | `0bc620b26255` | Deploy trực tiếp | `d-R07PELSDN` | `Succeeded` | HTTP 200, `week2-good-1` |
| C · Lỗi sau cài đặt | `9c4094c88943` | Deploy trực tiếp | `d-Z0UPU9GEN` | `Failed` tại `ValidateService`, exit 1 | HTTP 503, `week2-health-fail` |
| Rollback của C | `0bc620b26255` | CodeDeploy tự tạo | `d-10C3WCGEN` | `Succeeded` | HTTP 200, `week2-good-1` |
| D · Sai đường dẫn health | `10a315f327d4` | Script theo dõi `main` | `d-MNQ83P4FN` | 2 test lỗi, `BeforeInstall` exit 1 | `Install` bị bỏ qua |
| Rollback của D | `0bc620b26255` | CodeDeploy tự tạo | `d-89VGTN4FN` | `Succeeded` | HTTP 200, `week2-good-1` |
| E · Sửa đường dẫn health | `7a766fe6bb9f` | Script theo dõi `main` | `d-HE7KAR4FN` | 4 test đạt, `Succeeded` | HTTP 200, `week2-good-2` |

Dùng [bảng kết quả](../docs/bang-chung/tuan-2/ket-qua.md) để đối chiếu commit, ZIP trên S3 và mã deployment. Khi kiểm tra rollback, so sánh đường dẫn ZIP của lần khôi phục với bản tốt gần nhất.

Ảnh cần thấy **Account ID, `us-east-1`, thời gian** cùng trạng thái liên quan; có thể dùng Console và terminal hiển thị `date -Iseconds`, `aws sts get-caller-identity --query Account --output text`. Ghi rõ timezone, đối chiếu worklog theo UTC+7. Loại access key, session token, khóa `.pem`, mật khẩu, email/SNS URL khỏi log/ảnh/Git. Không chụp trang AWS Details chứa credential.

Ghi công việc, thời gian thực tế, commit và minh chứng vào [worklog Tuần 2](../work/Tuan-2.md#worklog-tuần-2). Lưu [tệp Draw.io](../docs/bang-chung/tuan-2/staging-tuan-2.drawio) và [sơ đồ PNG](../docs/bang-chung/tuan-2/staging-tuan-2.png).

Trước khi kết thúc buổi, bảo đảm deploy/rollback đã kết thúc, source `main` đã được revert về cấu hình tốt, lưu log và tắt nguồn kích hoạt pipeline nếu đang tạm dừng demo. Không xóa artifact tốt còn cần cho rollback. Đối chiếu ID/tag rồi dừng Staging trong CloudShell:

```bash
aws ec2 stop-instances --instance-ids "$STAGING_INSTANCE"
aws ec2 wait instance-stopped --instance-ids "$STAGING_INSTANCE"
aws ec2 describe-instances --filters Name=tag:Project,Values=CloudComputing-R2 \
  --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name}'
```

Kiểm tra cả 5 máy đều dừng; lưu ảnh/trạng thái cuối buổi. EBS giữ lại vẫn tính phí. Không tạo ALB/NAT cho Tuần 2; dọn tài nguyên thử không cần dùng sau khi xác minh Project/Owner và lưu bằng chứng. Chỉ End Lab sau khi đã sao lưu tài liệu, log và cập nhật worklog.

## 12. Xử lý lỗi thường gặp

| Triệu chứng | Kiểm tra và hành động |
|---|---|
| `AccessDenied`, `iam:PassRole`, service không assume được role | Lưu thao tác/lỗi/thời gian/region/Account ID; dừng phần bị chặn và báo GVHD. Không tạo role hoặc sửa trust/policy. |
| Không tìm thấy instance / nhắm nhầm group | Đối chiếu region, Project và Env ở hai tag group riêng; Staging đúng 1 instance. |
| `DownloadBundle` lỗi | Kiểm tra bucket/key trong deployment, quyền đọc S3 qua LabInstanceProfile, region, đường HTTPS và artifact còn tồn tại. |
| Không tìm được AppSpec | Xem `unzip -Z1` của ZIP đã upload; `appspec.yml` phải ở gốc và đúng tên. |
| Hook `Permission denied` / `bad interpreter` | Kiểm tra LF, shebang, mode `100755` của commit và file thật trong artifact; sửa bằng commit mới. |
| Gate pass nhưng start lỗi | Đọc `sudo journalctl -u cc-r2-demo.service -n 60 --no-pager`, đường `/usr/bin/python3`, tài khoản ec2-user, quyền `/opt/cc-r2-demo` và cổng `8080`. |
| Health trả version cũ | Kiểm tra service đã restart, `ExecStart` đúng thư mục, config đã cài và deployment ID; không bỏ kiểm tra version. |
| Không có automatic rollback | Xác minh rollback bật `DEPLOYMENT_FAILURE`, trước đó đã có deployment tốt, artifact tốt còn đọc được, phiên/agent còn hoạt động; giữ trạng thái chưa đạt nếu thiếu ID phục hồi. |
| Rollback lỗi hoặc dịch vụ vẫn hỏng | Lưu cả hai deployment/log, đọc nguyên nhân; phục hồi thủ công revision tốt chỉ khi được quyền và ghi đúng là thủ công. |
| Một push tạo nhiều execution | Kiểm tra EventBridge/polling trùng, execution cũ; chỉ giữ một cơ chế trigger được phép trước khi thử lại. |

## Checklist hoàn thành Tuần 2

- [x] App có version và `/health`; source, tests, AppSpec, hooks và README đã commit lên CodeCommit.
- [x] Test cục bộ đạt; hooks dùng LF, có executable bit và exit code phản ánh lỗi thật.
- [x] Ba deployment group chọn đúng máy; Staging bật rollback; không thử lỗi trên Canary/Production.
- [x] A có commit mới, deployment `Succeeded`, log hooks và HTTP 200/version tương ứng.
- [x] B có commit lỗi, deployment ID, BeforeInstall exit khác 0 và bằng chứng revision lỗi chưa được cài.
- [x] C có commit lỗi, ID gây lỗi, ID automatic rollback `Succeeded`, revision tốt và health/version phục hồi.
- [x] Có commit revert/fix sau thử lỗi; source `main` đã về cấu hình tốt.
- [x] Kiểm chứng hai push tự tạo deployment qua CloudShell. Có SHA, thời điểm phát hiện và ID riêng cho D và E.
- [ ] Chỉ khi cần dùng CodePipeline, xác nhận phương án service role với GVHD. Chưa trao đổi và chưa chạy CodePipeline.
- [x] Đã lưu ảnh, log AWS và sơ đồ `.drawio`/PNG đúng luồng thực tế trong project.
- [x] Worklog ghi đủ công việc, thời gian và commit từng buổi. Báo cáo tuần có khai báo AI.
- [x] Tài nguyên cuối buổi đã được kiểm tra/dừng; không lộ credential trong bản nộp.
