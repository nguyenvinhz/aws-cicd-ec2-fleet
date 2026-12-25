# Tuần 3 — Triển khai Canary và giám sát trên AWS

## Mục tiêu

Kiểm soát việc triển khai từ Staging lên Production. Dùng Application Load Balancer (ALB) chuyển 10% lưu lượng sang Canary và theo dõi lỗi bằng CloudWatch và SNS.

## Công việc và cách thực hiện

1. **Thiết lập giám sát.** Tạo cảnh báo lỗi EC2 và lỗi triển khai, gửi thông báo qua SNS và hiển thị lịch sử CodeDeploy trên CloudWatch Dashboard.
2. **Chuẩn bị bản nền.** Kiểm tra lại [bản tốt cuối Tuần 2](../docs/bang-chung/tuan-2/ket-qua.md) và triển khai lên hai nhóm Canary và Production.
3. **Kiểm tra Staging.** Thử bản lỗi ở `BeforeInstall`. Với bản tốt, kiểm tra kết quả test, phiên bản và `/health` trước khi duyệt triển khai lên Canary.
4. **Chia lưu lượng.** Cấu hình ALB chuyển 10% yêu cầu sang Canary và 90% sang Production. Đếm phản hồi theo phiên bản và theo dõi lỗi.
5. **Triển khai Production.** Sau khi duyệt kết quả Canary, triển khai đúng gói ZIP đã qua Staging và đưa toàn bộ lưu lượng về Production.

## Đầu ra và tiêu chí hoàn thành

- Khi Staging thất bại, Canary và Production không có deployment mới.
- Bản tốt có hai lần duyệt và dùng cùng một gói ZIP ở cả ba môi trường.
- Có ảnh cấu hình ALB trước, trong và sau khi chia lưu lượng, kèm số phản hồi của từng phiên bản. Nếu Canary lỗi, đưa tỷ trọng về 0% và dừng triển khai.
- Dashboard hiển thị trạng thái EC2 và lịch sử triển khai. Có bằng chứng nhận cảnh báo qua SNS.
- Mỗi deployment ID có commit, tên gói ZIP, ảnh và log JSON tương ứng trong `docs/bang-chung/tuan-3/`.

## Worklog Tuần 3

**Nguyễn Quang Vinh** · Làm cá nhân

### 1. Nhật ký theo ngày

| Ngày | Công việc | Thời gian | Minh chứng |
|---|---|---:|---|
| 19/12/2026 | Đối chiếu 9 lượt triển khai Staging trên CodeDeploy với log Tuần 2, xác nhận cả 3 lần rollback thành công. Chọn `week2-good-2` làm bản nền, lập kế hoạch và viết hướng dẫn Tuần 3. Dừng và kiểm tra cả 5 EC2 đều ở trạng thái `Stopped`. | 1 giờ | [`e75abcb`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/e75abcb255ea38e14a78ea10bc52fc05f94efaa6) · [9 lượt triển khai](../docs/bang-chung/tuan-2/ket-qua.md) · [`d-HE7KAR4FN`](../docs/bang-chung/tuan-2/staging-2026-12-17.json) · [Hướng dẫn Tuần 3](../guide/Tuan-3.md) |
| 20/12/2026 | Kiểm tra quyền Lab, gắn 10 cảnh báo EC2 cho 3 nhóm CodeDeploy và bật rollback khi có cảnh báo. Cấu hình EventBridge, cảnh báo lỗi triển khai và xác nhận đăng ký SNS. Kiểm tra 11/11 cảnh báo đều `OK` trên dashboard trước khi dừng cả 5 EC2. | 1 giờ 30 phút | [`3a271f1`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/3a271f1b7963e515bc8f181b30b2811030a0a740) · [Dashboard](../docs/bang-chung/tuan-3/monitoring-2026-12-20.jpg) · [Log AWS](../docs/bang-chung/tuan-3/monitoring-2026-12-20.json) |
| 21/12/2026 | Đối chiếu SHA-256 của ZIP đã qua Staging. Triển khai `week2-good-2` lên Canary rồi Production. Kiểm tra `/health` trả HTTP 200 đúng phiên bản trên cả 5 EC2, đối chiếu sự kiện CloudWatch Logs và dừng máy. | 20 phút | [`3fed876`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/3fed876d1abeb787aeb290f1f529d16f42e76ab9) · [Canary `d-TNNZYOJHN`](../docs/bang-chung/tuan-3/canary-2026-12-21.jpg) · [Production `d-X3R53LJHN`](../docs/bang-chung/tuan-3/production-2026-12-21.jpg) · [Log AWS](../docs/bang-chung/tuan-3/baseline-2026-12-21.json) |
| 22/12/2026 | Chặn bản lỗi `d-6RZOFNFIN` tại `BeforeInstall` với mã 42, rollback `d-K29NB0GIN` thành công. Mô phỏng alarm EC2 dừng `d-TK22M3GIN`. Rollback lần này báo `NO_INSTANCES`, bản tốt vẫn trả HTTP 200. Đối chiếu Logs Insights, dashboard và thư SNS, xác nhận 5 EC2 đã dừng. | 1 giờ 30 phút | [`f25213e`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/f25213e1586e8797a5743cdca7150c1ce6bcae70) · [5 lượt Staging](../docs/bang-chung/tuan-3/ket-qua.md#kiểm-tra-staging-ngày-22122026) · [Log triển khai](../docs/bang-chung/tuan-3/staging-2026-12-22.json) · [Log alarm](../docs/bang-chung/tuan-3/alarm-2026-12-22.json) · [Dashboard](../docs/bang-chung/tuan-3/dashboard-2026-12-22.jpg) · [Thư SNS](../docs/bang-chung/tuan-3/sns-2026-12-22.jpg) |
| 23/12/2026 | Duyệt cùng ZIP `week3-good-1` từ Staging lên Canary rồi Production. Với trọng số 10/90, Canary nhận 37/300 yêu cầu (12,33%). Cả 300 đều trả HTTP 200. Đưa toàn bộ lưu lượng về Production, gỡ ALB và dừng 5 EC2. | 2 giờ 30 phút | [`2350923`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/23509232e4e513ffb3b20d2763f1eed395f7b413) · [Ba deployment và hai lần duyệt](../docs/bang-chung/tuan-3/ket-qua.md#chia-lưu-lượng-ngày-23122026) · [CSV](../docs/bang-chung/tuan-3/canary-2026-12-23.csv) · [Log AWS](../docs/bang-chung/tuan-3/alb-2026-12-23.json) |
| 24/12/2026 | Đối chiếu 10 deployment ID với 20 sự kiện CloudWatch và kiểm tra SHA-256 của 4 ZIP trên S3. Tổng hợp minh chứng, viết báo cáo Tuần 3 và xác nhận cả 5 EC2 đã dừng. | 1 giờ | [`9850ad1`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/9850ad1f1279530129c55fa63e6c44e5e43b33c6) · [Bảng kết quả](../docs/bang-chung/tuan-3/ket-qua.md#đối-chiếu-ngày-24122026) · [Ảnh 10 ID](../docs/bang-chung/tuan-3/review-2026-12-24.jpg) · [Log AWS](../docs/bang-chung/tuan-3/review-2026-12-24.json) |
| 25/12/2026 | Rà soát ảnh, JSON, CSV và các liên kết minh chứng. Đối chiếu deployment ID với commit, ZIP, sự kiện CloudWatch và hai lần duyệt. Chốt nhật ký và hoàn thiện báo cáo Tuần 3. | 30 phút | [Kết quả rà soát](../docs/bang-chung/tuan-3/ket-qua.md#rà-soát-ngày-25122026) |
| | **Tổng** | **8 giờ 20 phút** | |

