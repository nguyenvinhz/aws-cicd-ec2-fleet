# Tuần 4 — Kiểm thử tổng thể, tối ưu chi phí và hoàn thiện bài nộp

## Mục tiêu

Chạy demo đầu-cuối có thể lặp lại, thu evidence thật, hoàn thành report/video tối đa 10 phút, tính cost và dọn tài nguyên theo yêu cầu Learner Lab.

**Trạng thái:** Đã kiểm tra cục bộ ngày 27/12 và hoàn tất kiểm kê Lab ngày 28/12. Buổi demo triển khai dự kiến ngày 29/12.

## Kịch bản kiểm tra tổng thể

Thực hiện trong một buổi có ghi thời gian, region và Account ID. Giữ lại deployment IDs, pipeline execution IDs, commit IDs và ảnh thật.

1. **Happy path:** push commit tốt → pipeline chạy → pre-deploy tests pass → Staging deploy/health thành công.
2. **Staging gate:** duyệt Staging; kiểm tra pipeline ghi nhận ai duyệt và chỉ cùng artifact được tiếp tục.
3. **Canary:** deploy đúng commit lên group Canary → đổi ALB weight sang 10/90 → chạy smoke traffic và ghi version/error count → nếu đạt điều kiện thì duyệt Production → deploy Production cùng revision → chuyển listener sang 100% Production.
4. **Blocked deploy:** dùng branch/commit demo có test cố ý fail → hook trả lỗi → Staging/pipeline fail → xác nhận Canary/Production không chạy; lưu log, trạng thái và ảnh.
5. **Automatic rollback:** gây lỗi an toàn ở hook xác nhận sau cài đặt hoặc dùng test case rollback riêng trên Staging → CodeDeploy rollback → xác minh app phục hồi revision cũ. Không dùng deployment lỗi để ghi đè Production đang tốt.
6. **Alarms/SNS:** tạo instance/deployment alarm theo thủ tục đã chuẩn bị → xác nhận alarm state, SNS notification và dashboard; sau thử nghiệm đưa alarm về OK.

Nếu một bước chưa chạy được vì quyền hoặc giới hạn Learner Lab, lưu thông báo lỗi và ghi phần chưa hoàn thành chính xác; không tạo screenshot, log hoặc kết quả giả.

## Hoàn thiện report và demo

- Report gồm: mục tiêu, kiến trúc, cấu hình/tag, luồng artifact, appspec và giải thích hook, rollback, promotion gate, cách thực hiện canary traffic split, CloudWatch/SNS, giới hạn/quyền Lab, cost cuối round và bảng AI-assisted.
- Ghi rõ phần AI hỗ trợ (ví dụ: tham khảo tài liệu, gợi ý cấu trúc Markdown/code/debug) và phần đã tự kiểm tra/chạy. Sinh viên phải giải thích được từng IAM permission, lifecycle hook, listener weight, alarm và lệnh dùng trong demo khi vấn đáp.
- Sắp xếp screenshot theo kịch bản; ảnh console/CLI cần thấy Account ID, region, thời gian. Che mọi credential/token/địa chỉ cá nhân không cần thiết; không sửa nội dung làm thay đổi bằng chứng.
- Video tối đa 10 phút: kiến trúc ngắn; một success; pre-deploy blocked + rollback; staging approval; canary weight/traffic; alarm/dashboard; cleanup/cost. Ưu tiên quay đúng kết quả đã có, không cắt ghép khiến trạng thái có vẻ liên tục nếu không phải.
- README nêu cách chạy ứng dụng, test hooks cục bộ, cách deploy/revert và nơi tìm evidence/worklog.

## Tối ưu chi phí và cleanup

1. Trước khi tắt phiên, lưu logs/evidence, commit report và ghi số liệu Cost Explorer/cost estimate nếu Learner Lab cung cấp.
2. Dừng EC2 khi không làm việc; bảo đảm ALB, NAT hoặc tài nguyên tính phí theo giờ không cần thiết được xóa sau khi chụp evidence.
3. Cuối round, xóa resource demo thuộc Project theo thứ tự phù hợp: pipeline/deployment groups và ứng dụng nếu cần, ALB/listener/target groups, EC2/EBS, CloudWatch alarms/dashboard/log group/EventBridge rules, SNS subscription/topic, bucket artifact sau khi đã sao lưu bản nộp và repository theo yêu cầu môn học.
4. Trước khi xóa, xác minh `Project` và `Owner` tag, region và resource ID để không xóa tài nguyên ngoài dự án. Không xóa repository/bằng chứng cần nộp khi chưa có bản lưu trong Git/nơi nộp.
5. Chụp danh sách tài nguyên còn lại sau cleanup; ghi rõ phần giữ lại và lý do. Không để EC2 chạy qua đêm.

## Checklist nộp bài

- [ ] CodeCommit repository và source/template/hook scripts.
- [ ] `appspec.yml`; deployment groups Staging, Canary, Production có tag-based targeting.
- [ ] Bằng chứng deploy pass, test gate chặn deploy, rollback và production gate.
- [ ] Bằng chứng traffic shift canary và kết quả được báo cáo.
- [ ] CloudWatch alarms, SNS notification, dashboard/deployment history.
- [ ] Sơ đồ kiến trúc, report, bảng AI-assisted, bốn worklog tuần (tối thiểu 8 giờ/tuần).
- [ ] Video demo không quá 10 phút.
- [ ] Region/account/time có trên evidence; không lộ secrets.
- [ ] Cost cuối round và xác nhận cleanup.

## Worklog tuần 4

Tiếp tục yêu cầu áp dụng từ Tuần 2 theo phản hồi GVHD: mỗi ngày làm việc có ít nhất một commit chứa thay đổi thực tế và thông điệp nêu việc đã làm. Ghi SHA/link commit cùng ngày UTC+7 và giờ thực tế trong worklog; không sửa ngày commit để khớp nhật ký.

| Ngày | Sinh viên | Công việc đã làm | Giờ thực tế | Bằng chứng/commit |
|---|---|---|---:|---|
| 27/12/2026 | Nguyễn Quang Vinh | Rà góp ý Tuần 3 và hướng dẫn demo. Kiểm tra cục bộ AppSpec, 5 hook và 4 bài test ứng dụng. Xác nhận gate trả mã 42 trên Staging và chặn cấu hình lỗi ở Canary/Production. Lập danh sách chuẩn bị demo và cập nhật checklist trong guide. | 1 giờ | [Kết quả kiểm tra cục bộ](../docs/bang-chung/tuan-4/kiem-tra-2026-12-27.md) · [Checklist trong guide](../guide/Tuan-4.md#checklist-sau-khi-tự-chạy) |
| 28/12/2026 | Nguyễn Quang Vinh | Kiểm kê 1 EC2 Staging, 2 Canary và 2 Production. Cả 5 máy đều `Online` qua SSM và trả HTTP 200 tại `/health` với `week3-good-1`. Đối chiếu 3 deployment ID, commit CodeCommit, SHA-256 của ZIP trên S3 và cấu hình rollback. Kiểm tra dashboard, EventBridge, 11/11 alarm `OK` và 1 đăng ký SNS đã xác nhận. Chọn watcher trên CloudShell và duyệt thủ công cho buổi demo. Lưu minh chứng, dừng 5 máy và End Lab. | 1 giờ 15 phút | `7a393e3` · [Kiểm kê](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md) · [JSON](../docs/bang-chung/tuan-4/inventory-2026-12-28.json) · [Ảnh đầu buổi](../docs/bang-chung/tuan-4/inventory-2026-12-28.jpg) · [Ảnh dừng máy](../docs/bang-chung/tuan-4/shutdown-2026-12-28.jpg) |

