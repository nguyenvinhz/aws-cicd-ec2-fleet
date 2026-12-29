# Kết quả demo Tuần 4 ngày 29/12/2026

Tài khoản `471112951492` · `us-east-1` · Giờ Việt Nam (UTC+7)

[Nhật ký triển khai, phê duyệt và dọn Lab](demo-2026-12-29.json) · [300 phản hồi qua ALB](canary-2026-12-29.csv)

## Kiểm tra trước khi triển khai

Lúc 10:55:23, SSM ghi nhận 5/5 máy `Online`. Mỗi máy trả HTTP 200 tại `/health` với bản `week3-good-1`. Cả 11 alarm đều `OK` và SNS có 1 đăng ký email đã xác nhận. [Ảnh kiểm kê](inventory-2026-12-29.jpg) · [Bản nền ngày 28/12](kiem-ke-2026-12-28.md)

ALB tạm `cc-r2-week4` nhận HTTP 80 từ IP CloudShell `/32`. Hai nhóm đích nhận TCP 8080 từ ALB. Trước khi chia lưu lượng, cả bốn target đều khỏe, stickiness tắt và listener chuyển 100% yêu cầu về Production.

## Bản phát hành

Nhánh `main` của CodeCommit chuyển từ `ab159a5a8c23e4430882e4d69401802f49abb18c` sang `eeb4eb3c4f4c2fdba4f6beea186ab4810d3efce8` cho bản `week4-good-1`. Cả 5 hook trong AppSpec có quyền thực thi `100755`. Cả 4 bài kiểm thử đều đạt.

[Watcher trên CloudShell](../../../learner/watch-staging.py) phát hiện commit lúc 10:58:00 và tải `1798516685343280806.zip` lên S3 lúc 10:58:05. Cả ba nhóm dùng cùng ZIP có SHA-256 `35a41a961af7e386eb02221f267607c06c8057417100bd5117ee0f795f8f79ef`. Lượt này dùng watcher và hai lần duyệt thủ công nên không có mã thực thi CodePipeline.

| Nhóm | Deployment ID | Kết quả | Minh chứng |
|---|---|---|---|
| Staging | `d-HUSSHOPMN` | `Succeeded` trên 1/1 máy. Cả 7 bước đều đạt, gồm `BeforeInstall` và `ValidateService`. | [Staging trả 200, Production còn bản cũ](alb-before-2026-12-29.jpg) |
| Canary | `d-LL5NI0RMN` | `Succeeded` trên 2/2 máy. Cả hai máy đã qua `ValidateService` và được gắn lại vào ALB. | [11 alarm khi đo 10/90](dashboard-2026-12-29.jpg) |
| Production | `d-WLQNJGQMN` | `Succeeded` trên 2/2 máy. Listener về 0/100, cả 4 target đều khỏe. ALB trả HTTP 200 với `week4-good-1`. | [Trạng thái lúc 11:16:09](alb-after-2026-12-29.jpg) |

## Quyết định duyệt

Nguyễn Quang Vinh xác nhận từng quyết định qua tin nhắn. Script trên CloudShell kiểm tra lại điều kiện, ghi thời điểm duyệt và gửi yêu cầu triển khai tới CodeDeploy.

| Giờ UTC+7 | Chuyển nhóm | Người duyệt (`operator`) | ID nguồn | Commit / SHA-256 ZIP (rút gọn) | Quyết định và căn cứ | ID mới |
|---|---|---|---|---|---|---|
| 11:03:27 | Staging → Canary | Nguyễn Quang Vinh | `d-HUSSHOPMN` | `eeb4eb3` / `35a41a961af7` | Duyệt khi 5/5 máy trả 200, 11 alarm `OK`, 4 target khỏe, listener ở 0/100. | `d-LL5NI0RMN` |
| 11:13:17 | Canary → Production | Nguyễn Quang Vinh | `d-LL5NI0RMN` | `eeb4eb3` / `35a41a961af7` | Duyệt sau 300/300 HTTP 200, đủ hai phiên bản, 11 alarm `OK` và 4 target khỏe. Production còn ở `d-NKY372QIN`. | `d-WLQNJGQMN` |

## Đo lưu lượng qua ALB

Listener HTTP 80 dùng cùng rule `66495c6e3ec12c67` trong cả ba lần đọc. Trọng số Canary/Production lần lượt là [0/100 lúc 10:57:53](alb-before-2026-12-29.jpg), [10/90 lúc 11:05:42](alb-canary-2026-12-29.jpg) và [0/100 lúc 11:15:59](alb-after-2026-12-29.jpg). Các mốc này lấy từ `initialRule`, `samplingRule` và `finalRule` trong JSON. Ảnh chụp sau mỗi lần đổi để kiểm tra lại.

Từ 11:05:47,783 đến 11:10:59,714 (311,931 giây), CloudShell gửi 300 yêu cầu tới `/health`. Cả 300 phản hồi đều trả HTTP 200. Mỗi nhóm chạy một phiên bản riêng nên có thể đếm yêu cầu theo cột `Version` trong [CSV](canary-2026-12-29.csv).

| Nhóm | Phiên bản | Trọng số đặt trên ALB | Số phản hồi | Tỷ lệ đo được |
|---|---|---:|---:|---:|
| Canary | `week4-good-1` | 10 | 33 | 11% |
| Production | `week3-good-1` | 90 | 267 | 89% |

Tỷ lệ Canary cao hơn trọng số đặt 1 điểm phần trăm, tương ứng 3 yêu cầu trên mẫu 300. Cả 31 lần kiểm tra trong `monitor` đều ghi nhận trọng số 10/90, 4 target khỏe và 11 alarm `OK`. [Ảnh listener 10/90 và kết quả đếm](alb-canary-2026-12-29.jpg) · [CloudWatch ở mốc 170](dashboard-2026-12-29.jpg)

SHA-256 của CSV sau khi tải về khớp bản trên CloudShell `699b05c1cb0d488406f880865fff4fe647df63e5d90eed74b11db5ebb4869e15`.

## Thử lỗi riêng trên Staging

Mỗi ca dùng một bản sao của commit phát hành, đóng ZIP riêng dưới `staging-tests/` trên S3. Các commit thử chỉ có trong worktree trên CloudShell. Nhánh `main` của CodeCommit giữ bản tốt.

| Cấu hình | Commit thử | ZIP trên S3 | SHA-256 |
|---|---|---|---|
| `week4-blocked` | `2f00dd9b7312281c1c5ca54f5707264c1a40fdfb` | `1798517789260402729-blocked.zip` | `f3824a404b80e7de6190940f3920a599cc7b3d6209b3b37b276f5300da4314e2` |
| `week4-unhealthy` | `64061c477e1da3fe4401a04c6512b7f2caa847e0` | `1798518766536558373-unhealthy.zip` | `fd4d61645d3015c97af0f9651146ce18553a18079195f04396e2c1b566244201` |

| Ca thử | Deployment lỗi | Bước cài đặt và kiểm tra | Tự khôi phục |
|---|---|---|---|
| [Mã 42](blocked-2026-12-29.jpg) | `d-HUHH8LQMN` | `BeforeInstall` thất bại. CodeDeploy bỏ qua `Install` và `ValidateService`. | `d-P7QAC2RMN` thành công lúc 11:16:42. |
| [HTTP 503](unhealthy-2026-12-29.jpg) | `d-H95G9NQMN` | `BeforeInstall` và `Install` thành công. `ValidateService` nhận HTTP 503 và thất bại sau lần thử thứ 15. | `d-KJS2S2RMN` thành công lúc 11:34:14. |

Hai lượt khôi phục đều do CodeDeploy tạo (`creator = codeDeployRollback`) và dùng lại ZIP của `week4-good-1`. Sau mỗi lần khôi phục, cả 5 máy trả HTTP 200 với đúng phiên bản này. Lịch sử Canary và Production trước và sau hai ca giống nhau. Đối chiếu `beforeFaults`, `faults.*.historyAfter`, các bước trong `faultDeployments` và SHA-256 từng ZIP trong `faults`.

### Cảnh báo và thông báo

| Sự kiện | ID và giờ `FAILURE` trong CloudWatch | Chuyển sang `ALARM` | Thư SNS (UTC) |
|---|---|---|---|
| Mã 42 | `d-HUHH8LQMN` lúc 11:16:36 | 11:17:37 | [04:17:37](sns-2026-12-29.jpg) |
| HTTP 503 | `d-H95G9NQMN` lúc 11:34:06 | 11:35:37 | [04:35:37](sns-unhealthy-2026-12-29.jpg) |

Trong log group `/aws/events/cc-r2-deployments`, cả 7 ID đều có đúng một sự kiện `START` và một kết quả cuối. Trong 5 lượt `SUCCESS` có 3 lần triển khai bản phát hành và 2 lần khôi phục. Hai lượt `FAILURE` đều thuộc Staging. Xem `logsInsights.results` trong JSON để đối chiếu từng ID.

Alarm `cc-r2-deployment-failures` gọi topic `cc-r2-alerts` cả hai lần. Thời điểm trong thư trùng với `notifications.history` sau khi quy đổi sang UTC+7. CloudWatch tự về `OK` lúc 11:32:37 sau ca mã 42 và lúc 11:50:37 sau ca 503. Cả 11 alarm đều `OK` trước khi dừng máy.

Trong `errors` có một lần hết thời gian chờ lúc 11:25:43. Script đã chờ 8 phút sau khi xác nhận SNS. Lần chạy tiếp theo tăng giới hạn chờ lên 20 phút và đọc lại hai ID cũ. Cấu hình alarm giữ nguyên và không phát sinh thêm deployment.

## Dọn tài nguyên và theo dõi credit

Sau khi tải bản sao gồm 7 deployment và 14 sự kiện, script kiểm tra tag và ID trước khi gỡ cấu hình tạm. Lúc 11:38:28, `cleanup.remaining` không còn ALB, nhóm đích hay security group tạm nào. Canary và Production đã về `WITHOUT_TRAFFIC_CONTROL` và không còn liên kết nhóm đích.

Lúc 11:52:25, [cả 5 EC2 đã dừng](cleanup-2026-12-29.jpg), mỗi máy chỉ còn security group gốc `sg-05d1e943a621b4b88`. Cả ba nhóm triển khai đều rảnh. SHA-256 của JSON tải về khớp với giá trị trên ảnh `7376cf0cf1bec86bd0548def3e4527ebc6e18254fbefa3c801ec4a706b935568`.

Giữ 5 máy đã dừng cùng 5 ổ EBS gp3, mỗi ổ 10 GiB, để có thể kiểm tra lại bản phát hành. Giữ mã nguồn CodeCommit, ZIP trên S3, ba nhóm CodeDeploy, CloudWatch, EventBridge và SNS phục vụ đối chiếu cuối tuần. EBS và các tài nguyên lưu trữ vẫn có thể phát sinh chi phí.

[Đầu buổi khoảng 10:47](budget-before-2026-12-29.jpg) và [sau End Lab lúc 11:53](budget-after-2026-12-29.jpg), AWS Academy hiển thị **4,50/50 USD đã dùng**. Trạng thái cuối là `Terminated`, đồng hồ `00:00`. Đây là số lũy kế có độ trễ cập nhật, chưa đủ để tính riêng chi phí ngày 29/12.

Nhật ký AWS từ `startedAt` lúc 10:49:48 đến `shutdown.time` lúc 11:52:25 bao phủ 1 giờ 02 phút 37 giây. [Worklog](../../../work/Tuan-4.md#worklog-tuần-4) ghi 3 giờ 15 phút theo kế hoạch cho cả buổi.

## Script đã dùng

[Quản lý ALB và dừng máy](../../../learner/alb29.py) · [Chuẩn bị và đẩy bản phát hành](../../../learner/publish29.py) · [Duyệt, đo lưu lượng và truy vấn CloudWatch](../../../learner/release29.py) · [Thử lỗi và kiểm tra khôi phục](../../../learner/trials29.py)
