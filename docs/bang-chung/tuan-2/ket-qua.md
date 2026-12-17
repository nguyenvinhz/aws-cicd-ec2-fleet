# Kết quả triển khai Staging · 15–17/12/2026

**9 lượt triển khai** gồm 3 lần thành công, 3 lần thử lỗi và 3 lần rollback tự động thành công. Bản cuối `week2-good-2` vượt qua 4/4 bài kiểm thử, `/health` trả HTTP 200.

## Kết quả theo ngày

| Ngày | Kết quả trên EC2 Staging (`us-east-1`) | Minh chứng |
|---|---|---|
| 15/12 | Bản A chạy ổn định. `BeforeInstall` chặn B với mã thoát 42. Sau khi hoàn tác B, bản A2 chạy thành công. | [Ảnh](staging-2026-12-15.jpg) · [Log](staging-2026-12-15.json) |
| 16/12 | Bản C trả HTTP 503 khi kiểm tra `/health`. `ValidateService` báo lỗi sau 15 lần thử. Sau rollback, `/health` trả HTTP 200. | [Ảnh](staging-2026-12-16.jpg) · [Log](staging-2026-12-16.json) |
| 17/12 | Bản D đổi nhầm `/health` thành `/healthz`. Hai bài kiểm thử nhận HTTP 404 nên `BeforeInstall` chặn cài đặt. Bản E sửa lại đường dẫn. | [Ảnh](staging-2026-12-17.jpg) · [Log](staging-2026-12-17.json) |

Ngày 15–16/12, các lượt triển khai được khởi chạy thủ công. Ngày 17/12, [script CloudShell](../../../learner/watch-staging.py) tự triển khai D và E khi phát hiện từng lần push lên `main`.

## Đối chiếu CodeCommit, S3 và CodeDeploy

| Bản | Commit | ZIP trên S3 | Deployment | Rollback về bản tốt |
|---|---|---|---|---|
| A | `42cdc4b5f90c` | `20261215T143958263300Z.zip` | `d-ZY14GVSDN` | — |
| B | `383353f0f01b` | `20261215T144055533914Z.zip` | `d-WGNF3WSDN` | `d-4H2K0ZSDN` → A |
| A2 | `0bc620b26255` | `20261215T144151136856Z.zip` | `d-R07PELSDN` | — |
| C | `9c4094c88943` | `20261216T145253841880Z.zip` | `d-Z0UPU9GEN` | `d-10C3WCGEN` → A2 |
| D | `10a315f327d4` | `1797518579889627993.zip` | `d-MNQ83P4FN` | `d-89VGTN4FN` → A2 |
| E | `7a766fe6bb9f` | `1797518652356050071.zip` | `d-HE7KAR4FN` | — |

Đường dẫn S3 dùng SHA đầy đủ của commit trong `s3://cloudcomputing-r2-vinh-20261209-48b359/revisions/<SHA>/<tên ZIP>`. Commit `011be0a67da1` hoàn tác C trên `main` và không tạo deployment.

Chỉ Staging nhận bản triển khai. Cả 5 EC2 đã dừng lúc 21:45 ngày 17/12 (UTC+7).

[Ảnh chụp Draw.io](staging-tuan-2-drawio.jpg) · [Sơ đồ PNG](staging-tuan-2.png) · [Tệp Draw.io](staging-tuan-2.drawio) · [Worklog](../../../work/Tuan-2.md#worklog-tuần-2)
