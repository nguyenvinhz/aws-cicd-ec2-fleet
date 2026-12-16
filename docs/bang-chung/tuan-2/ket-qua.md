# Kết quả triển khai Staging ngày 15–16/12/2026

Đã kiểm chứng cả ba tình huống trên EC2 `i-011eacd0817586d31` tại `us-east-1`. Source từ CodeCommit `cloudcomputing-r2-demo/main` được đóng gói thành ZIP, lưu trên S3 và triển khai trực tiếp bằng CodeDeploy. CodePipeline còn chờ xác nhận quyền Lab với GVHD.

## Ngày 15/12 — Bản tốt và lỗi trước cài đặt

| Hoàn tất (UTC+7) | Lần triển khai | Commit CodeCommit | Deployment ID | Kết quả |
|---|---|---|---|---|
| 21:40:36 | A · Bản tốt | `42cdc4b5f90c` | `d-ZY14GVSDN` | `Succeeded`. Cả `/` và `/health` trả HTTP 200, version `week2-good-1`. |
| 21:41:01 | B · Thử lỗi trước cài đặt | `383353f0f01b` | `d-WGNF3WSDN` | `Failed` đúng dự kiến. `BeforeInstall` trả 42, `Install` và các bước sau đều `Skipped`. |
| 21:41:10 | Rollback tự động của B | `42cdc4b5f90c` | `d-4H2K0ZSDN` | `Succeeded`. CodeDeploy dùng lại đúng ZIP của A. Sau rollback, `/health` trả HTTP 200 và version ban đầu. |
| 21:42:28 | A2 · Deploy lại sau khi revert B | `0bc620b26255` | `d-R07PELSDN` | `Succeeded`. Cây source của `main` trùng với A. Đây là bản tốt trước tình huống C. |

Trong [log và dữ liệu AWS](staging-2026-12-15.json), `B-log` ghi `[predeploy] FAIL line=31 exit=42`. Không có log chạy `prepare.sh`. Mục `B-deployment` cho thấy bước cài đặt đã bị bỏ qua và liên kết đến `B-rollback-deployment`. Kết quả `B-health` được lấy sau rollback.

### Đối chiếu bằng chứng ngày 15/12

- `preflight` và `groups` ghi nhận agent hoạt động, ba nhóm sử dụng `LabRole`, chọn máy theo hai điều kiện `Project` và `Env`, bật rollback khi có `DEPLOYMENT_FAILURE`.
- Các mục `-source` lưu SHA đầy đủ, đường dẫn ZIP trong S3 và SHA-256. Các mục `-deployment`, `-log` và `-health` lưu kết quả từng hook, log EC2 và phản hồi HTTP qua SSM. Log trên EC2 dùng UTC.
- `final` ghi nhận cả bốn lần triển khai đều ở Staging. Canary và Production không nhận deployment nào. Cả năm EC2 đều `stopped` lúc 21:43:53 (UTC+7).

![Kết quả CodeDeploy, mã lỗi gate, phiên bản ứng dụng và trạng thái EC2 trong CloudShell](staging-2026-12-15.jpg)

## Ngày 16/12 — Lỗi sau cài đặt và tự động rollback

Trước khi thử, Staging chạy `week2-good-1` và `/health` trả HTTP 200. Bản tốt gần nhất là deployment `d-R07PELSDN` của commit `0bc620b26255` ngày 15/12.

| Giờ (UTC+7) | Sự kiện | Kết quả |
|---|---|---|
| 21:54:01 | Đo trực tiếp trên EC2 qua SSM | `week2-health-fail` đang chạy. `/health` trả HTTP 503 với `status=error`. |
| 21:54:31 | C · `d-Z0UPU9GEN` · commit `9c4094c88943` | `Failed` đúng dự kiến. Các bước từ `BeforeInstall` đến `ApplicationStart` đều thành công. `ValidateService` nhận 15 phản hồi 503 rồi thoát với mã 1. |
| 21:54:39 | Rollback · `d-10C3WCGEN` | `Succeeded`. CodeDeploy tự tạo deployment và dùng lại đúng ZIP của `d-R07PELSDN`. |
| 21:54:42 | Kiểm tra sau rollback | Service và agent đều `active`. Cả `/` và `/health` trả HTTP 200 với version `week2-good-1`. |
| 21:56:05 | Kiểm tra cuối buổi | Cả 5 EC2 đã dừng. Canary và Production không có deployment. |

**Bằng chứng khôi phục.** Trong [log AWS ngày 16/12](staging-2026-12-16.json), `C-deployment` và `C-rollback-deployment` liên kết hai ID qua `rollbackInfo`. Trường `creator` của lần phục hồi là `codeDeployRollback`. Bucket, key và SHA-256 của ZIP khôi phục khớp với `A2-source` trong [dữ liệu ngày 15/12](staging-2026-12-15.json). Các mục `before`, `C-health` và `after` lưu phản hồi HTTP qua SSM. Log EC2 dùng UTC.

Sau khi kiểm tra bản phục hồi, commit revert `011be0a67da1` đưa nhánh `main` về cùng cây source với `0bc620b26255`. Không phát sinh deployment mới từ commit revert. Lần triển khai thành công cuối cùng vẫn là `d-10C3WCGEN`.

![CloudShell ghi nhận HTTP 503, deployment lỗi, rollback thành công và HTTP 200](staging-2026-12-16.jpg)
