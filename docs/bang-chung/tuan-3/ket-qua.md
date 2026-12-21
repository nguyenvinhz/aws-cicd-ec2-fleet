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
