# Tuần 3 — Promotion gate, Canary traffic và giám sát

## Mục tiêu

Chỉ cho phép promote sau khi Staging thành công; triển khai vào deployment group Canary riêng và quan sát chuyển traffic bằng ALB weighted rule; cấu hình CloudWatch/SNS cho lỗi deploy và lỗi instance, cùng dashboard.

**Trạng thái:** kế hoạch, chưa thực hiện. Chỉ cập nhật worklog và kết quả khi có công việc thực tế.

## Công việc và cách thực hiện

1. **Thêm gate Staging → Production trong pipeline**
   - Hoàn chỉnh các bước theo thứ tự: `Source → Deploy Staging → Manual Approval → Deploy Canary → Manual Approval sau quan sát → Deploy Production`.
   - Pipeline chỉ cho qua bước duyệt đầu nếu CodeDeploy Staging thành công. Khi Staging fail hoặc test hook trả non-zero, pipeline phải dừng và không tạo deployment Canary/Production.
   - Manual Approval đầu tiên kiểm tra deployment ID, health check, version/commit và test report của Staging. Ghi người duyệt, thời gian và lý do.
   - Dùng cùng một revision/artifact cho Canary và Production; ghi commit ID để tránh promote nhầm bản mới hơn.

2. **Cấu hình nhóm Canary và weighted traffic rule**
   - Dùng `Env=canary` làm tag target riêng. Đảm bảo target Canary và target Production có thể trả version khác nhau; đặt health check của target group vào `/health`.
   - Tạo ALB listener rule dùng hai target group: bắt đầu ở **0% Canary / 100% Production**. Sau khi revision qua deploy và health check Canary, đổi thành **10% Canary / 90% Production** trong thời gian quan sát đã định (ví dụ 5–10 phút).
   - Sinh đủ request tới endpoint demo; ghi lại weight cấu hình, số request, số response theo version, health target và lỗi. Tỷ lệ request thực tế có thể dao động; báo cáo cả cấu hình và kết quả quan sát, không khẳng định mẫu nhỏ bằng đúng 10%.
   - Nếu lỗi hoặc alarm chuyển ALARM, đặt Canary về 0%, không duyệt tiếp, và thực hiện rollback theo CodeDeploy. Nếu đạt ngưỡng đã định, duyệt bước Production; deploy đúng revision đã qua Staging/Canary, sau đó chuyển listener sang **100% Production / 0% Canary**.
   - Chụp ảnh rule trước, trong và sau canary; ghi thời gian/region/Account ID. Không gọi đây là CodeDeploy-native canary: phần chuyển tỷ lệ do ALB listener rule thực hiện.
   - Nếu Lab không cho phép ALB, dừng phần traffic split, lưu giới hạn và hỏi GVHD; báo cáo đúng điều chưa thể demo, không thay bằng ảnh giả.

3. **Cấu hình báo động và thông báo**
   - Tạo SNS topic; đăng ký email nhận thông báo và xác nhận subscription. Không đưa email subscription link hay thông tin cá nhân vào Git công khai.
   - Tạo CloudWatch alarm cho EC2 `StatusCheckFailed_Instance` và `StatusCheckFailed_System` (hoặc metric instance error đã thống nhất). Gắn SNS action; gắn alarm phù hợp vào deployment group để CodeDeploy dừng deployment khi alarm xảy ra.
   - Đưa CodeDeploy deployment state-change event `FAILURE` từ EventBridge vào CloudWatch Logs. Tạo metric filter tăng `DeploymentFailures` khi event thất bại; tạo CloudWatch alarm ngưỡng `>= 1` trong một khoảng thời gian phù hợp và nối alarm với SNS.
   - Lưu ý: sự kiện failure được phát sau khi CodeDeploy đã báo deploy fail, nên alarm này phục vụ thông báo/đếm lỗi. Alarm theo dõi instance/ứng dụng trong lúc deploy mới là tín hiệu để CodeDeploy dừng deployment đang chạy. Cả hai luồng phải được thử riêng.
   - Thử alarm trong môi trường demo có kiểm soát: tạo test event/metric theo cách được Lab cho phép hoặc dùng deployment lỗi, xác nhận alarm/SNS và không để resource thử nghiệm tồn tại sau buổi học.

4. **Tạo dashboard deployment history**
   - Tạo CloudWatch dashboard hiển thị alarm state, instance status-check, số deployment failure và log/event gần nhất với deployment ID, group, state, commit/revision nếu event có trường này.
   - Nếu dashboard không hiển thị dạng bảng sự kiện theo cấu hình Lab, đặt widget Logs Insights cho log group EventBridge và thêm link tới CodeDeploy Deployment history / CodePipeline executions để tra cứu chi tiết.
   - Chụp dashboard lúc không lỗi và lúc alarm/failure được tạo; ghi rõ metric filter/query được dùng.

5. **Rà quyền, bảo mật, tự động hóa/IaC và chi phí**
   - Kiểm tra `LabRole` có quyền CloudWatch alarm monitoring cho CodeDeploy và quyền SNS/EventBridge cần thiết; không tạo role/user mới.
   - Rà security group, S3 public access, tag Project/Owner, số instance đang chạy, vCPU và EBS. Xóa test data chứa thông tin nhạy cảm.
   - Lưu template IaC hoặc script tự động hóa cấu hình (nếu áp dụng) vào repository để tái tạo hạ tầng nhất quán.

## Đầu ra và tiêu chí hoàn thành

- Pipeline có gate rõ ràng: Staging fail thì không thể promote; Staging pass mới cho phép approval.
- Canary group có tag selector đúng; có ảnh cấu hình ALB 10/90 và kết quả quan sát traffic, rồi chuyển về Production sau khi duyệt.
- Có SNS nhận được ít nhất một thông báo thử; có alarm instance và deployment failure.
- Dashboard có lịch sử deploy/failure hoặc log query để xem event ID/state và liên kết tới history đầy đủ.
- Worklog tuần 3 của Nguyễn Quang Vinh (tối thiểu 8 giờ trong tuần) và bằng chứng được lưu.

## Worklog tuần 3

Tiếp tục yêu cầu áp dụng từ Tuần 2 theo phản hồi GVHD: mỗi ngày làm việc có ít nhất một commit chứa thay đổi thực tế và thông điệp nêu việc đã làm. Ghi SHA/link commit cùng ngày UTC+7 và giờ thực tế trong worklog; không sửa ngày commit để khớp nhật ký.

| Ngày | Sinh viên | Công việc đã làm | Giờ thực tế | Bằng chứng/commit |
|---|---|---|---:|---|
|  | Nguyễn Quang Vinh |  |  |  |

## Tài liệu AWS chính thức

- [CodeDeploy CloudWatch alarms](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-create-alarms.html)
- [CodeDeploy state-change events](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-cloudwatch-events.html)
- [CodeDeploy SNS event notifications](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-sns-event-notifications.html)
- [Xem deployment history và chi tiết deploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments-view-details.html)

