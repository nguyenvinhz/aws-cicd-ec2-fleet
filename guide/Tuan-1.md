# Hướng dẫn Tuần 1 — Thiết kế kiến trúc và dựng nền tảng

Làm theo thứ tự dưới đây để có sơ đồ kiến trúc, CodeCommit repository với nhánh `main`, S3 bucket lưu artifact, EC2 được gắn tag và kết quả kiểm tra CodeDeploy agent. Ghi rõ quyền AWS Learner Lab đã kiểm tra và các bước còn phụ thuộc vào quyền. Kế hoạch gốc nằm trong [Công việc Tuần 1](../work/Tuan-1.md).

## 1. Khởi động Lab và kiểm tra quyền

1. Chọn **Start Lab**, mở AWS Console rồi ghi Account ID, thời điểm bắt đầu và thời gian hết hạn phiên.
2. Hướng dẫn dùng `us-east-1` làm region mẫu. Nếu dự án đã chọn `us-west-2`, thay toàn bộ giá trị `us-east-1` trong các bước dưới đây và dùng đúng region đó suốt dự án.
3. Kiểm tra `LabRole` và `LabInstanceProfile` có sẵn. Dùng `LabInstanceProfile` cho EC2. Service role của CodeDeploy và CodePipeline chỉ dùng `LabRole` nếu dịch vụ được phép assume role và phiên Lab được phép chuyển role cho dịch vụ (`iam:PassRole`). Nếu có quyền đọc, xem **IAM → Roles → LabRole → Trust relationships** để đối chiếu `codedeploy.amazonaws.com` và `codepipeline.amazonaws.com`. Giữ nguyên policy và trust của `LabRole`. Chỉ dùng danh tính và quyền do Lab cấp.
4. Xem tài liệu quyền của Lab và kiểm tra các mục dưới đây. Nếu AWS CloudShell được cấp, mở nó từ phiên Lab tại region đã chọn để chạy các lệnh đọc bằng Bash. Có thể kiểm tra bằng Console khi CloudShell bị giới hạn.

   ```bash
   LAB_REGION=us-east-1
   date -Iseconds
   aws sts get-caller-identity --region "$LAB_REGION" --query Account --output text
   aws codecommit list-repositories --region "$LAB_REGION"
   aws deploy list-applications --region "$LAB_REGION"
   aws codepipeline list-pipelines --region "$LAB_REGION"
   aws elbv2 describe-load-balancers --region "$LAB_REGION"
   aws elbv2 describe-target-groups --region "$LAB_REGION"
   ```

| Hạng mục | Ghi kết quả gì vào `docs/` |
|---|---|
| CodeCommit | Tạo được repository, commit README vào `main`, hoặc mã lỗi ở bước bị chặn. |
| EC2, S3 và CodeDeploy | Quyền tạo EC2 với `LabInstanceProfile`, cấu hình bucket và kết quả cài agent. Ghi mức xác minh quyền dùng `LabRole` cho CodeDeploy. |
| CodePipeline | Quyền đọc, thông tin về quyền tạo pipeline và khả năng dùng `LabRole`. Nếu mới chạy lệnh liệt kê, ghi **đã xác nhận quyền đọc, quyền tạo chưa xác minh**. |
| ALB và target groups | Quyền đọc, thông tin về quyền tạo ALB và hai target group, VPC và hai subnet ở hai Availability Zone. Nếu mới chạy lệnh liệt kê, ghi **đã xác nhận quyền đọc, quyền tạo chưa xác minh**. |

Nếu gặp `AccessDenied`, `UnauthorizedOperation` hoặc lỗi assume role, lưu tên thao tác, thông báo lỗi đã rà soát, thời gian, Account ID và region. Dừng bước phụ thuộc vào quyền đó và báo GVHD Huỳnh Xuân Phụng. Ví dụ, vẫn có thể hoàn thành sơ đồ, S3 và EC2 nếu riêng CodePipeline bị chặn. [Service role của CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/pipelines-create-service-role.html) · [Service role của CodeDeploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/getting-started-create-service-role.html)

## 2. Chốt ứng dụng demo và vẽ sơ đồ

Chọn một web app nhỏ, ví dụ Python, dùng cổng `8080`. Trang `/` hiển thị version hoặc commit đang phục vụ. Endpoint `/health` trả HTTP 200 khi ứng dụng sẵn sàng. Ghi giao diện dự kiến này vào README để tuần sau viết app và test hook theo cùng quy ước.

Lưu sơ đồ kiến trúc vào `docs/kien-truc.md`. Có thể dùng Mermaid dưới đây và cập nhật các mục phụ thuộc quyền theo kết quả kiểm tra Lab.

```mermaid
flowchart TD
    Git["Git push"] --> CC["CodeCommit · main"]
    CC --> CP["CodePipeline · Source"]
    CP -->|"Ghi artifact của commit"| S3["S3 · Artifact riêng tư"]
    S3 -->|"Đọc cùng revision"| STG["CodeDeploy · Staging in-place · BeforeInstall test"]
    STG -->|"Deploy và health đạt"| OK1["Duyệt kết quả Staging"]
    OK1 --> CAN["CodeDeploy · Canary in-place"]
    CAN -->|"Target khỏe"| CHECK["Quan sát ALB · Canary 10% / Production 90%"]
    CHECK -->|"Chỉ số đạt và đã duyệt"| PROD["CodeDeploy · Production in-place"]
    PROD -->|"Deploy và health đạt"| DONE["ALB · Production 100%"]
    STG -->|"Deploy lỗi và có bản tốt trước đó"| ROLLBACK["CodeDeploy · Quay về revision tốt"]
    CHECK -->|"Health hoặc alarm lỗi"| RESET["ALB · Canary 0% và dừng duyệt"]
    CLIENT["Client demo"] --> ALB["ALB listener"]
    ALB --> TG1["Canary target group · HTTP 8080"]
    ALB --> TG2["Production target group · HTTP 8080"]
    MON["Tín hiệu EC2 và sự kiện CodeDeploy"] --> CW["CloudWatch · Log, dashboard và alarm"]
    CW --> SNS["SNS · Thông báo"]
```

CodeDeploy triển khai in-place vào EC2 theo tag. ALB thực hiện chia lưu lượng theo trọng số giữa hai target group, bắt đầu ở Canary 0% và Production 100%. Cấu hình test trước cài đặt, pipeline Staging và rollback thuộc Tuần 2. Cấu hình phê duyệt, Canary 10/90 và giám sát thuộc Tuần 3. [CodeCommit source action](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html) · [Các kiểu triển khai CodeDeploy](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments.html) · [ALB weighted forward actions](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-action-types.html)

## 3. Tạo CodeCommit repository và nhánh `main`

1. Mở **CodeCommit → Repositories → Create repository**. Dùng tên mẫu `cloudcomputing-r2-demo` và gắn `Project=CloudComputing-R2`, `Owner=NguyenQuangVinh` (hoặc MSSV).
2. Trong repository mới, dùng **Add file → Create file** để tạo `README.md`. Chọn hoặc nhập `main` làm nhánh đích. Ghi mục đích app, region, cổng `8080`, kết quả mong đợi ở `/` và `/health`, cùng cách chạy và kiểm tra dự kiến khi app có ở Tuần 2.
3. Nếu Console chưa có nút tạo file cho repository trống và CLI đã được cấp quyền, tạo `README.md` trong một thư mục làm việc riêng rồi chạy lệnh sau. Lệnh dùng để tạo commit đầu tiên trên repository trống.

   ```bash
   aws codecommit put-file --repository-name cloudcomputing-r2-demo \
     --branch-name main --file-path README.md --file-content fileb://README.md \
     --commit-message "Add week 1 project README" --region "$LAB_REGION"
   ```

4. Kiểm tra Console hiển thị nhánh `main`, README và commit ID. Lưu commit ID vào baseline. Khi cần clone hoặc push trong Tuần 2, dùng `git-remote-codecommit` với danh tính tạm thời do Lab cấp.

[Tạo file trong CodeCommit](https://docs.aws.amazon.com/codecommit/latest/userguide/how-to-create-file.html) · [AWS CLI put-file](https://docs.aws.amazon.com/cli/latest/reference/codecommit/put-file.html) · [Kết nối Git với thông tin xác thực tạm thời](https://docs.aws.amazon.com/codecommit/latest/userguide/setting-up-git-remote-codecommit.html)

## 4. Tạo S3 bucket cho artifact

1. Mở **S3 → General purpose buckets → Create bucket**. Chọn region của dự án và tên duy nhất, ví dụ `cloudcomputing-r2-<mssv>-<hau-to>`. Thay các phần trong dấu `< >` trước khi tạo.
2. Giữ **Block all public access**, **Bucket owner enforced** và **SSE-S3** cho mã hóa mặc định. Gắn tag `Project` và `Owner`.
3. Kiểm tra **Permissions**, **Properties** và tag của bucket. Ghi tên bucket và region vào `docs/`. Tuần 2 kiểm tra CodePipeline có thể ghi artifact và EC2 có thể đọc artifact bằng quyền của Lab. [Mã hóa SSE-S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingServerSideEncryption.html)

## 5. Dựng EC2 và kiểm tra CodeDeploy agent

### Chọn mạng và tạo instance

1. Dùng VPC có sẵn phù hợp của Lab. Chọn subnet có đường HTTPS ra S3 và endpoint CodeDeploy bằng đường mạng Lab cho phép. Nếu dự kiến dùng ALB, ghi hai subnet thuộc hai Availability Zone trong cùng VPC và chọn sơ đồ đặt các target Canary/Production tương ứng.
2. Chọn **EC2 → Instances → Launch instances**. Tạo Staging trước để xác minh cấu hình. Sau khi kiểm tra xong, dùng cùng cấu hình cho các máy còn lại nếu quota và phiên Lab cho phép.

| Thiết lập | Giá trị mẫu |
|---|---|
| AMI và loại máy | Amazon Linux 2023 x86_64, `t3.micro` nếu được Lab cho phép. |
| IAM instance profile | `LabInstanceProfile` trong **Advanced details**. |
| EBS | Root volume `gp3` 10 GiB mỗi máy. Gắn tag dự án cho volume khi tạo. |
| Staging | `cc-r2-staging-1`, `Env=staging`. |
| Canary | `cc-r2-canary-1`, `cc-r2-canary-2`, `Env=canary`. |
| Production | `cc-r2-production-1`, `cc-r2-production-2`, `Env=production`. |
| Tag chung | `Project=CloudComputing-R2`, `Owner=NguyenQuangVinh` hoặc MSSV. Chỉ gắn `Env` lên tài nguyên thuộc một môi trường. |

Cấu hình mẫu đầy đủ là 5 EC2, 10 vCPU và 50 GiB EBS. Trước khi tạo, kiểm tra cả tài nguyên đang có trong Lab để tổng số máy đang chạy tối đa 9, tối đa 32 vCPU và tổng EBS `gp2`/`gp3` tối đa 100 GB. Chọn loại máy trong dải `nano` đến `large`. [Thông số EC2](https://docs.aws.amazon.com/ec2/latest/instancetypes/gp.html)

3. Ưu tiên kết nối bằng **EC2 → Connect → Session Manager** nếu Lab hỗ trợ. Có thể dùng **EC2 Instance Connect** khi Lab cho phép và mạng đã đáp ứng điều kiện kết nối. Với Instance Connect qua Console và IPv4 công khai, chỉ mở TCP 22 từ prefix list `com.amazonaws.<region>.ec2-instance-connect`. Đóng rule khi dùng xong. [Điều kiện kết nối EC2 Instance Connect](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-connect-prerequisites.html)
4. Giữ cổng web của Staging ở phạm vi máy trong tuần này. Khi cấu hình ALB ở Tuần 3, chỉ cho các máy Canary/Production nhận TCP `8080` từ security group của ALB. Giới hạn cổng listener của ALB theo nguồn demo. [Mạng và subnet cho ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html)

### Cài agent trên từng EC2

Đợi EC2 chạy và vượt qua các status check. Trong shell của từng EC2 Amazon Linux 2023, chạy lần lượt các lệnh sau. Dừng khi một lệnh báo lỗi để kiểm tra trước khi chạy bước tiếp.

```bash
LAB_REGION=us-east-1
sudo dnf install -y wget
agent_install_dir="$(mktemp -d)"
wget -O "$agent_install_dir/install" \
  "https://aws-codedeploy-${LAB_REGION}.s3.${LAB_REGION}.amazonaws.com/latestv2/install"
chmod u+x "$agent_install_dir/install"
sudo "$agent_install_dir/install" auto
sudo systemctl enable --now codedeploy-agent
systemctl is-active codedeploy-agent
sudo systemctl status codedeploy-agent --no-pager
```

- Kết quả cần ghi trên từng máy là instance ID, tag, instance profile và trạng thái agent `active`. Trạng thái này xác nhận tiến trình đang chạy. Ghi kết quả deploy end-to-end sau khi có revision ở Tuần 2.
- Nếu cài hoặc khởi động lỗi, kiểm tra region trong URL, DNS, đường HTTPS ra S3 và endpoint CodeDeploy, instance profile, rồi xem `sudo journalctl -u codedeploy-agent -n 50 --no-pager`. Chỉ lưu các dòng log cần làm bằng chứng. [Cài agent trên Amazon Linux](https://docs.aws.amazon.com/codedeploy/latest/userguide/codedeploy-agent-operations-install-linux.html)
- Ghi tên CodeDeploy application dự kiến `cloudcomputing-r2-demo`, compute platform **EC2/On-Premises**, kiểu **In-place**, và ba deployment group `staging`, `canary`, `production`. Khi dựng group ở Tuần 2, đặt `Project` và `Env` vào **hai tag group riêng** để EC2 phải khớp cả hai điều kiện. [Cách CodeDeploy kết hợp tag group](https://docs.aws.amazon.com/codedeploy/latest/userguide/instances-tagging.html)

## 6. Lưu baseline, bằng chứng và dừng tài nguyên

1. Lưu sơ đồ vào `docs/kien-truc.md` và lập `docs/baseline-tuan-1.md` với region, kết luận quyền, ước tính chi phí và danh sách tài nguyên. Điền theo kết quả thực tế.

   | Tài nguyên | Tên/ID | Region/AZ | Loại và kích thước | Tag | Trạng thái / bằng chứng |
   |---|---|---|---|---|---|
   | CodeCommit |  |  | Nhánh và commit ID |  |  |
   | S3 artifact |  |  | SSE-S3, Block Public Access |  |  |
   | EC2/EBS (mỗi máy một dòng) |  |  | Loại máy, vCPU, loại và dung lượng EBS |  |  |

2. Ước tính theo region và số giờ chạy dự kiến của từng EC2, dung lượng EBS giữ lại, dung lượng và request S3. Tính thêm ALB và các dịch vụ dùng ở tuần sau nếu có trong kiến trúc. Ghi ngày tra giá, giả định và tổng ước tính. Đối chiếu số thực tế trong Lab nếu xem được. [AWS Pricing Calculator](https://calculator.aws/)
3. Chụp bằng chứng nhánh `main` và commit, cấu hình S3, danh sách EC2 với tag/profile, trạng thái agent trên từng máy và lỗi quyền nếu có. Bố trí để Account ID, region và thời gian xuất hiện trong ảnh, ví dụ giữ thanh AWS Console và đồng hồ hiển thị hoặc dùng kết quả lệnh định danh kèm mốc giờ. Loại thông tin xác thực, khóa riêng, mật khẩu, email và URL xác nhận SNS khỏi ảnh, log và Git.
4. Bổ sung vào worklog Tuần 1 các buổi đã làm, thời lượng thực tế và bằng chứng tương ứng. Nguyễn Quang Vinh ghi tối thiểu 8 giờ thực làm trong tuần. [Worklog Tuần 1](../work/Tuan-1.md#worklog-tuần-1)
5. Cuối buổi, lưu bằng chứng rồi dừng EC2 của dự án. Xóa tài nguyên tính phí không còn dùng sau khi kiểm tra ID và tag `Project`/`Owner`. EBS giữ lại vẫn tính phí khi EC2 đã dừng. Ghi trạng thái cuối buổi và tài nguyên cần giữ cho Tuần 2.

## Checklist hoàn thành Tuần 1

- [x] Có [sơ đồ commit → artifact → deploy](../docs/kien-truc.md), các gate, hai target group, giám sát và hướng rollback.
- [x] CodeCommit có `main`, README và commit ID. S3 cùng region, bật Block Public Access và SSE-S3, có tag dự án. [Bằng chứng CodeCommit và S3](../docs/bang-chung/codecommit-s3.jpg)
- [x] Có danh sách EC2/EBS, tag theo môi trường và `LabInstanceProfile`. CodeDeploy agent trả `active` trên cả 5 máy. [Bằng chứng EC2/EBS](../docs/bang-chung/ec2-ebs.jpg) · [Bằng chứng agent](../docs/bang-chung/agent-ec2-stopped.jpg)
- [x] Có [kết luận về quyền CodePipeline và ALB](../docs/baseline-tuan-1.md#kiểm-tra-quyền-lab), ghi rõ quyền đọc đã xác minh và các quyền tạo cần xác nhận.
- [x] Có [baseline và dự toán](../docs/baseline-tuan-1.md), [worklog 8 giờ 30 phút](../work/Tuan-1.md#worklog-tuần-1) và bằng chứng cả 5 EC2 đã dừng cuối buổi.
