# Tuần 2 — Hoàn thiện luồng deploy và pre-deploy gate

## Mục tiêu

Đưa được cùng một revision từ CodeCommit qua staging bằng CodeDeploy in-place; có `appspec.yml`, lifecycle hooks, kiểm tra trước cài đặt, rollback và bằng chứng deployment thành công lẫn deployment bị chặn do test lỗi.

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
   - Nếu quyền Lab cho phép, tạo CodePipeline: Source = CodeCommit `main`; deploy action = CodeDeploy/Staging; artifact store = bucket S3 riêng tư cùng region.
   - Không tạo IAM role/service role mới nếu quy định Lab cấm. Dùng role Lab có sẵn nếu được phép; nếu CodePipeline không thể assume LabRole, ghi lại lỗi và báo GVHD thay vì tự mở rộng quyền.
   - Ở tuần này chỉ nối pipeline tới Staging. Thêm manual approval và Production sau khi staging đã kiểm chứng ở tuần 3.
   - Mỗi bản phát hành lưu commit ID, pipeline execution ID, S3 artifact key/version (nếu có) và CodeDeploy deployment ID để chứng minh đã thử đúng revision.

5. **Chạy và ghi bằng chứng cho ba tình huống**
   - **Thành công:** push revision hợp lệ; xác nhận pipeline chạy, hooks thành công, ứng dụng hiển thị version mới và `/health` trả kết quả tốt.
   - **Pre-deploy gate chặn:** trên nhánh demo riêng, thêm test có kết quả thất bại rõ ràng; push để pipeline chạy. Xác nhận hook dừng deployment trước khi cài, deployment Staging thất bại, production không được gọi. Lưu log hook, trạng thái pipeline/deployment và commit gây lỗi. Sau đó revert/fix nhánh demo.
   - **Rollback:** từ một bản Staging đang tốt, triển khai bản demo làm `ValidateService` thất bại hoặc lỗi ứng dụng có kiểm soát. Xác nhận CodeDeploy tự rollback về revision trước và health/version trở lại tốt. Không tạo lỗi trên deployment group Production.
   - Không sửa test để “báo pass” khi lỗi; không tuyên bố rollback thành công nếu chưa nhìn thấy deployment rollback và app version đã phục hồi.

## Đầu ra và tiêu chí hoàn thành

- Repository chứa `appspec.yml`, hook scripts, app demo và README hướng dẫn.
- Pipeline tự khởi chạy từ commit nếu CodePipeline được Lab cho phép; nếu không, lưu bằng chứng giới hạn và quyết định đã trao đổi với GVHD.
- Một deployment Staging thành công; một deployment Staging bị chặn bởi test; một rollback có bằng chứng.
- Pipeline/CodeDeploy thể hiện commit/revision tương ứng; production chưa nhận revision lỗi.
- Worklog tuần 2 của Nguyễn Quang Vinh (tối thiểu 8 giờ trong tuần) và ảnh/log evidence đã lưu trong repository hoặc thư mục nộp bài.

## Worklog tuần 2

| Ngày | Sinh viên | Công việc đã làm | Giờ thực tế | Bằng chứng/commit |
|---|---|---|---:|---|
|  | Nguyễn Quang Vinh |  |  |  |

