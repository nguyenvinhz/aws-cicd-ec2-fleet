# Kết quả kiểm thử và video demo Tuần 4

Tài khoản `471112951492` · `us-east-1` · Giờ Việt Nam (UTC+7)

[Demo 29/12](demo-2026-12-29.json) · [300 phản hồi qua ALB](canary-2026-12-29.csv) · [Bảng đối chiếu 30/12](#đối-chiếu-ngày-3012) · [Video 31/12](#video-demo-ngày-3112) · [Chi phí cuối đợt](#chi-phí-cuối-đợt) · [Tổng kết bốn tuần](#tổng-kết-bốn-tuần)

## Demo ngày 29/12

### Kiểm tra trước khi triển khai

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

## Đối chiếu ngày 30/12

Đọc lại [7 deployment từ CodeDeploy và 3 ZIP từ S3](review-2026-12-30.json) rồi so với [log gốc ngày 29/12](demo-2026-12-29.json). Cả 7 ID đều khớp nhóm, revision, thời gian tạo, thời gian hoàn tất và trạng thái. Ngày 30/12 không triển khai thêm bản nào.

### Bảng minh chứng

Hai cột giờ lấy từ `logsInsights.results` ngày 29/12, quy đổi từ UTC sang UTC+7. Mỗi ID có một `START` và một sự kiện kết thúc. Bấm vào ID để xem bản ghi CodeDeploy ngày 30/12.

| Deployment ID | Nhóm | START | Kết thúc | Kết quả | Commit / SHA-256 ZIP (rút gọn) | Minh chứng |
|---|---|---|---|---|---|---|
| [`d-HUSSHOPMN`](review-2026-12-30.json#L194) | Staging | 10:58:05 | 10:59:43 | SUCCESS | `eeb4eb3` / `35a41a961af7` | [Bản mới trả 200](alb-before-2026-12-29.jpg) |
| [`d-LL5NI0RMN`](review-2026-12-30.json#L137) | Canary | 11:03:28 | 11:05:34 | SUCCESS | `eeb4eb3` / `35a41a961af7` | [Chia 10/90](alb-canary-2026-12-29.jpg) |
| [`d-WLQNJGQMN`](review-2026-12-30.json#L231) | Production | 11:13:17 | 11:15:51 | SUCCESS | `eeb4eb3` / `35a41a961af7` | [Trở về 0/100](alb-after-2026-12-29.jpg) |
| [`d-HUHH8LQMN`](review-2026-12-30.json#L116) | Staging | 11:16:30 | 11:16:36 | FAILURE | `2f00dd9` / `f3824a404b80` | [Mã 42](blocked-2026-12-29.jpg) → `d-P7QAC2RMN` |
| [`d-P7QAC2RMN`](review-2026-12-30.json#L174) | Staging | 11:16:36 | 11:16:43 | SUCCESS | `eeb4eb3` / `35a41a961af7` | [Khôi phục sau mã 42](blocked-2026-12-29.jpg) |
| [`d-H95G9NQMN`](review-2026-12-30.json#L210) | Staging | 11:32:47 | 11:34:06 | FAILURE | `64061c4` / `fd4d61645d30` | [HTTP 503](unhealthy-2026-12-29.jpg) → `d-KJS2S2RMN` |
| [`d-KJS2S2RMN`](review-2026-12-30.json#L154) | Staging | 11:34:06 | 11:34:14 | SUCCESS | `eeb4eb3` / `35a41a961af7` | [Khôi phục sau 503](unhealthy-2026-12-29.jpg) |

CodeDeploy ghi `completeTime` đến mili giây. Với `d-P7QAC2RMN`, thời điểm hoàn tất là 11:16:42,943 và sự kiện `SUCCESS` xuất hiện lúc 11:16:43 trong CloudWatch.

### Kiểm tra bản phát hành và lưu lượng

| ZIP đọc lại từ S3 | Byte | Đối chiếu với log 29/12 |
|---|---:|---|
| [`1798516685343280806.zip`](review-2026-12-30.json#L60) | 6.246 | Khớp SHA-256, ETag và commit. Dùng cho ba nhóm và cả hai lượt rollback. |
| [`1798517789260402729-blocked.zip`](review-2026-12-30.json#L78) | 6.242 | Khớp SHA-256, ETag và commit. Cấu hình `preinstall_fail=true`. |
| [`1798518766536558373-unhealthy.zip`](review-2026-12-30.json#L96) | 6.240 | Khớp SHA-256, ETag và commit. Cấu hình `healthy=false`. |

- [Hai lần duyệt](#quyết-định-duyệt) đều có `operator` là Nguyễn Quang Vinh. Các mốc 11:03:27 và 11:13:17 nằm sau khi nhóm nguồn thành công và trước khi CodeDeploy tạo lượt kế tiếp. Cả hai dùng đúng SHA-256 của ZIP phát hành.
- Tính lại từ [CSV gốc](canary-2026-12-29.csv) cho kết quả đủ 300 số thứ tự liên tiếp, 300 HTTP 200 trong 311,931 giây, 33 Canary và 267 Production. SHA-256 khớp `sample.sha256`. Cả 31 mốc kiểm tra đều có 4 target khỏe và 11 alarm `OK`.
- [Chỉ số SNS](review-2026-12-30.json#L253) ghi nhận mỗi phút 04:17 và 04:35 UTC có 1 thông báo xuất bản, 1 lần giao thành công và 0 lần giao lỗi. Hai mốc khớp với [thư lúc 04:17:37](sns-2026-12-29.jpg) và [thư lúc 04:35:37](sns-unhealthy-2026-12-29.jpg).

### Chi phí và tài nguyên giữ lại

[CSV Cost Explorer](costs-2026-12-27-29.csv) xuất ngày 30/12 theo `Daily`, `Service`, `Unblended costs`. Bảng dùng USD, làm tròn đến 4 chữ số thập phân sau khi cộng. Đây là ước tính cho toàn tài khoản theo **ngày UTC**, gồm cả thời gian ngoài phiên Lab. Ngày 30/12 chưa nằm trong kỳ xuất.

| Ngày UTC | CloudWatch | EC2-Other | EC2-Instances | VPC | Elastic Load Balancing | Dịch vụ khác | Tổng USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| 27/12 | 0,1323 | 0,1290 | 0 | 0 | 0 | <0,0001 | 0,2613 |
| 28/12 | 0,1324 | 0,1290 | 0,0174 | 0,0085 | 0 | <0,0001 | 0,2874 |
| 29/12 | 0,1164 | 0,0806 | 0,0546 | 0,0339 | 0,0226 | 0,0001 | 0,3082 |
| **Cả kỳ** | **0,3810** | **0,3387** | **0,0720** | **0,0424** | **0,0226** | **0,0001** | **0,8569** |

Tổng theo ngày và tổng theo dịch vụ cùng bằng `0,8568837903 USD`. CloudWatch và EC2-Other chiếm khoảng 84%. AWS Academy hiển thị 4,50/50 USD khi [kết thúc ngày 29/12](budget-after-2026-12-29.jpg), 5,00/50 USD lúc [14:06 ngày 30/12](budget-review-2026-12-30.jpg) và vẫn ở mức đó khi [End Lab lúc 14:14](budget-after-2026-12-30.jpg). Chênh lệch 0,50 USD là biến động của số lũy kế. AWS Budgets thường cập nhật sau 8–12 giờ nên chưa tách được tiền của từng phiên.

| Tài nguyên kiểm tra lại lúc 14:13:38 ngày 30/12 | Trạng thái và lý do |
|---|---|
| [5 EC2 và 5 EBS gp3](review-2026-12-30.json#L293) | 5 máy tự bật khi mở Lab. Đã yêu cầu dừng lúc 14:12:06, xác nhận 5/5 `stopped`, chỉ còn nhóm mạng gốc. Giữ 50 GiB EBS để có thể khôi phục môi trường. |
| [ALB, nhóm đích và security group tạm](review-2026-12-30.json#L330) | Không còn tài nguyên tạm của buổi demo. |
| [CodeCommit, S3 và CodeDeploy](review-2026-12-30.json#L337) | Giữ mã nguồn, ZIP và lịch sử phục vụ chấm bài. Nhánh `main` vẫn ở `eeb4eb3`. Ba nhóm đều rảnh, không gắn nhóm đích. |
| CloudWatch, EventBridge và SNS | Giữ dashboard, log, rule và topic để tra cứu. Alarm lỗi triển khai `OK`. Khi máy đã dừng, 10 alarm EC2 ở `INSUFFICIENT_DATA`. Topic có 1 đăng ký email đã xác nhận. |

[Ảnh kiểm kê trên CloudShell](s3-review-2026-12-30.jpg) ghi SHA-256 của [JSON ngày 30/12](review-2026-12-30.json) là `c48b51c2efff78644f19cd5fb3430226d202141b065203e19c82077f9e84ee48`. AWS Academy xác nhận `Terminated` và đồng hồ `00:00` sau khi kết thúc.

## Video demo ngày 31/12

Mở `demo_cloud_cicd.mp4` từ liên kết trong báo cáo Tuần 4. Video dài **8 phút 58 giây** và ghi lại một lần chạy riêng trên Staging. [Bảng 7 deployment](#bảng-minh-chứng), [hai lần duyệt](#quyết-định-duyệt) và [phép đo Canary](#đo-lưu-lượng-qua-alb) thuộc buổi 29/12.

| Phút:giây | Màn hình | Kết quả trong video |
|---|---|---|
| 00:00 | AWS Academy | [Đã dùng 5,40 trong 50 USD](budget-video-2026-12-31.png) khi bắt đầu quay. |
| 03:21 | CloudShell | 4/4 bài kiểm thử đạt. Sau `git push origin main`, [watcher](../../../learner/watch-staging.py) phát hiện commit CodeCommit `2e8d05b`, tải ZIP lên S3 và tạo lượt Staging. |
| 04:18 | CodeDeploy | `d-E1P7DOCON` thành công trên 1/1 máy với gói `1798732137303867665.zip`. |
| 05:21 | Session Manager | `/health` trả HTTP 200, `status=ok` và `version=demo-1798732096`. |
| 05:44 | CloudShell | Lệnh `create-deployment` dùng `loi.json` để thử lại gói HTTP 503 riêng trên Staging. Lượt mới có ID `d-QTY2MKCON`. |
| 07:19 | CodeDeploy | Gói lỗi đã đăng ký từ [`d-H95G9NQMN` ngày 29/12](#thử-lỗi-riêng-trên-staging). Lượt `d-QTY2MKCON` qua `Install` nhưng lỗi `ScriptFailed` tại `ValidateService`. |
| 07:35 | CodeDeploy | `d-R3WZ18DON` thành công. Trường `Initiated by` ghi `CodeDeploy rollback`, mô tả trỏ tới `d-QTY2MKCON` và gói khôi phục trùng gói của `d-E1P7DOCON`. |
| 08:00 | Session Manager | Gọi lại `/health` nhận HTTP 200 và phiên bản `demo-1798732096` như trước khi thử lỗi. |
| 08:51 | CloudWatch | Dashboard `cc-r2-week3` hiển thị cảnh báo `cc-r2-deployment-failures` màu đỏ và 10 alarm EC2 màu xanh. |

Sau khi quay, Nguyễn Quang Vinh xác nhận đã dừng 5 EC2 và End Lab. Video kết thúc ở màn hình CloudWatch.

SHA-256 của tệp MP4 trên máy (189.679.806 byte) là `e54a7e810296793224a8db7f94b94ec5635490d59cf231c7b90c3ff9c58e700a`.

## Chi phí cuối đợt

**AWS Academy ghi nhận đã dùng 5,40 USD trên 50 USD (10,8%), còn 44,60 USD.** Đây là số lũy kế mới nhất có minh chứng, tại [00:00 trong video ngày 31/12/2026](budget-video-2026-12-31.png), khi Lab còn chạy. Chưa có số đọc sau khi kết thúc phiên này.

| Mốc ghi nhận | Lũy kế đã dùng | Minh chứng |
|---|---:|---|
| 29/12 sau End Lab | 4,50 USD | [AWS Academy](budget-after-2026-12-29.jpg) |
| 30/12 sau End Lab | 5,00 USD | [AWS Academy](budget-after-2026-12-30.jpg) |
| 31/12 lúc bắt đầu video | 5,40 USD | [Khung hình đầu video](budget-video-2026-12-31.png) |

[Cost Explorer](costs-2026-12-27-29.csv) ước tính 0,8569 USD cho toàn tài khoản từ ngày 27 đến hết ngày 29/12 UTC. Khoản này nằm trong kỳ theo dõi của Lab nên không cộng thêm vào 5,40 USD.

Ngày 29/12 đã [gỡ ALB, hai nhóm đích và hai nhóm bảo mật tạm](cleanup-2026-12-29.jpg). [Kiểm kê ngày 30/12](review-2026-12-30.json#L293) xác nhận 5 EC2 đã dừng và còn 50 GiB EBS. Sau buổi quay 31/12, Nguyễn Quang Vinh xác nhận đã dừng lại cả 5 máy và End Lab. Dữ liệu lưu trên EBS, S3 và CloudWatch vẫn có thể phát sinh chi phí.

## Tổng kết bốn tuần

Phần rà soát dự kiến ngày 01/01/2027 được thực hiện trước vào 31/12/2026. Nhật ký có 26 dòng công việc, tổng **33 giờ 35 phút**. Không cộng thêm 45 phút dự kiến cho 01/01.

| Nhật ký | Thời lượng đã ghi | Minh chứng chính |
|---|---:|---|
| [Tuần 1](../../../work/Tuan-1.md) | 8 giờ 30 phút | [Kiến trúc](../tuan-1/kien-truc.md), [CodeCommit và S3](../tuan-1/codecommit-s3.jpg), [EC2 và EBS](../tuan-1/ec2-ebs.jpg), [trạng thái 5 máy](../tuan-1/agent-ec2-stopped.jpg) và [baseline](../tuan-1/baseline-tuan-1.md). |
| [Tuần 2](../../../work/Tuan-2.md) | 8 giờ 30 phút | [9 lượt Staging](../tuan-2/ket-qua.md) gồm 6 thành công và 3 thất bại. Trong 6 lượt thành công có 3 lượt tự khôi phục. |
| [Tuần 3](../../../work/Tuan-3.md) | 8 giờ 20 phút | [10 deployment và 20 sự kiện](../tuan-3/review-2026-12-24.json). [300 phản hồi HTTP 200](../tuan-3/canary-2026-12-23.csv) gồm 37 Canary và 263 Production. |
| [Tuần 4](../../../work/Tuan-4.md) | 8 giờ 15 phút | [7 deployment và 14 sự kiện ngày 29/12](#bảng-minh-chứng). [300 phản hồi HTTP 200](canary-2026-12-29.csv) gồm 33 Canary và 267 Production. [Video 31/12](#video-demo-ngày-3112) ghi riêng ba lượt Staging. |

## Script đã dùng

[Quản lý ALB và dừng máy](../../../learner/alb29.py) · [Chuẩn bị và đẩy bản phát hành](../../../learner/publish29.py) · [Duyệt, đo lưu lượng và truy vấn CloudWatch](../../../learner/release29.py) · [Thử lỗi và kiểm tra khôi phục](../../../learner/trials29.py)

Ngày 30/12 dùng [script kiểm kê trên CloudShell](../../../learner/review30.py). Để [kiểm tra lại các tệp đã lưu](../../../learner/check-week4.py) tại thư mục gốc của repo, chạy `python learner/check-week4.py`. Bước này chạy cục bộ, không cần mở Lab.
