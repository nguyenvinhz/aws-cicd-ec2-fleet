# Kết quả triển khai Tuần 3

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

Codex thực hiện qua CloudShell theo yêu cầu của Nguyễn Quang Vinh. Thời gian dưới đây theo UTC+7. Cả 11 alarm đều `OK` trước mỗi lần triển khai.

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
| 22:25:21 | `d-K29NB0GIN` | CodeDeploy tự rollback thành công. Máy `i-011eacd0817586d31` trả HTTP 200 với `week2-good-2`. | [Log rollback](staging-2026-12-22.json) |
| 22:42:21 | `d-T6F4B0GIN` | `Succeeded` sau khoảng 7 giây. Alarm EC2 đã gửi SNS nhưng không dừng được deployment. | [Log](staging-2026-12-22.json) |
| 22:48:11 | `d-TK22M3GIN` | `Stopped` do `ALARM_ACTIVE`. CodeDeploy bỏ qua cả 7 bước trên máy, gồm `Install`. | [Ảnh](alarm-2026-12-22.jpg) · [Thư SNS](sns-alarm-2026-12-22.jpg) |
| 22:48:13 | `d-8QRVJPFIN` | Rollback tự động `Failed` với mã `NO_INSTANCES`. Máy vẫn chạy bản tốt, không có máy cần cài lại. | [Log rollback](alarm-2026-12-22.json) |

**Cảnh báo sau lỗi triển khai.** CloudWatch Logs ghi `FAILURE` cho `d-6RZOFNFIN` và `SUCCESS` cho `d-K29NB0GIN`. Metric `DeploymentFailures` ghi 1 lỗi lúc 22:25. Lúc 22:26:58, `cc-r2-deployment-failures` chuyển từ `OK` sang `ALARM`. [Thư SNS](sns-2026-12-22.jpg) ghi 15:26:58 UTC, khớp lịch sử alarm. Trên [dashboard](dashboard-2026-12-22.jpg), alarm lỗi triển khai màu đỏ, hai alarm EC2 Staging màu xanh. Bốn máy đã dừng nên tám alarm còn lại thiếu dữ liệu.

**Dừng bằng alarm EC2.** Sau lần thử trên ZIP gốc `1797518652356050071.zip`, [script thử lại](../../../learner/retry-staging-alarm.py) thêm lệnh chờ 90 giây ở cuối `BeforeInstall` trong bản sao `20261222T224612-alarm.zip`. Lúc 22:47:54, script mô phỏng alarm `Instance` của Staging. CodeDeploy dừng trước khi chạy hook. Bản `week2-good-2` vẫn trả HTTP 200. Alarm EC2 tự về `OK` lúc 22:49:29. [Log lần hai](alarm-2026-12-22.json) ghi riêng lỗi rollback lúc 22:48 và 10 sự kiện Logs Insights của 5 deployment.

**Cuối buổi.** Staging tăng từ 9 lên 14 lượt. Canary và Production vẫn chỉ có `d-TNNZYOJHN` và `d-X3R53LJHN`. Cả 5 EC2 đã `stopped` lúc 22:50:58 theo `shutdown.instanceStates` trong log lần hai.
