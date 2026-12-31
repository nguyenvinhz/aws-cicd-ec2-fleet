# Tuần 4 — Kiểm thử tổng thể, tối ưu chi phí và hoàn thiện bài nộp

## Mục tiêu

Chạy demo đầu-cuối có thể lặp lại, thu evidence thật, hoàn thành report/video tối đa 10 phút, tính cost và dọn tài nguyên theo yêu cầu Learner Lab.

**Kết quả Tuần 4.** Ngày 29/12 cả ba nhóm đã nhận bản `week4-good-1`. Hai ca thử lỗi trên Staging đều tự khôi phục. Ngày 30/12 đã [đối chiếu 7 lượt triển khai](../docs/bang-chung/tuan-4/ket-qua.md#đối-chiếu-ngày-3012). Ngày 31/12 đã hoàn thành [video Staging](../docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112), rà soát báo cáo và [chốt chi phí theo số liệu Lab](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-cuối-đợt).

## Kịch bản kiểm tra tổng thể

Kế hoạch dưới đây mô tả các bước cần kiểm tra. Buổi demo 29/12 dùng [watcher trên CloudShell và hai lần duyệt thủ công](../docs/bang-chung/tuan-4/ket-qua.md#quyết-định-duyệt). Mỗi lượt có deployment ID, commit và ZIP tương ứng. Luồng này không có execution ID của CodePipeline.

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
- Video ngày 31/12 tập trung vào push lên CodeCommit, triển khai thành công, thử lỗi HTTP 503, rollback và kiểm tra `/health`. [Minh chứng ngày 29/12](../docs/bang-chung/tuan-4/ket-qua.md#demo-ngày-2912) bổ sung ca chặn trước cài đặt, hai lần duyệt, lưu lượng Canary và thư SNS.
- README nêu cách chạy ứng dụng, test hooks cục bộ, cách deploy/revert và nơi tìm evidence/worklog.

## Tối ưu chi phí và cleanup

1. Trước khi tắt phiên, lưu logs/evidence, commit report và ghi số liệu Cost Explorer/cost estimate nếu Learner Lab cung cấp.
2. Dừng EC2 khi không làm việc; bảo đảm ALB, NAT hoặc tài nguyên tính phí theo giờ không cần thiết được xóa sau khi chụp evidence.
3. Cuối round, xóa resource demo thuộc Project theo thứ tự phù hợp: pipeline/deployment groups và ứng dụng nếu cần, ALB/listener/target groups, EC2/EBS, CloudWatch alarms/dashboard/log group/EventBridge rules, SNS subscription/topic, bucket artifact sau khi đã sao lưu bản nộp và repository theo yêu cầu môn học.
4. Trước khi xóa, xác minh `Project` và `Owner` tag, region và resource ID để không xóa tài nguyên ngoài dự án. Không xóa repository/bằng chứng cần nộp khi chưa có bản lưu trong Git/nơi nộp.
5. Chụp danh sách tài nguyên còn lại sau cleanup; ghi rõ phần giữ lại và lý do. Không để EC2 chạy qua đêm.

## Checklist nộp bài

- [x] Đối chiếu mã nguồn trên CodeCommit, AppSpec và 5 hook có quyền thực thi.
- [x] Kiểm tra bộ chọn tag của ba nhóm Staging, Canary và Production.
- [x] Lưu kết quả triển khai thành công, hai lần duyệt, ca chặn trước cài đặt và hai lượt rollback.
- [x] Lưu [300 phản hồi](../docs/bang-chung/tuan-4/canary-2026-12-29.csv) và [tỷ lệ lưu lượng đo được](../docs/bang-chung/tuan-4/ket-qua.md#đo-lưu-lượng-qua-alb).
- [x] Đối chiếu [dashboard, lịch sử cảnh báo và hai thư SNS](../docs/bang-chung/tuan-4/ket-qua.md#cảnh-báo-và-thông-báo) với các lượt triển khai.
- [x] Kiểm tra 7 deployment, 3 ZIP trên S3, CSV, [chi phí ước tính 27–29/12 UTC và tài nguyên giữ lại](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-và-tài-nguyên-giữ-lại).
- [x] Cập nhật [README](../README.md), [sơ đồ Draw.io](../docs/bang-chung/tuan-4/kien-truc-tuan-4.drawio) và báo cáo có khai báo công cụ.
- [x] Hoàn thành [video demo 8 phút 58 giây](../docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112). Đã mở được liên kết trong báo cáo khi chưa đăng nhập Google.
- [x] Đối chiếu [bốn nhật ký](../docs/bang-chung/tuan-4/ket-qua.md#tổng-kết-bốn-tuần) với báo cáo và lịch sử Git. Kiểm tra ngày UTC+7 và SHA của cả 5 ngày làm việc Tuần 4. Giữ chú thích cho các buổi ghi theo kế hoạch.
- [x] Kiểm tra tài khoản, vùng và thời gian trên ảnh CLI, đối chiếu với JSON. Rà mã truy cập và thông tin nhạy cảm trong minh chứng lưu ở Git. Liên kết video nằm trong báo cáo riêng.
- [x] Chốt [mức dùng 5,40/50 USD](../docs/bang-chung/tuan-4/budget-video-2026-12-31.png) tại đầu video ngày 31/12. Đối chiếu [danh sách tài nguyên](../docs/bang-chung/tuan-4/ket-qua.md#chi-phí-và-tài-nguyên-giữ-lại) và xác nhận đã dừng 5 EC2, End Lab sau khi quay.

## Worklog tuần 4

Tiếp tục yêu cầu áp dụng từ Tuần 2 theo phản hồi GVHD: mỗi ngày làm việc có ít nhất một commit chứa thay đổi thực tế và thông điệp nêu việc đã làm. Ghi SHA/link commit cùng ngày UTC+7 và giờ thực tế trong worklog; không sửa ngày commit để khớp nhật ký.

| Ngày | Sinh viên | Công việc đã làm | Thời lượng | Bằng chứng/commit |
|---|---|---|---:|---|
| 27/12/2026 | Nguyễn Quang Vinh | Rà góp ý Tuần 3 và hướng dẫn demo. Kiểm tra cục bộ AppSpec, 5 hook và 4 bài test ứng dụng. Xác nhận gate trả mã 42 trên Staging và chặn cấu hình lỗi ở Canary/Production. Lập danh sách chuẩn bị demo và cập nhật checklist trong guide. | 1 giờ | [`d8aaad8`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/d8aaad80a467f6ca6f700f9f4a75cf2aeba8a2fc) · [Kết quả kiểm tra cục bộ](../docs/bang-chung/tuan-4/kiem-tra-2026-12-27.md) · [Checklist trong guide](../guide/Tuan-4.md#checklist-sau-khi-tự-chạy) |
| 28/12/2026 | Nguyễn Quang Vinh | Kiểm kê 1 EC2 Staging, 2 Canary và 2 Production. Cả 5 máy đều `Online` qua SSM và trả HTTP 200 tại `/health` với `week3-good-1`. Đối chiếu 3 deployment ID, commit CodeCommit, SHA-256 của ZIP trên S3 và cấu hình rollback. Kiểm tra dashboard, EventBridge, 11/11 alarm `OK` và 1 đăng ký SNS đã xác nhận. Chọn watcher trên CloudShell và duyệt thủ công cho buổi demo. Lưu minh chứng, dừng 5 máy và End Lab. | 1 giờ 15 phút | [`7a393e3`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/7a393e34fadf4717bf6cb87ff550cd5f5c38595d) · [Kiểm kê](../docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md) · [JSON](../docs/bang-chung/tuan-4/inventory-2026-12-28.json) · [Ảnh đầu buổi](../docs/bang-chung/tuan-4/inventory-2026-12-28.jpg) · [Ảnh dừng máy](../docs/bang-chung/tuan-4/shutdown-2026-12-28.jpg) |
| 29/12/2026 | Nguyễn Quang Vinh | Duyệt hai lần để chuyển cùng ZIP từ Staging qua Canary lên Production. Đo 300/300 HTTP 200 ở trọng số 10/90, gồm 33 Canary và 267 Production, rồi đưa lưu lượng về 0/100. Thử mã 42 và HTTP 503 trên Staging, xác nhận hai lần tự khôi phục. Đối chiếu 7 deployment ID với 14 sự kiện CloudWatch và 2 thư SNS. Gỡ tài nguyên tạm, dừng 5 EC2 và End Lab. | 3 giờ 15 phút | [`df7fbc5`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/df7fbc59e132fc11bcc16e76ea5bfc785c7b3b7f) · [Kết quả](../docs/bang-chung/tuan-4/ket-qua.md) · [JSON](../docs/bang-chung/tuan-4/demo-2026-12-29.json) · [CSV](../docs/bang-chung/tuan-4/canary-2026-12-29.csv) · [End Lab](../docs/bang-chung/tuan-4/budget-after-2026-12-29.jpg) |
| 30/12/2026 | Nguyễn Quang Vinh | Đối chiếu 7 deployment ID, hai lần duyệt, 14 sự kiện CloudWatch và 2 thông báo SNS. Đọc lại 3 ZIP trên S3, kiểm tra SHA-256 và đếm lại 300 dòng CSV. Lập bảng minh chứng, rà chi phí theo dịch vụ và tài nguyên giữ lại. Dừng 5 EC2 và End Lab. | 1 giờ 15 phút | [`7f390a0`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/7f390a07f165913b2875ae2bf46c6c3c49fc44e0) · [Bảng đối chiếu](../docs/bang-chung/tuan-4/ket-qua.md#đối-chiếu-ngày-3012) · [JSON](../docs/bang-chung/tuan-4/review-2026-12-30.json) · [Cost Explorer](../docs/bang-chung/tuan-4/costs-2026-12-27-29.csv) · [End Lab](../docs/bang-chung/tuan-4/budget-after-2026-12-30.jpg) |
| 31/12/2026 | Nguyễn Quang Vinh | Cập nhật sơ đồ và README. Quay từ lúc push lên CodeCommit đến khi Staging triển khai thành công, thử lỗi HTTP 503 và kiểm tra `/health` sau rollback. Dừng 5 EC2 và End Lab. Rà minh chứng, liên kết, tổng giờ và chi phí để chốt báo cáo. | 1 giờ 30 phút (theo kế hoạch) | [`52a3902`](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet/commit/52a3902cb081b6f037ca4406f0ab088975148c9b) · [Sơ đồ](../docs/bang-chung/tuan-4/kien-truc-tuan-4.png) · [Các mốc video](../docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112) · [Ngân sách](../docs/bang-chung/tuan-4/budget-video-2026-12-31.png) |

**Tổng đến ngày 31/12 là 8 giờ 15 phút**, gồm 6 giờ 45 phút đến hết ngày 30/12 và 1 giờ 30 phút theo kế hoạch ngày 31/12, kể cả phần quay video.

**Mốc dự kiến 01/01/2027.** Phần rà soát cuối đợt đã thực hiện trước vào ngày 31/12/2026. Không ghi thêm buổi làm việc hoặc cộng 45 phút dự kiến vào tổng giờ.

Thời lượng ngày 29 và 30/12 ghi theo kế hoạch đã xác nhận cho cả buổi. Xem mốc thời gian trên AWS trong [nhật ký demo](../docs/bang-chung/tuan-4/ket-qua.md#dọn-tài-nguyên-và-theo-dõi-credit) và [nhật ký kiểm kê](../docs/bang-chung/tuan-4/review-2026-12-30.json).
