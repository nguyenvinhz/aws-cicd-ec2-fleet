# AWS CI/CD EC2 Fleet

Dự án thiết kế luồng triển khai cùng một revision từ CodeCommit lên EC2 bằng CodeDeploy in-place tại `us-east-1`. Tuần 1 đã dựng CodeCommit, S3 và 5 EC2, kiểm tra CodeDeploy agent qua SSM và dừng cả 5 EC2 cuối buổi.

## Learner Lab Tuần 1

| Nội dung | Tệp |
|---|---|
| Yêu cầu và worklog | [work/Tuan-1.md](work/Tuan-1.md) |
| Thứ tự dựng nền tảng và kiểm tra trên AWS | [guide/Tuan-1.md](guide/Tuan-1.md) |
| Sơ đồ pipeline, luồng traffic và rollback | [docs/bang-chung/tuan-1/kien-truc.md](docs/bang-chung/tuan-1/kien-truc.md) |
| Danh mục tài nguyên, quyền Lab và dự toán | [docs/bang-chung/tuan-1/baseline-tuan-1.md](docs/bang-chung/tuan-1/baseline-tuan-1.md) |
| Kiểm tra quyền đọc và tài nguyên trong phiên Lab | [learner/kiem-tra-tuan-1.sh](learner/kiem-tra-tuan-1.sh) |
| EC2 User data cài CodeDeploy agent | [learner/ec2-user-data.sh](learner/ec2-user-data.sh) |

## Learner Lab Tuần 2

| Nội dung | Tệp |
|---|---|
| Yêu cầu, tiêu chí bằng chứng và worklog | [work/Tuan-2.md](work/Tuan-2.md) |
| App mẫu, lifecycle hooks, deploy Staging, pre-deploy gate và automatic rollback | [guide/Tuan-2.md](guide/Tuan-2.md) |
| Kết quả Staging ngày 15–16/12, commit CodeCommit, deployment ID và log | [Bằng chứng A, B và C](docs/bang-chung/tuan-2/ket-qua.md) |

Đã kiểm chứng ba tình huống trên Staging. Ngày 15/12, bản tốt chạy thành công và `BeforeInstall` chặn bản lỗi trước khi cài đặt. Ngày 16/12, `ValidateService` nhận HTTP 503 sau cài đặt. CodeDeploy tự khôi phục `week2-good-1` và `/health` trả lại HTTP 200. Các lần triển khai dùng S3 và CodeDeploy trực tiếp trong khi chờ xác nhận quyền CodePipeline với GVHD.

## Chạy ứng dụng

Ứng dụng dùng Python 3 và thư viện chuẩn. Từ thư mục gốc repository:

```bash
python3 -B app/server.py
```

Trong terminal khác:

```bash
curl -i http://127.0.0.1:8080/
curl -i http://127.0.0.1:8080/health
```

Trang `/` trả version; `/health` trả HTTP 200 với `status=ok` khi ứng dụng khỏe. Cấu hình nằm trong `app/config.json`: `version` là phiên bản hiển thị, `healthy=false` tạo HTTP 503 để thử health check, `preinstall_fail=true` tạo lỗi gate trước cài đặt. Chỉ dùng cấu hình demo lỗi trên Staging.

Trên Windows, dùng `python` thay `python3` và `curl.exe` thay `curl`.

## Kiểm tra source và hooks

```bash
python3 -B -m unittest discover -s tests -v
```

Trong Bash trên Linux/CloudShell:

```bash
for hook in scripts/*.sh; do bash -n "$hook"; done
bash scripts/predeploy-test.sh
```

`predeploy-test.sh` kiểm tra source/cấu hình và chạy test trước khi thay file; lỗi demo pre-install trả mã 42. Các hook được khai báo trong `appspec.yml`:

| Lifecycle event | Script | Công việc |
|---|---|---|
| BeforeInstall | `predeploy-test.sh`, rồi `prepare.sh` | Chạy gate, sau đó mới dừng service cũ. |
| AfterInstall | `install.sh` | Cài unit file và nạp lại systemd. |
| ApplicationStart | `start.sh` | Bật và khởi động lại `cc-r2-demo.service`. |
| ValidateService | `validate.sh` | Kiểm tra HTTP 200, status và version của revision mới. |

CodeDeploy copy nội dung `app/` vào `/opt/cc-r2-demo`; service chạy bằng `ec2-user`. Các hook quản lý service chỉ chạy trên EC2 Amazon Linux; không chạy `prepare.sh`, `install.sh`, `start.sh` trên máy phát triển hoặc CloudShell. Cách đóng gói, triển khai và rollback nằm trong [guide Tuần 2](guide/Tuan-2.md).
