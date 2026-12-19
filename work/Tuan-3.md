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

