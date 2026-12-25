# Kết quả triển khai Tuần 3

## Rà soát ngày 25/12/2026

Đã kiểm tra 12 ảnh, 7 tệp JSON và CSV của Tuần 3. Cả 10 deployment có ảnh và log tương ứng. CSV ghi đủ 300 phản hồi HTTP 200 trong 311,558 giây, gồm 37 từ Canary và 263 từ Production. Hai lần duyệt đều có thời điểm, điều kiện và deployment ID trong [log triển khai](alb-2026-12-23.json). AWS Academy hiển thị phiên Lab đã kết thúc lúc kiểm tra ngày 25/12.

| Commit nguồn trên CodeCommit | Gói ZIP | Deployment ID trong Tuần 3 |
|---|---|---|
| `7a766fe6bb9f` | `1797518652356050071.zip` | `d-TNNZYOJHN`, `d-X3R53LJHN`, `d-K29NB0GIN`, `d-T6F4B0GIN`, `d-8QRVJPFIN` |
| `7a766fe6bb9f` | Bản sao thử mã 42 · `20261222T222416-exit42.zip` | `d-6RZOFNFIN` |
| `7a766fe6bb9f` | Bản sao thử alarm · `20261222T224612-alarm.zip` | `d-TK22M3GIN` |
| `ab159a5a8c23` | `1797987911332341325.zip` | `d-CZATGAPIN`, `d-FE01T5PIN`, `d-NKY372QIN` |

[Bản đối chiếu từ AWS ngày 24/12](review-2026-12-24.json) lưu đường dẫn đầy đủ, SHA-256 của từng ZIP, thời điểm của 20 sự kiện CloudWatch và trạng thái đã dừng của cả 5 EC2.

## Đối chiếu ngày 24/12/2026

[Ảnh CodeDeploy](review-2026-12-24.jpg) · [Log đối chiếu AWS](review-2026-12-24.json) · [Dashboard](monitoring-2026-12-20.jpg) · [Cấu hình giám sát](monitoring-2026-12-20.json)

Từ 19 đến 24/12, CodeDeploy ghi nhận **10 lượt triển khai** thuộc dự án, gồm cả hai lượt rollback. Cả 10 ID đều khớp với log từng ngày về nhóm, thời điểm bắt đầu và kết thúc, trạng thái và đường dẫn ZIP. CloudWatch ghi đủ 20 sự kiện, mỗi ID có một `START` và một kết quả cuối. Lượt Staging `d-HE7KAR4FN` ngày 17/12 là mốc đối chiếu của Tuần 2.

| Ngày | Phạm vi | Succeeded | Failed | Stopped | Sự kiện |
|---|---|---:|---:|---:|---:|
| [21/12](#bản-nền-ngày-21122026) | Bản nền trên Canary và Production | 2 | 0 | 0 | 4 |
| [22/12](#kiểm-tra-staging-ngày-22122026) | Thử lỗi và rollback trên Staging | 2 | 2 | 1 | 10 |
| [23/12](#chia-lưu-lượng-ngày-23122026) | Phát hành `week3-good-1` qua cả ba nhóm | 3 | 0 | 0 | 6 |
| **Tổng** | **10 lượt** | **7** | **2** | **1** | **20** |

Hai lượt `Failed` đều trên Staging. `d-6RZOFNFIN` bị chặn với mã 42 và rollback `d-K29NB0GIN` thành công. Sau khi alarm dừng `d-TK22M3GIN`, rollback `d-8QRVJPFIN` báo `NO_INSTANCES` vì máy vẫn chạy bản tốt.

Ngày 24/12, CloudShell đọc lại 4 ZIP từ S3. SHA-256 của bản nền, hai bản thử lỗi và bản phát hành đều khớp log gốc. Không có deployment mới trong ngày. Khi kiểm kê, ALB, hai target group và hai security group tạm đều đã được xóa. Cả 5 EC2 đã `stopped` lúc 14:30:56 (UTC+7).

## Bản nền ngày 21/12/2026

Canary và Production cài lần đầu bản `week2-good-2` đã qua [Staging ngày 17/12](../tuan-2/staging-2026-12-17.json). Cả 5 EC2 tại `us-east-1` trả HTTP 200 với `status=ok` và đúng phiên bản khi kiểm tra lại qua SSM.

| Nhóm | Deployment ID | Kết quả | Rollback | Minh chứng |
|---|---|---|---|---|
| Staging · 17/12 | `d-HE7KAR4FN` | Succeeded · 1/1 | — | [Ảnh](../tuan-2/staging-2026-12-17.jpg) · [Log](../tuan-2/staging-2026-12-17.json) |
| Canary · 21/12 | `d-TNNZYOJHN` | Succeeded · 2/2 | — | [Ảnh](canary-2026-12-21.jpg) · [Log](baseline-2026-12-21.json) |
| Production · 21/12 | `d-X3R53LJHN` | Succeeded · 2/2 | — | [Ảnh](production-2026-12-21.jpg) · [Log](baseline-2026-12-21.json) |

Ba nhóm dùng chung commit CodeCommit `7a766fe6bb9ffc3e33e9fa5738bbe30785f50f3f` và gói `1797518652356050071.zip` trên S3. SHA-256 của ZIP khớp bản đã lưu ngày 17/12.

```text
07c6f87c821c27f65db1e9669e04197dfa0c63f3a21c9c7b9534509aee28fffb
```

### Kiểm tra trước khi triển khai

Em dùng `week2-good-2` làm bản nền cho Canary và Production. Hai lần duyệt được thực hiện qua CloudShell khi cả 11 alarm đều `OK`. Bảng ghi thời điểm theo UTC+7.

| Thời điểm | Chuyển nhóm | Căn cứ |
|---|---|---|
| 13:56:03 | Staging → Canary | `d-HE7KAR4FN` qua 4/4 bài test và `ValidateService`. Staging trả HTTP 200 đúng bản nền. |
| 13:58:40 | Canary → Production | Cả hai máy của `d-TNNZYOJHN` qua `BeforeInstall`, `ValidateService` và trả HTTP 200 đúng bản nền. |

[Log ngày 21/12](baseline-2026-12-21.json) lưu các hook theo từng máy, kết quả gọi `/health` và các sự kiện `START`, `SUCCESS` của hai deployment mới trong CloudWatch Logs. Lịch sử Staging giữ nguyên 9 lượt. Cả 5 EC2 đã dừng lúc 14:03:36.

## Kiểm tra Staging ngày 22/12/2026

[Script CloudShell](../../../learner/verify-staging.py) kiểm tra bản nền của `d-HE7KAR4FN`, sau đó chỉ bật `preinstall_fail` trên bản sao `20261222T222416-exit42.zip`. Nhánh `main` trên CodeCommit vẫn ở `7a766fe6`. [Kiểm thử cục bộ](predeploy-local-2026-12-22.json) cho kết quả mã 42 với bản lỗi và mã 0 với bản tốt.

| Giờ UTC+7 | Deployment ID | Kết quả trên Staging | Minh chứng |
|---|---|---|---|
| 22:25:13 | `d-6RZOFNFIN` | `Failed` tại `BeforeInstall`. Script trả mã 42, `Install` bị bỏ qua. | [Ảnh](staging-2026-12-22.jpg) · [Log](staging-2026-12-22.json) |
| 22:25:21 | `d-K29NB0GIN` | CodeDeploy tự rollback thành công. Máy `i-011eacd0817586d31` trả HTTP 200 với `week2-good-2`. | [Ảnh](staging-2026-12-22.jpg) · [Log rollback](staging-2026-12-22.json) |
| 22:42:21 | `d-T6F4B0GIN` | `Succeeded` sau khoảng 7 giây. Mô phỏng alarm lần đầu chưa dừng được deployment. | [Ảnh đối chiếu](review-2026-12-24.jpg) · [Log](staging-2026-12-22.json) |
| 22:48:11 | `d-TK22M3GIN` | `Stopped` do `ALARM_ACTIVE`. CodeDeploy bỏ qua cả 7 bước trên máy, gồm `Install`. | [Ảnh](alarm-2026-12-22.jpg) · [Log](alarm-2026-12-22.json) · [Thư SNS](sns-alarm-2026-12-22.jpg) |
| 22:48:13 | `d-8QRVJPFIN` | Rollback tự động `Failed` với mã `NO_INSTANCES`. Máy vẫn chạy bản tốt, không có máy cần cài lại. | [Ảnh](alarm-2026-12-22.jpg) · [Log rollback](alarm-2026-12-22.json) |

**Cảnh báo sau lỗi triển khai.** CloudWatch Logs ghi `FAILURE` cho `d-6RZOFNFIN` và `SUCCESS` cho `d-K29NB0GIN`. Metric `DeploymentFailures` ghi 1 lỗi lúc 22:25. Lúc 22:26:58, `cc-r2-deployment-failures` chuyển từ `OK` sang `ALARM`. [Thư SNS](sns-2026-12-22.jpg) ghi 15:26:58 UTC, khớp lịch sử alarm. Trên [dashboard](dashboard-2026-12-22.jpg), alarm lỗi triển khai màu đỏ, hai alarm EC2 Staging màu xanh. Bốn máy đã dừng nên tám alarm còn lại thiếu dữ liệu.

**Dừng bằng alarm EC2.** Sau lần thử trên ZIP gốc `1797518652356050071.zip`, [script thử lại](../../../learner/retry-staging-alarm.py) thêm lệnh chờ 90 giây ở cuối `BeforeInstall` trong bản sao `20261222T224612-alarm.zip`. Lúc 22:47:54, script mô phỏng alarm `Instance` của Staging. CodeDeploy dừng trước khi chạy hook. Bản `week2-good-2` vẫn trả HTTP 200. Alarm EC2 tự về `OK` lúc 22:49:29. [Log lần hai](alarm-2026-12-22.json) ghi riêng lỗi rollback lúc 22:48 và 10 sự kiện Logs Insights của 5 deployment.

**Cuối buổi.** Staging tăng từ 9 lên 14 lượt. Canary và Production vẫn chỉ có `d-TNNZYOJHN` và `d-X3R53LJHN`. Cả 5 EC2 đã `stopped` lúc 22:50:58 theo `shutdown.instanceStates` trong log lần hai.

## Chia lưu lượng ngày 23/12/2026

Cả ba nhóm dùng commit CodeCommit `ab159a5a8c23e4430882e4d69401802f49abb18c` và cùng gói `1797987911332341325.zip`. SHA-256 khớp giữa log của [watcher](../../../learner/watch-staging.py) và bản tải lại từ S3 trước mỗi lần duyệt.

```text
0a848bd994b34fc701873bd1416af1a2dbcc03898b164a69b72dd305115541ef
```

| Nhóm | Deployment ID | Kết quả | Rollback | Ảnh ALB · Canary/Production | Log |
|---|---|---|---|---|---|
| Staging | `d-CZATGAPIN` | Succeeded · 1/1 | — | [0/100 trước khi chia](alb-before-2026-12-23.jpg) | [JSON](alb-2026-12-23.json) |
| Canary | `d-FE01T5PIN` | Succeeded · 2/2 | — | [10/90 khi đo](alb-canary-2026-12-23.jpg) | [JSON](alb-2026-12-23.json) |
| Production | `d-NKY372QIN` | Succeeded · 2/2 | — | [0/100 sau khi cập nhật](alb-after-2026-12-23.jpg) | [JSON](alb-2026-12-23.json) |

### Hai lần duyệt

Em xác nhận phạm vi thử nghiệm ALB và yêu cầu đo lưu lượng Canary trước khi triển khai lên Production. Hai lần duyệt được thực hiện qua CloudShell khi cả 4 target đều `healthy` và 11 alarm đều `OK`. Thời điểm trong bảng dùng UTC+7. [Log hai lần duyệt](alb-2026-12-23.json)

| Giờ | Quyết định | Căn cứ |
|---|---|---|
| 08:06:28 | Staging → Canary | `d-CZATGAPIN` qua các hook, 4/4 bài test đạt. Staging trả HTTP 200 với `week3-good-1`. Canary vẫn nhận 0%. |
| 08:15:22 | Canary → Production | Cả hai máy của `d-FE01T5PIN` chạy bản mới. Mẫu đo có cả hai phiên bản, không có lỗi. Bản Production trước khi duyệt là `d-X3R53LJHN`. |

**Đo qua ALB.** Lần đầu gọi `/health` gặp lỗi phân giải DNS. Khi thử lại, ALB trả HTTP 200 với `week2-good-2` trước khi chia lưu lượng. Từ 08:09:49 đến 08:15:01, CloudShell gửi [300 yêu cầu](canary-2026-12-23.csv) trong 311,558 giây. Cả 300 đều trả HTTP 200 và `status=ok`. Với trọng số 10/90 và stickiness tắt, Canary trả `week3-good-1` 37 lần (12,33%), Production trả `week2-good-2` 263 lần (87,67%). Trọng số là tỷ lệ phân phối dự kiến nên số phản hồi có thể lệch trong một mẫu hữu hạn.

**Sau khi triển khai.** Cả 5 máy trả HTTP 200 với `week3-good-1`. Rule của ALB xác nhận Canary 0%, Production 100%. [Log AWS](alb-2026-12-23.json) lưu từng hook, 31 lần kiểm tra target và alarm, hai lần duyệt và các sự kiện `START`, `SUCCESS` của cả ba deployment.

**Cuối buổi.** CodeDeploy vẫn lưu tên target group sau khi tắt điều phối nên cần đặt `targetGroupInfoList` về danh sách rỗng. Lần xóa đầu báo `ResourceInUse`, lần thử lại thành công sau khi AWS giải phóng listener. Đã gỡ tích hợp ALB khỏi hai nhóm CodeDeploy, xóa ALB, hai target group và hai security group tạm. Cả 5 EC2 chỉ còn nhóm bảo mật gốc và đều `stopped` lúc 08:21:11 theo `shutdown.time`. EBS (50 GiB), ZIP trên S3 và log CloudWatch vẫn được giữ, có thể phát sinh phí lưu trữ.
