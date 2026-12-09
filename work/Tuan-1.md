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

## Worklog tuần 1

| Ngày | Sinh viên | Công việc đã làm | Giờ thực tế | Bằng chứng/commit |
|---|---|---|---:|---|
|  | Nguyễn Quang Vinh |  |  |  |

## Tài liệu AWS chính thức

- [CodeCommit source action trong CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html)
- [Các kiểu deployment CodeDeploy và giới hạn traffic shifting](https://docs.aws.amazon.com/codedeploy/latest/userguide/deployments.html)
- [CodeDeploy EC2 blue/green và load balancer](https://docs.aws.amazon.com/codedeploy/latest/userguide/integrations-aws-elastic-load-balancing.html)

