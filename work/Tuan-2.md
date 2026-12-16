# Tuần 2 — Hoàn thiện luồng deploy và pre-deploy gate

## Mục tiêu

Đưa được cùng một revision từ CodeCommit qua Staging bằng CodeDeploy in-place; có app demo, `appspec.yml`, lifecycle hooks, kiểm tra trước cài đặt và automatic rollback.

Tuần 1/4 đã được duyệt. Tuần 2 phải có **commit mới, deployment ID và log thực tế cho đủ ba trường hợp trên Staging: thành công, pre-install lỗi, rollback**. Thiếu deployment ID thì ghi **chưa chạy**, kể cả khi đã có code hoặc kiểm tra cục bộ.

**Đến 16/12/2026**, cả ba tình huống Staging đã được kiểm chứng. CodeDeploy triển khai bản tốt, chặn lỗi tại `BeforeInstall` và tự khôi phục bản tốt khi `ValidateService` gặp HTTP 503. [Kết quả và bằng chứng A, B, C](../docs/bang-chung/tuan-2/ket-qua.md).

## Công việc và cách thực hiện

1. **Tạo cấu trúc source có thể đóng gói**

   Ví dụ:

   ```text
   app/                 # nội dung ứng dụng demo
   scripts/
     predeploy-test.sh  # kiểm tra trước khi cài
     install.sh
     start.sh
     validate.sh        # kiểm tra health sau khi chạy
   appspec.yml
   README.md
   ```

   - Dùng một app nhỏ có phiên bản nhìn thấy được và endpoint `/health`.
   - `predeploy-test.sh` kiểm tra cấu hình, file cần thiết và test cục bộ; trả mã khác 0 ngay khi có lỗi. Không dùng `eval`, không tải/chạy script lạ, không ghi credential ra log.
   - Các script phải có log dễ đọc, xử lý lỗi rõ ràng và có thể chạy lại an toàn. Trên Linux, lưu executable bit cho hook scripts trong Git.

2. **Viết `appspec.yml` và lifecycle hooks**
   - Chọn `os: linux` nếu AMI Linux; khai báo rõ file cần copy, đích cài, quyền file và script hook.
   - Đặt pre-deploy test tại lifecycle event chạy trước bước cài/thay file (ví dụ `BeforeInstall`). Đặt kiểm tra dịch vụ/health ở hook cuối (ví dụ `ValidateService`).
   - Đặt timeout hợp lý cho từng hook; mọi exit code khác 0 phải làm deployment thất bại. Thử script cục bộ trước khi tạo revision.
   - Không cho hook sửa firewall, IAM, userdata hoặc xóa dữ liệu ngoài thư mục ứng dụng.

3. **Tạo CodeDeploy application và các deployment group**
   - Compute platform: EC2/On-Premises; deployment type: **In-place**.
   - Tạo các group `staging`, `canary`, `production`, chọn EC2 bằng tag `Project` + `Env`; xác nhận đúng instance trước mỗi lần deploy.
   - Gắn CodeDeploy với `LabRole` theo quyền Lab được cấp. Gắn EC2 với `LabInstanceProfile`; agent phải online.
   - Bật automatic rollback khi deployment thất bại. Chỉ dùng deployment group Staging cho thử nghiệm lỗi.

4. **Tự động hóa push → deploy**
   - Chỉ tạo CodePipeline khi Lab cho phép và phương án service role đã được xác nhận với GVHD theo [baseline Tuần 1](../docs/bang-chung/tuan-1/baseline-tuan-1.md#kiểm-tra-quyền-lab): Source = CodeCommit `main`; deploy action = CodeDeploy/Staging; artifact store = bucket S3 riêng tư cùng region.
   - Không tạo IAM role/service role mới nếu quy định Lab cấm. Dùng role Lab có sẵn nếu được phép; nếu CodePipeline không thể assume LabRole, ghi lại lỗi và báo GVHD thay vì tự mở rộng quyền.
   - Ở tuần này chỉ nối pipeline tới Staging. Thêm manual approval và Production sau khi staging đã kiểm chứng ở tuần 3.
   - Mỗi bản phát hành lưu commit ID của source trong CodeCommit, S3 artifact key/version (nếu có), CodeDeploy deployment ID và log để chứng minh đã thử đúng revision. Khi có pipeline, ghi thêm pipeline execution ID.
   - Khi chưa xác nhận được quyền CodePipeline, dừng riêng phần pipeline và báo GVHD; ghi nhận các lần deploy Staging bằng CodeDeploy theo quyền Lab thực tế. Không ghi đã tự động hóa push → deploy khi mới triển khai trực tiếp.

5. **Chạy và ghi bằng chứng cho ba tình huống**
   - **Thành công:** triển khai commit mới hợp lệ vào Staging; lưu deployment ID, trạng thái thành công, log hooks, version/commit ứng dụng và kết quả `/health`. Nếu đã dùng pipeline, lưu thêm execution ID.
   - **Pre-install lỗi:** triển khai commit demo lỗi có kiểm soát vào Staging qua luồng đã được Lab cho phép. Xác nhận `BeforeInstall` trả mã khác 0, deployment thất bại trước khi cài revision lỗi và Production không được gọi. Lưu commit gây lỗi, deployment ID, log hook có thông báo lỗi và exit code. Sau đó revert/fix bằng commit có nội dung rõ ràng.
   - **Rollback:** bắt đầu từ bản Staging tốt đã có bằng chứng; triển khai commit demo làm `ValidateService` thất bại hoặc lỗi ứng dụng có kiểm soát. Lưu **deployment ID gây lỗi và deployment ID của lần rollback**, log, revision tốt được khôi phục và kết quả `/health`/version sau phục hồi. Chỉ kết luận automatic rollback thành công sau khi đã đối chiếu các bằng chứng này. Không tạo lỗi trên deployment group Production.
   - Không sửa test để “báo pass” khi lỗi; không tuyên bố rollback thành công nếu chưa nhìn thấy deployment rollback và app version đã phục hồi.

## Đầu ra và tiêu chí hoàn thành

- Repository chứa `appspec.yml`, hook scripts, app demo và README hướng dẫn.
- Pipeline tự khởi chạy từ commit nếu CodePipeline được Lab cho phép; nếu không, lưu bằng chứng giới hạn và quyết định đã trao đổi với GVHD.
- Đủ ba trường hợp Staging, mỗi trường hợp có commit mới, deployment ID và log; rollback có cả ID gây lỗi và ID phục hồi cùng health/version bản tốt.
- Pipeline/CodeDeploy thể hiện commit/revision tương ứng; production chưa nhận revision lỗi.
- Mỗi ngày làm việc có ít nhất một commit có nội dung mô tả; worklog ghi công việc, giờ thực tế và commit tương ứng (tối thiểu 8 giờ trong tuần).
- Source sơ đồ `.drawio`, ảnh và log bằng chứng được lưu trong repo. Ảnh AWS cần thể hiện Account ID, `us-east-1` và thời gian; loại credential, khóa riêng, mật khẩu, email/SNS URL khỏi bằng chứng trước khi đưa vào Git.

## Worklog Tuần 2

| Ngày | Công việc | Số giờ | Minh chứng |
|---|---|---:|---|
| 11/12/2026 | 1. Đọc và rà guide Tuần 2; lập kế hoạch thực hiện; đối chiếu tài nguyên và quyền Learner Lab từ Tuần 1. | 1,00 | [Guide Tuần 2](../guide/Tuan-2.md) · [Baseline Tuần 1](../docs/bang-chung/tuan-1/baseline-tuan-1.md) |
| 13/12/2026 | 2. Tạo app Python có version và `/health`, viết test HTTP; tạo AppSpec, systemd service và lifecycle hooks; kiểm tra cú pháp, quyền chạy, gate và health/version trên máy và CloudShell. | 2,00 | [Ứng dụng](../app/server.py) · [AppSpec](../appspec.yml) · [Kết quả kiểm tra](../docs/bang-chung/tuan-2/kiem-tra-source-2026-12-13.json) |
| 15/12/2026 | 3. Kiểm tra agent và tạo ba nhóm CodeDeploy. Triển khai bản tốt lên Staging, thử lỗi `BeforeInstall` (exit 42), kiểm tra rollback tự động rồi revert và deploy lại bản tốt. Xác nhận `/health` trả 200 và dừng cả 5 EC2. | 3,00 | [Commit và deployment ID](../docs/bang-chung/tuan-2/ket-qua.md) · [Log AWS](../docs/bang-chung/tuan-2/staging-2026-12-15.json) · [Ảnh CloudShell](../docs/bang-chung/tuan-2/staging-2026-12-15.jpg) |
| 16/12/2026 | 4. Triển khai bản thử lỗi HTTP 503 lên Staging. Kiểm tra `ValidateService` thất bại, đối chiếu ZIP sau rollback và xác nhận `/health` trở lại 200. Revert cấu hình trên CodeCommit và dừng cả 5 EC2. | 1,50 | [Kết quả C](../docs/bang-chung/tuan-2/ket-qua.md) · [Log AWS](../docs/bang-chung/tuan-2/staging-2026-12-16.json) · [Ảnh CloudShell](../docs/bang-chung/tuan-2/staging-2026-12-16.jpg) |
| | **Tổng** | **7,50** | |

