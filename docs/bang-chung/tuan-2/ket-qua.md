# Kết quả triển khai Staging ngày 15/12/2026

Đã hoàn thành tình huống A và B trên EC2 `i-011eacd0817586d31` tại `us-east-1`. Cả hai dùng nhánh `main` của CodeCommit `cloudcomputing-r2-demo`, đóng gói ZIP lên S3 rồi triển khai trực tiếp bằng CodeDeploy. CodePipeline còn chờ xác nhận quyền Lab với GVHD.

| Hoàn tất (UTC+7) | Lần triển khai | Commit CodeCommit | Deployment ID | Kết quả |
|---|---|---|---|---|
| 21:40:36 | A · Bản tốt | `42cdc4b5f90c` | `d-ZY14GVSDN` | `Succeeded`. Cả `/` và `/health` trả HTTP 200, version `week2-good-1`. |
| 21:41:01 | B · Thử lỗi trước cài đặt | `383353f0f01b` | `d-WGNF3WSDN` | `Failed` đúng dự kiến. `BeforeInstall` trả 42, `Install` và các bước sau đều `Skipped`. |
| 21:41:10 | Rollback tự động của B | `42cdc4b5f90c` | `d-4H2K0ZSDN` | `Succeeded`. CodeDeploy dùng lại đúng ZIP của A. Sau rollback, `/health` trả HTTP 200 và version ban đầu. |
| 21:42:28 | A2 · Deploy lại sau khi revert B | `0bc620b26255` | `d-R07PELSDN` | `Succeeded`. Cây source của `main` trùng với A. Đây là bản tốt trước tình huống C. |

Trong [log và dữ liệu AWS](staging-2026-12-15.json), `B-log` ghi `[predeploy] FAIL line=31 exit=42`. Không có log chạy `prepare.sh`. Mục `B-deployment` cho thấy bước cài đặt đã bị bỏ qua và liên kết đến `B-rollback-deployment`. Kết quả `B-health` được lấy sau rollback. Tình huống C gây lỗi ở `ValidateService` với HTTP 503 chưa chạy.

## Đối chiếu bằng chứng

- `preflight` và `groups` ghi nhận agent hoạt động, ba nhóm sử dụng `LabRole`, chọn máy theo hai điều kiện `Project` và `Env`, bật rollback khi có `DEPLOYMENT_FAILURE`.
- Các mục `-source` lưu SHA đầy đủ, đường dẫn ZIP trong S3 và SHA-256. Các mục `-deployment`, `-log` và `-health` lưu kết quả từng hook, log EC2 và phản hồi HTTP qua SSM. Log trên EC2 dùng UTC.
- `final` ghi nhận cả bốn lần triển khai đều ở Staging. Canary và Production không nhận deployment nào. Cả năm EC2 đều `stopped` lúc 21:43:53 (UTC+7).

![Kết quả CodeDeploy, mã lỗi gate, phiên bản ứng dụng và trạng thái EC2 trong CloudShell](staging-2026-12-15.jpg)
