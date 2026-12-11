# Tuần 2 — Hoàn thiện luồng deploy và pre-deploy gate

## Mục tiêu

Đưa được cùng một revision từ CodeCommit qua Staging bằng CodeDeploy in-place; có app demo, `appspec.yml`, lifecycle hooks, kiểm tra trước cài đặt và automatic rollback.

Theo phản hồi GVHD do Nguyễn Quang Vinh cung cấp, Tuần 1/4 đã được duyệt. Tuần 2 phải có **commit mới, deployment ID và log thực tế cho đủ ba trường hợp trên Staging: thành công, pre-install lỗi, rollback**. Thiếu deployment ID thì ghi **chưa chạy**, kể cả khi đã có code hoặc kiểm tra cục bộ.

**Trạng thái:** các mục dưới đây là kế hoạch đã điều chỉnh, chưa phải công việc đã hoàn thành. Chưa triển khai Tuần 2; chỉ cập nhật worklog và bằng chứng khi có kết quả thực tế.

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
   - Chỉ tạo CodePipeline khi Lab cho phép và phương án service role đã được xác nhận với GVHD theo [baseline Tuần 1](../docs/baseline-tuan-1.md#kiểm-tra-quyền-lab): Source = CodeCommit `main`; deploy action = CodeDeploy/Staging; artifact store = bucket S3 riêng tư cùng region.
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

Từ Tuần 2, cuối mỗi ngày có làm việc, cập nhật nhật ký và tạo ít nhất một commit chứa thay đổi thực tế (code, tài liệu hoặc bằng chứng), với thông điệp nêu việc đã làm. Ghi SHA/link commit để thầy đối chiếu được ngày và nội dung. Dùng ngày UTC+7; chỉ điền giờ do Nguyễn Quang Vinh xác nhận, không phân bổ giờ giả hoặc sửa ngày commit để khớp nhật ký cũ.

Nhật ký hiện chỉ cập nhật ngày **11/12/2026**, tổng cộng **1 giờ thực tế** do Nguyễn Quang Vinh xác nhận. Công việc trong ngày là chuẩn bị tài liệu cục bộ; chưa ghi nhận triển khai AWS mới.

### 1. Nhật ký theo ngày

| Ngày | Công việc | Số giờ | Minh chứng |
|---|---|---:|---|
| 11/12/2026 | 1. Đọc và rà guide Tuần 2; chốt kế hoạch, tài nguyên kế thừa và đường triển khai theo quyền Lab; soạn các câu hỏi cần xác nhận với GVHD về CodePipeline; cập nhật README và worklog. | 1,00 | [Guide Tuần 2](../guide/Tuan-2.md) · [Baseline Tuần 1](../docs/baseline-tuan-1.md) · [README](../README.md) |
| | **Tổng** | **1,00** | |

**Commit ngày 11/12/2026:** chưa tạo; Nguyễn Quang Vinh tự commit/push và bổ sung SHA/link GitHub sau đó. Câu commit gợi ý: `docs: add week 2 guide and preparation worklog for 2026-12-11`.

### 2. Kết quả đạt được

- Đối chiếu [guide Tuần 2](../guide/Tuan-2.md) với yêu cầu triển khai CodeDeploy in-place, pre-deploy gate và automatic rollback. Guide đã có thứ tự chuẩn bị Lab/source, AppSpec/hooks, deployment groups, đóng gói revision, ba tình huống Staging và thu bằng chứng.
- Chốt yêu cầu bằng chứng: mỗi tình huống có commit nguồn, artifact, deployment ID và log; rollback có cả ID gây lỗi, ID phục hồi và health/version của revision tốt. Test cục bộ chưa thay thế bằng chứng triển khai AWS.
- Chốt kế hoạch dự kiến tổng 10 giờ 30 phút, hướng tới hoàn thành Tuần 2 trước khi hết ngày 17/12/2026: chuẩn bị source và hooks → deploy tốt → thử gate lỗi → thử rollback → hoàn thiện bằng chứng/báo cáo. Giờ thực tế cập nhật sau từng buổi, tối thiểu 8 giờ trong tuần.
- Chuẩn bị guide, liên kết Tuần 2 trong README và worklog để commit lên GitHub. Mỗi ngày có làm việc cần ít nhất một commit chứa thay đổi thật; SHA/link được bổ sung sau khi sinh viên tự commit.

#### Tài nguyên kế thừa và giới hạn đã đối chiếu

Các thông tin dưới đây được đối chiếu giữa guide và [baseline Tuần 1](../docs/baseline-tuan-1.md), chưa phải kết quả đọc lại tài nguyên trong phiên AWS mới:

| Hạng mục | Kết luận chuẩn bị ngày 11/12 |
|---|---|
| Region | Dùng duy nhất `us-east-1`. |
| CodeCommit | Repository `cloudcomputing-r2-demo`, nhánh `main`; commit nguồn dùng triển khai phải được đối chiếu với artifact. |
| S3 artifact | Dùng lại bucket riêng tư `cloudcomputing-r2-vinh-20261209-48b359`; giữ Block Public Access và SSE-S3 theo baseline. |
| EC2 Staging | Dùng lại `cc-r2-staging-1` / `i-011eacd0817586d31`; chỉ khởi động khi đến bước thực hành AWS. |
| EC2 Canary/Production | Dùng lại 4 máy theo baseline, giữ dừng trong các thử nghiệm Staging; không thử lỗi trên hai môi trường này. |
| IAM | EC2 dùng `LabInstanceProfile`; CodeDeploy chỉ dùng `LabRole` có sẵn khi quyền cho phép. Không tạo hoặc sửa IAM/trust/policy. |
| Selector deployment group | Dùng `Project=CloudComputing-R2` và `Env` trong hai tag group riêng; kiểm tra đúng instance trước khi deploy. |
| Ứng dụng/mạng | Python, cổng `8080`, `/` hiển thị version, `/health` kiểm tra dịch vụ; kiểm tra localhost qua SSM, chưa mở inbound ra Internet. |
| Quy mô | Kế thừa 5 EC2, 10 vCPU và 50 GiB EBS theo baseline; kiểm kê lại trước khi khởi động/tạo thêm, giữ trong quota Lab. |

#### Quyết định đường triển khai theo quyền Lab

- Chọn phương án chuẩn bị hiện tại: **CodeCommit → đóng gói đúng commit → S3 → CodeDeploy/Staging trực tiếp**, thực hiện khi Lab cho phép các thao tác tương ứng. Ghi đúng đây là deploy thủ công, chưa phải tự động push → deploy.
- Theo baseline, quyền đọc CodeDeploy đã được ghi nhận và trust của `LabRole` có CodeDeploy; quyền PassRole/tạo deployment group vẫn cần kiểm tra ở bước thực hành. Nếu bị chặn, lưu lỗi và dừng phần phụ thuộc quyền đó.
- **Chưa triển khai CodePipeline:** baseline ghi dịch vụ này vắng mặt trong danh sách Lab đã đối chiếu và trust của `LabRole` chưa có principal CodePipeline. Chỉ nối pipeline sau khi có xác nhận GVHD và phương án role hợp lệ trong giới hạn Lab.
- ALB, traffic Canary, promotion và giám sát thuộc các bước sau; ngày 11/12 chỉ chuẩn bị tài liệu và lựa chọn đường triển khai cho Tuần 2.

### 3. Các câu hỏi cần xác nhận với GVHD

1. Learner Lab của môn có cho phép dùng CodePipeline cho đề tài này khi dịch vụ chưa xuất hiện trong danh sách quyền đã đối chiếu không?
2. Nếu được phép, phương án service role có sẵn nào hợp lệ khi `LabRole` chưa có trust cho CodePipeline và quy định cấm tạo/sửa IAM? Nếu chưa có phương án hợp lệ, có tiếp tục bằng deploy trực tiếp không?
3. Nếu CodePipeline bị giới hạn, luồng CodeCommit → S3 → CodeDeploy trực tiếp cùng bằng chứng commit/artifact/deployment/log cần được trình bày thế nào để đánh giá phần Tuần 2 và ghi rõ phần tự động hóa chưa thực hiện?

**Trạng thái trao đổi:** đã soạn câu hỏi; chưa có ghi nhận đã gửi hoặc nhận phản hồi GVHD trong phiên này. Kết quả ngày 11/12 là phần chuẩn bị tài liệu cục bộ; app, hooks và các deployment AWS của Tuần 2 chưa được ghi nhận hoàn thành.

### 4. Link GitHub

- https://github.com/nguyenvinhz/aws-cicd-ec2-fleet

