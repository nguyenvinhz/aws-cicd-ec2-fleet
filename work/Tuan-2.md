# Tuần 2 — Triển khai ứng dụng lên EC2 Staging và kiểm thử rollback

## Mục tiêu

Tự động triển khai ứng dụng từ CodeCommit lên EC2 Staging bằng CodeDeploy. Kiểm tra khả năng chặn bản lỗi trước khi cài đặt và tự động khôi phục bản tốt khi dịch vụ gặp lỗi.

## Công việc và cách thực hiện

1. **Chuẩn bị ứng dụng.** Viết ứng dụng Python hiển thị phiên bản, tạo đường dẫn `/health` và viết các bài kiểm thử HTTP.
2. **Cấu hình triển khai.** Khai báo các hook trong [appspec.yml](../appspec.yml) để chạy kiểm thử trước khi cài đặt, khởi động dịch vụ và kiểm tra `/health`.
3. **Thiết lập CodeDeploy.** Tạo ứng dụng và ba nhóm Staging, Canary, Production theo tag `Project` và `Env`. Bật rollback tự động và chỉ thử nghiệm trên Staging.
4. **Tự động hóa khi push.** Theo dõi nhánh `main` trên CodeCommit bằng [script CloudShell](../learner/watch-staging.py), đóng gói đúng commit thành ZIP, tải lên S3 và gọi CodeDeploy.
5. **Kiểm thử trên EC2.** Triển khai lần lượt bản tốt, bản lỗi trước cài đặt và bản trả HTTP 503 sau cài đặt. Ghi lại kết quả từng lần và dừng EC2 cuối buổi.

## Đầu ra và tiêu chí hoàn thành

- **Bản tốt** vượt qua kiểm thử, chạy đúng phiên bản và trả HTTP 200 tại `/health`.
- **Lỗi trước cài đặt** khiến `BeforeInstall` thất bại và CodeDeploy bỏ qua bước `Install`.
- **Lỗi sau cài đặt** khiến `ValidateService` thất bại. CodeDeploy tự khôi phục bản tốt và `/health` trả HTTP 200 trở lại.
- [Sơ đồ](../docs/bang-chung/tuan-2/staging-tuan-2.png) thể hiện luồng triển khai và rollback. [Bảng kết quả](../docs/bang-chung/tuan-2/ket-qua.md) ghi rõ commit, tệp ZIP và mã deployment kèm ảnh và log AWS.

## Worklog Tuần 2

**Nguyễn Quang Vinh** · Làm cá nhân · Phát triển ứng dụng, triển khai và kiểm thử trên AWS.

### 1. Nhật ký theo ngày

| Ngày | Công việc | Thời gian | Minh chứng |
|---|---|---:|---|
| 11/12/2026 | Lập kế hoạch triển khai, rà soát tài nguyên và quyền trên Learner Lab. | 1 giờ | [`cac4e85`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/cac4e85f2cd2d968fad91a15be6c739f1efe9f19) · [`111fc1b`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/111fc1bd4564d885fbe3ff736152a2a4dfd78aa7) |
| 13/12/2026 | Viết ứng dụng Python, kiểm thử `/health` và cấu hình các hook trong `appspec.yml`. | 2 giờ | [`ae351d1`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/ae351d144a61676dd712ad047c6586fc4efc3332) · [Kiểm thử](../docs/bang-chung/tuan-2/kiem-tra-source-2026-12-13.json) |
| 15/12/2026 | Tạo 3 nhóm CodeDeploy, triển khai bản tốt lên Staging và thử chặn bản lỗi ở `BeforeInstall`. | 3 giờ | [`4bbb78a`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/4bbb78a32a963c79d8de440325ddfa2808b960f8) · [Ảnh Staging](../docs/bang-chung/tuan-2/staging-2026-12-15.jpg) |
| 16/12/2026 | Mô phỏng lỗi HTTP 503 và kiểm tra `/health` sau khi CodeDeploy tự động rollback. | 1 giờ 30 phút | [`5894e5c`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/5894e5c7951b8358a770828fb4bfb14137c54475) · [Ảnh rollback](../docs/bang-chung/tuan-2/staging-2026-12-16.jpg) |
| 17/12/2026 | Viết script tự triển khai khi push lên CodeCommit, kiểm thử bản sửa và hoàn thiện báo cáo. | 1 giờ | [`10a315f` · `7a766fe`](../docs/bang-chung/tuan-2/ket-qua.md) · [Log](../docs/bang-chung/tuan-2/staging-2026-12-17.json) |
| | **Tổng** | **8 giờ 30 phút** | |

### 2. Kết quả đạt được

- Tự động triển khai từ CodeCommit lên EC2 Staging qua S3 và CodeDeploy bằng script CloudShell.
- Chặn được bản lỗi trước khi cài đặt. Cả 3 lần rollback tự động đều khôi phục thành công bản tốt.

### 3. Kế hoạch tuần 3

Thử chuyển một phần lưu lượng sang Canary, chỉ cho phép triển khai lên Production sau khi Staging thành công và thiết lập cảnh báo CloudWatch qua SNS.

### 4. Link GitHub

[Kho mã nguồn dự án](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet)

