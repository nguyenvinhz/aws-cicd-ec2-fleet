# Tuần 1 — Thiết kế kiến trúc và dựng nền tảng

## Mục tiêu

Chốt được kiến trúc có thể triển khai trong AWS Learner Lab, vẽ sơ đồ, xác nhận quyền của Lab và chuẩn bị repository, S3, EC2, CodeDeploy cùng các tag. Chỉ dùng **một region** trong `us-east-1` hoặc `us-west-2`.

**Bối cảnh nền tảng (theo đề bài):** xây dựng luồng CodeCommit → CodeDeploy (in-place) trên EC2 fleet với `appspec.yml`, lifecycle hooks và demo deploy thành công/thất bại kèm automatic rollback; vòng này bổ sung 4 yêu cầu nâng cao (pre-deploy gate, canary deployment + traffic shift rule, staging-to-prod promotion, observability & alarming). Tài nguyên AWS phải tự triển khai mới hoàn toàn trong phiên Learner Lab của mình.

## Kiến trúc dự kiến

```text
Git push
  → CodeCommit
  → CodePipeline (Source)
  → CodeDeploy: Staging (EC2 có tag Env=staging)
  → Manual Approval sau khi Staging thành công
  → CodeDeploy: Canary (EC2 có tag Env=canary)
  → ALB listener rule: 10% Canary / 90% Production để quan sát
  → CodeDeploy: Production (EC2 có tag Env=production)
  → ALB listener rule: 100% Production

S3: artifact của pipeline
CloudWatch + SNS: log, dashboard, alarm và thông báo
```

CodePipeline là thành phần dự kiến để tự khởi chạy khi có commit; S3 lưu artifact. Canary trên EC2 được mô phỏng bằng một deployment group chỉ nhắm vào nhóm máy Canary và ALB weighted target-group rule. CodeDeploy không có traffic-shifting canary theo phần trăm cho EC2; kiểu canary dựng sẵn dành cho Lambda/ECS. Nếu đề bài không cho phép thêm CodePipeline hoặc ALB, ghi rõ giới hạn và xin giảng viên xác nhận phương án trước khi thay đổi kiến trúc; không gọi triển khai theo từng máy là traffic canary theo phần trăm.

## Công việc và cách thực hiện

1. **Đọc đề và kiểm tra AWS Learner Lab**
   - Ghi lại Account ID, region sẽ dùng, thời gian hết hạn phiên Lab và những service được phép.
   - Kiểm tra `LabRole` và `LabInstanceProfile` có sẵn; không tạo IAM user, role hoặc instance profile mới.
   - Xác nhận có thể dùng CodePipeline với quyền LabRole. Xác nhận ALB và hai target group được phép dùng cho yêu cầu traffic canary. Nếu quyền thiếu, lưu ảnh/thông báo lỗi và hỏi GVHD trước khi triển khai phần phụ thuộc đó.
   - Chốt một ứng dụng demo nhỏ, có trang `/health` và hiển thị `version`/commit để phân biệt bản đang phục vụ.

2. **Vẽ và rà sơ đồ**
   - Vẽ luồng commit, artifact, ba deployment group, ALB, CloudWatch, SNS và chiều quay lui.
   - Đánh dấu đường đi của artifact và cổng mạng cần thiết. Chỉ mở cổng ứng dụng cho nguồn cần demo; không mở SSH hoặc HTTP ra toàn Internet nếu không cần.
   - Ghi rõ các gate: test trong hook trước cài đặt; chỉ duyệt production sau khi Staging thành công; Canary phải qua quan sát traffic trước khi triển khai Production.

3. **Tạo tài nguyên nền tảng trong region đã chọn**
   - Dùng VPC có sẵn của Lab nếu phù hợp; nếu cần ALB, kiểm tra subnet ở hai Availability Zone và security group trước khi tạo.
   - Tạo bucket artifact riêng tư, bật Block Public Access và mã hóa mặc định. Không đặt mã nguồn hoặc thông tin xác thực trong bucket công khai.
   - Tạo EC2 với `LabInstanceProfile`, cài CodeDeploy agent và xác nhận agent đang chạy. Dùng loại máy trong giới hạn Nano–Large.
   - Giới hạn quy mô demo ở **5 EC2 trở xuống** (dự kiến 1 Staging, 2 Canary, 2 Production), tổng tối đa 9 instance và 32 vCPU đang chạy mỗi region. Đặt EBS nhỏ, gp2/gp3, tổng dung lượng dưới 100 GB.
   - Gắn tag cho tài nguyên có hỗ trợ tag: `Project=CloudComputing-R2`, `Owner=<MSSV>` *(hoặc `NguyenQuangVinh`)*, `Env=staging|canary|production` phù hợp. Không dùng tag `Env` trên tài nguyên chung nếu không có ý nghĩa.

4. **Chuẩn bị repository và ghi nhận baseline**
   - Tạo CodeCommit repository, nhánh chính `main`, README nêu cách chạy app và cách kiểm tra health.
   - Tạo sơ đồ kiến trúc, danh sách tài nguyên, region, loại EC2/EBS và ước tính cost vào thư mục `docs/`.
   - Chụp bằng chứng nền tảng sau khi tạo: console/CLI phải thấy Account ID, region và thời gian. Không đưa access key, session token hay mật khẩu vào ảnh/Git.

## Đầu ra và tiêu chí hoàn thành

- Sơ đồ kiến trúc có luồng CodeCommit → deploy và vị trí của từng gate.
- CodeCommit repository có README và nhánh làm việc.
- Có danh sách resource/tag/region/type/size; xác nhận instance profile và CodeDeploy agent.
- Có kết luận ghi bằng văn bản về quyền dùng CodePipeline và ALB. Nếu chưa được phép, không tự tạo hai service này.
- Worklog tuần 1 ghi rõ công việc và giờ thực tế của Nguyễn Quang Vinh (tối thiểu 8 giờ trong tuần).

## Worklog Tuần 1

Ngày và số giờ từng việc dưới đây là bản nháp phân bổ để đối chiếu với thực tế, tổng cộng 8 giờ 30 phút.

### 1. Nhật ký theo ngày

| Ngày | Công việc | Số giờ | Minh chứng |
|---|---|---:|---|
| 05/12/2026 | 1. Đọc đề, tìm hiểu yêu cầu CI/CD với CodeCommit và CodeDeploy trên EC2, ghi lại các đầu ra cần hoàn thành. | 1,00 | [Nội dung Tuần 1](../work/Tuan-1.md) |
| 06/12/2026 | 2. Chia công việc theo 4 tuần, xác định mục tiêu và đầu việc của từng tuần. | 0,50 | [Tuần 1](../work/Tuan-1.md) · [Tuần 2](../work/Tuan-2.md) · [Tuần 3](../work/Tuan-3.md) · [Tuần 4](../work/Tuan-4.md) |
| 06/12/2026 | 3. Xác định nội dung demo gồm triển khai ứng dụng qua Staging, Canary, Production, kiểm tra `/health` và rollback. | 0,50 | [Thiết kế kiến trúc](../docs/kien-truc.md) |
| 07/12/2026 | 4. Tìm hiểu CodeCommit, CodeDeploy, EC2, S3 và quyền sử dụng `LabRole`, `LabInstanceProfile` trong Learner Lab. | 1,00 | [Hướng dẫn Tuần 1](../guide/Tuan-1.md) |
| 08/12/2026 | 5. Thiết kế luồng triển khai, vẽ sơ đồ trên Draw.io và xác định các nhóm máy theo môi trường. | 1,00 | [Sơ đồ PNG](../docs/kien-truc-tuan-1.png) · [Link Draw.io](https://drive.google.com/file/d/1MSYPArjgjyk-Ye3uBcIq4wkWsh9tn7Hz/view?usp=sharing) |
| 09/12/2026 | 6. Chuẩn bị repo GitHub, sắp xếp các thư mục `work/`, `guide/`, `docs/`, `learner/` và cập nhật README. | 0,50 | [README](../README.md) · [Repo GitHub](https://github.com/nguyenvinhz/aws-cicd-ec2-fleet) |
| 09/12/2026 | 7. Tạo repo CodeCommit, nhánh `main` và bucket S3 lưu artifact, bật chặn truy cập công khai và mã hóa. | 1,00 | [CodeCommit và S3](../docs/bang-chung/codecommit-s3.jpg) |
| 09/12/2026 | 8. Tạo 5 EC2 dùng `LabInstanceProfile`, cấu hình security group và gắn tag Staging, Canary, Production. | 1,50 | [EC2 và EBS](../docs/bang-chung/ec2-ebs.jpg) |
| 09/12/2026 | 9. Cài và kiểm tra CodeDeploy agent, lưu ảnh minh chứng, ghi baseline và dự toán chi phí, dừng EC2 cuối buổi. | 1,50 | [Kiểm tra agent và EC2](../docs/bang-chung/agent-ec2-stopped.jpg) · [Baseline Tuần 1](../docs/baseline-tuan-1.md) |
| | **Tổng** | **8,50** | |

### 2. Kết quả đạt được

- Xác định yêu cầu đề tài, nội dung demo và các đầu ra cần nộp. Chia công việc thành kế hoạch 4 tuần với mục tiêu và nhiệm vụ cho từng tuần.
- Tìm hiểu vai trò của CodeCommit, CodeDeploy, EC2, S3 và cách sử dụng `LabRole`, `LabInstanceProfile` trong AWS Learner Lab.
- Hoàn thành sơ đồ kiến trúc trên Draw.io, thể hiện luồng triển khai dự kiến qua Staging, Canary, Production và các bước kiểm tra, phê duyệt. Lưu tệp `.drawio` và xuất ảnh PNG.
- Chuẩn bị repo GitHub, sắp xếp tài liệu và script trong các thư mục `work/`, `guide/`, `docs/`, `learner/`, bổ sung README giới thiệu dự án.
- Tạo repo CodeCommit `cloudcomputing-r2-demo`, có nhánh `main` và `README.md` hướng dẫn chạy ứng dụng, kiểm tra `/health`.
- Tạo bucket S3 để lưu artifact, bật Block Public Access và mã hóa SSE-S3.
- Tạo security group và 5 EC2 `t3.micro` tại `us-east-1`, sử dụng `LabInstanceProfile`, tổng cộng 50 GiB EBS gp3. Gắn tag `Env` để phân nhóm 1 Staging, 2 Canary và 2 Production.
- Cài CodeDeploy agent qua EC2 User Data và kiểm tra bằng SSM. Kết quả đã lưu xác nhận agent báo `active` trên cả 5 máy. Cuối buổi ngày 09/12/2026, cả 5 EC2 đã được dừng.
- Lưu ảnh minh chứng, danh sách tài nguyên và dự toán chi phí trong tài liệu baseline. Ghi nhận quyền đọc CodePipeline, ALB và target group, cùng phần quyền tạo cần xác nhận trước khi triển khai tiếp. [Baseline Tuần 1](../docs/baseline-tuan-1.md)

### 3. Kế hoạch tuần 2

1. Chuẩn bị ứng dụng demo có thông tin phiên bản và endpoint `/health`. Viết `appspec.yml`, các script cài đặt, khởi động và kiểm tra ứng dụng.
2. Tạo CodeDeploy application và các deployment group theo tag Staging, Canary, Production. Cấu hình kiểm tra trước khi cài và rollback tự động khi deployment thất bại.
3. Trao đổi với GVHD Huỳnh Xuân Phụng về quyền dùng CodePipeline với `LabRole`. Cấu hình luồng CodeCommit → CodePipeline → CodeDeploy Staging khi Lab cấp quyền phù hợp.
4. Chạy thử trên Staging với ba trường hợp gồm triển khai thành công, kiểm tra trước khi cài phát hiện lỗi và rollback về phiên bản trước. Lưu commit ID, deployment ID, log và ảnh minh chứng. [Kế hoạch Tuần 2](../work/Tuan-2.md)

### 4. Link GitHub

- https://github.com/nguyenvinhz/aws-cicd-ec2-fleet

## Tài liệu AWS chính thức

- [CodeCommit source action trong CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html)
- [Các kiểu deployment CodeDeploy và giới hạn traffic shifting](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments.html)
- [CodeDeploy EC2 blue/green và load balancer](https://docs.aws.amazon.com/codedeploy/latest/userguide/integrations-aws-elastic-load-balancing.html)

