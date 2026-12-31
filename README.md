# CI/CD từ CodeCommit đến 5 máy EC2

**Nguyễn Quang Vinh · 24110385** · AWS Academy Learner Lab · `us-east-1`

Dự án triển khai một gói ZIP qua Staging, Canary và Production bằng CodeDeploy. Ngày 29/12/2026, cả **300 yêu cầu** qua Application Load Balancer (ALB) đều trả HTTP 200. Hai ca thử lỗi trên Staging đều tự khôi phục. Ngày 30/12, kết quả được đối chiếu lại với 7 lượt triển khai, 14 sự kiện CloudWatch và 3 ZIP đọc từ S3.

[Video ngày 31/12 · Bảng mốc thời gian](docs/bang-chung/tuan-4/ket-qua.md#video-demo-ngày-3112) · [Bảng kết quả](docs/bang-chung/tuan-4/ket-qua.md) · [Hướng dẫn thực hành](guide/Tuan-4.md) · [Sơ đồ Draw.io](docs/bang-chung/tuan-4/kien-truc-tuan-4.drawio)

Video đính kèm báo cáo dài **8 phút 58 giây**. Ngày 31/12, Staging nhận commit `2e8d05b` từ CodeCommit. Sau khi thử gói lỗi HTTP 503, CodeDeploy tự khôi phục bản `demo-1798732096`. Ở phút 08:00, `/health` trả HTTP 200 với đúng phiên bản trước khi thử lỗi.

![Triển khai qua ba môi trường và chia lưu lượng Canary/Production theo trọng số 10/90](docs/bang-chung/tuan-4/kien-truc-tuan-4.png)

## Kiểm tra kết quả trên máy

Dùng Python 3 và thư viện chuẩn. Mở PowerShell tại thư mục gốc, chạy hai lệnh dưới đây. Trên Linux, dùng `python3` thay cho `python`.

```powershell
python -B -m unittest discover -s tests -v
python -B learner/check-week4.py
```

Lệnh đầu chạy 4 bài kiểm thử HTTP. [Lệnh sau](learner/check-week4.py) đọc JSON và CSV đã lưu, kiểm tra hai lần duyệt, 300 phản hồi, các lượt triển khai và rollback, sự kiện, thông báo SNS, chi phí và tài nguyên. Có thể chạy khi Lab đã đóng. Lần tải ZIP từ AWS được ghi riêng trong [biên bản ngày 30/12](docs/bang-chung/tuan-4/ket-qua.md#đối-chiếu-ngày-3012).

### Chạy ứng dụng

Chạy `python -B app/server.py` trên máy phát triển. Ứng dụng lắng nghe trên cổng 8080. Mở PowerShell thứ hai để thử, sau đó quay về cửa sổ đầu và nhấn `Ctrl+C` để dừng.

```powershell
curl.exe -i http://127.0.0.1:8080/
curl.exe -i http://127.0.0.1:8080/health
```

Trang `/` trả phiên bản. Khi ứng dụng khỏe, `/health` trả HTTP 200, `status=ok` và phiên bản. [Cấu hình trong repo GitHub](app/config.json) là `week3-good-1`. Bản phát hành trên **CodeCommit** là `week4-good-1` ở commit `eeb4eb3`. Sự khác nhau này giúp phân biệt hai nhóm khi đo lưu lượng.

### Kiểm tra các hook

Chạy trong Bash có Python 3 và curl. Chỉ chạy thử bước kiểm tra trước cài đặt trên máy phát triển. Các bước quản lý dịch vụ dành cho EC2 chạy Linux.

```bash
for hook in scripts/*.sh; do bash -n "$hook" || exit 1; done
bash scripts/predeploy-test.sh
```

| Bước trong [AppSpec](appspec.yml) | Việc thực hiện |
|---|---|
| `BeforeInstall` | [predeploy-test.sh](scripts/predeploy-test.sh) kiểm tra cấu hình, cú pháp và chạy test. Khi đạt, [prepare.sh](scripts/prepare.sh) mới dừng dịch vụ cũ. |
| `Install` | CodeDeploy sao chép `app/` vào `/opt/cc-r2-demo`. |
| `AfterInstall` | [install.sh](scripts/install.sh) cài unit và nạp lại cấu hình systemd. |
| `ApplicationStart` | [start.sh](scripts/start.sh) bật và khởi động lại [dịch vụ chạy bằng ec2-user](systemd/cc-r2-demo.service). |
| `ValidateService` | [validate.sh](scripts/validate.sh) gọi `/health` tối đa 15 lần để kiểm tra trạng thái và phiên bản. |

## Triển khai và duyệt từng môi trường

1. **Kiểm kê.** Theo [hướng dẫn Tuần 4](guide/Tuan-4.md), kiểm tra tài khoản, vùng, tag `Project=CloudComputing-R2`, `Owner` và `Env`. CodeDeploy chọn máy theo `Project` và `Env`. Có 1 máy Staging, 2 Canary và 2 Production. EC2 dùng `LabInstanceProfile`, CodeDeploy dùng `LabRole`.
2. **Đóng gói một lần.** [Kiểm kê quyền](docs/bang-chung/tuan-4/kiem-ke-2026-12-28.md#giám-sát-và-đường-triển-khai) cho thấy dự án chưa có pipeline và `LabRole` chưa cho phép CodePipeline đảm nhận vai trò này. Trong bản sao CodeCommit, kiểm tra 5 hook có quyền thực thi `100755`. Trước khi push lên `main`, [chạy watcher trong CloudShell](guide/Tuan-4.md#chạy-watcher-và-lấy-đúng-artifact). [Watcher](learner/watch-staging.py) kiểm tra mỗi 5 giây, tối đa 10 phút. Khi phát hiện commit mới, nó đóng ZIP, tải lên S3 và tạo một lượt Staging. Các script trong `learner/` có thông số riêng của Lab. Đối chiếu ID trước khi chạy lại.
3. **Duyệt Canary.** Xác nhận Staging thành công, 4 bài test đạt, bản mới trả 200, 11 alarm `OK`, 4 target khỏe và SHA-256 khớp. Sau khi duyệt, dùng cùng ZIP cho Canary. CodeDeploy cập nhật từng máy theo `OneAtATime`.
4. **Đo và duyệt Production.** ALB cho phép HTTP 80 từ IP máy đo `/32`. Chỉ ALB được truy cập cổng 8080 qua nhóm bảo mật tạm. Chuyển trọng số Canary/Production từ 0/100 sang 10/90, tắt stickiness. Đếm theo cột `Version` trong [CSV](docs/bang-chung/tuan-4/canary-2026-12-29.csv). Sau 300 HTTP 200, 4 target khỏe và 11 alarm `OK`, [lần duyệt thứ hai](docs/bang-chung/tuan-4/ket-qua.md#quyết-định-duyệt) cho phép triển khai ZIP đó lên Production. Kiểm tra phiên bản rồi trả trọng số về 0/100.

## Khôi phục khi có lỗi

- **Đang đo Canary.** Nếu lỗi, dừng phép đo và giữ bước duyệt Production. Kiểm tra Production còn khỏe trước khi đưa trọng số về 0/100. Nếu cả hai nhóm đều lỗi, kiểm tra tình trạng khôi phục trước khi đổi rule. Đổi trọng số chỉ chuyển lưu lượng. Để thay phiên bản trên máy, triển khai lại ZIP tốt đã xác minh vào đúng nhóm và kiểm tra `/health`.
- **CodeDeploy thất bại hoặc bị alarm dừng.** Mỗi nhóm đã bật tự khôi phục. Kiểm tra ID mới có `creator=codeDeployRollback`, ZIP tốt, kết quả `Succeeded` và phiên bản sau phục hồi. Nếu phải khôi phục thủ công, chọn đúng nhóm, đối chiếu ZIP trên S3 với lần thành công trước, tạo lượt triển khai mới và lưu ID.
- **Hai ca đã thử riêng trên Staging.** `preinstall_fail=true` trả mã 42 trước `Install`. Với `healthy=false`, ứng dụng đã cài nhưng trả HTTP 503 tại `ValidateService`. [Hai cặp ID](docs/bang-chung/tuan-4/ket-qua.md#thử-lỗi-riêng-trên-staging) cho thấy cả hai lần đều khôi phục bản tốt. Canary và Production giữ nguyên.

EventBridge chuyển sự kiện CodeDeploy vào CloudWatch Logs. Alarm lỗi triển khai gửi [hai thông báo SNS](docs/bang-chung/tuan-4/ket-qua.md#cảnh-báo-và-thông-báo). Mười alarm EC2 được gắn riêng vào ba nhóm theo thứ tự 2/4/4.

**[Chi phí cuối đợt](docs/bang-chung/tuan-4/ket-qua.md#chi-phí-cuối-đợt).** Khi bắt đầu quay ngày 31/12, [AWS Academy](docs/bang-chung/tuan-4/budget-video-2026-12-31.png) ghi nhận đã dùng **5,40/50 USD**, còn 44,60 USD. Đây là mốc có minh chứng gần nhất. Sau khi quay, sinh viên xác nhận đã dừng 5 EC2 và End Lab. ALB và các nhóm tạm đã được gỡ từ 29/12. Dự án giữ 50 GiB EBS, mã nguồn, ZIP và log để đối chiếu.

[Tổng kết và minh chứng bốn tuần](docs/bang-chung/tuan-4/ket-qua.md#tổng-kết-bốn-tuần)

## Tài liệu theo tuần

| Tuần | Hướng dẫn và nhật ký | Minh chứng |
|---|---|---|
| 1 · Dựng hạ tầng | [Hướng dẫn](guide/Tuan-1.md) · [Worklog](work/Tuan-1.md) | [Kiến trúc ban đầu](docs/bang-chung/tuan-1/kien-truc.md) · [Tài nguyên và dự toán](docs/bang-chung/tuan-1/baseline-tuan-1.md) · [Kiểm kê](learner/kiem-tra-tuan-1.sh) · [User data](learner/ec2-user-data.sh) |
| 2 · Kiểm thử Staging | [Hướng dẫn](guide/Tuan-2.md) · [Worklog](work/Tuan-2.md) | [Kết quả](docs/bang-chung/tuan-2/ket-qua.md) · [Ảnh Draw.io](docs/bang-chung/tuan-2/staging-tuan-2-drawio.jpg) · [PNG](docs/bang-chung/tuan-2/staging-tuan-2.png) · [Draw.io](docs/bang-chung/tuan-2/staging-tuan-2.drawio) |
| 3 · Canary và giám sát | [Hướng dẫn](guide/Tuan-3.md) · [Worklog](work/Tuan-3.md) | [Triển khai, cân bằng tải và cảnh báo](docs/bang-chung/tuan-3/ket-qua.md) |
| 4 · Demo và đối chiếu | [Hướng dẫn](guide/Tuan-4.md) · [Worklog](work/Tuan-4.md) | [Bảng kết quả](docs/bang-chung/tuan-4/ket-qua.md) · [Log 29/12](docs/bang-chung/tuan-4/demo-2026-12-29.json) · [Đối chiếu 30/12](docs/bang-chung/tuan-4/review-2026-12-30.json) |
