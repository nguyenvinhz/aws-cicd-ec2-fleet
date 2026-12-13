# Baseline Tuần 1

- Dự án `CloudComputing-R2`, chủ sở hữu `NguyenQuangVinh`
- Region `us-east-1` (N. Virginia). Tài khoản Learner Lab kết thúc bằng `1492`.
- Lần kiểm tra AWS CLI đầu tiên lúc 22:35 ngày 09/12/2026 (UTC+7). Bộ đếm phiên hiển thị khoảng 4 giờ sau khi khởi động. Bằng chứng của buổi dựng chưa ghi giờ hết hạn chính xác. Ảnh CloudShell hiển thị giờ UTC và che Account ID, giữ bốn số cuối để đối chiếu.
- Cấu hình EC2 thực tế là Amazon Linux 2023 x86_64 (AMI `ami-0703bfb5ad27af657`), `t3.micro`, `LabInstanceProfile`, IMDSv2 bắt buộc, CPU credits Standard.
- Đã tạo 5 EC2, tổng 10 vCPU và 50 GiB EBS gp3 mã hóa. Trước khi tạo, kiểm kê region không có EC2 đang chạy hoặc chờ khởi chạy và không có EBS.

## Tài nguyên đã tạo

| Tài nguyên | Tên/ID | Cấu hình đã xác minh |
|---|---|---|
| CodeCommit | `cloudcomputing-r2-demo` | Nhánh `main`, commit `01459277abcb61ba4ff1e40b9c01c8228fef1fb6`. Đối chiếu trực tiếp `README.md` trên CodeCommit ngày 10/12/2026, có lệnh chạy app, cổng `8080` và mô tả `/health`. |
| S3 artifact | `cloudcomputing-r2-vinh-20261209-48b359` | Block Public Access bật cả bốn mục, Bucket owner enforced, SSE-S3 (AES256). |
| VPC có sẵn | `vpc-053560c848e1971c3` | Dùng subnet `subnet-09b0a7b77062cf95b` ở us-east-1a và `subnet-0b1e0e412b9480017` ở us-east-1b. |
| Security group EC2 | `cc-r2-ec2` / `sg-05d1e943a621b4b88` | Không có rule inbound. EC2 dùng IPv4 công khai tạm thời để đi ra dịch vụ AWS. Kết nối kiểm tra qua SSM. |

Tag chung cho tài nguyên tạo mới là `Project=CloudComputing-R2` và `Owner=NguyenQuangVinh`. Mỗi EC2 có thêm `Name` và `Env`. EBS dùng `Name=<tên máy>-root` và cùng `Env` với máy tương ứng.

| Tên EC2 | Env | AZ | Instance ID | EBS 10 GiB gp3 |
|---|---|---|---|---|
| `cc-r2-staging-1` | staging | us-east-1a | `i-011eacd0817586d31` | `vol-01ffc088d8e43f7fe` |
| `cc-r2-canary-1` | canary | us-east-1a | `i-0593ce6472b2a703d` | `vol-03ad45057b03a9adc` |
| `cc-r2-canary-2` | canary | us-east-1b | `i-0398e84f3cf67d151` | `vol-0917e8cd5234e6409` |
| `cc-r2-production-1` | production | us-east-1a | `i-08e27b4d0dc7daee2` | `vol-06ee7a32073331009` |
| `cc-r2-production-2` | production | us-east-1b | `i-0a78bb03ea8b5f887` | `vol-068a8d9e1a0e5de16` |

## CodeDeploy agent và trạng thái cuối buổi

SSM chạy `systemctl is-active codedeploy-agent` sau khi cloud-init hoàn tất. Cả 5 máy trả về `active` với gói `codedeploy-agent-2.1.4-44508443254.x86_64`. Command ID `685c92d6-e869-4062-b453-a676221f9d03`.

Lúc 22:46:27 ngày 09/12/2026 (UTC+7), EC2 trả trạng thái `stopped` cho cả 5 máy. EBS, CodeCommit, bucket S3 và security group được giữ để dùng tiếp ở Tuần 2. CodeDeploy application và deployment group thuộc Tuần 2.

Ngày 10/12/2026, đối chiếu lại danh sách Instances trong EC2 Console tại `us-east-1`. Cả 5 instance ID trong bảng vẫn hiển thị `Stopped`.

## Kiểm tra quyền Lab

| Hạng mục | Kết quả |
|---|---|
| CodeCommit, S3 và EC2 | Tạo và đọc lại cấu hình tài nguyên thành công. EC2 dùng `LabInstanceProfile` có sẵn, trỏ tới `LabRole`. |
| CodeDeploy | `list-applications` thành công. Trust policy của `LabRole` có `codedeploy.amazonaws.com`. Quyền chuyển role ở bước tạo group sẽ được xác minh ở Tuần 2. |
| CodePipeline | `list-pipelines` thành công. CodePipeline vắng mặt trong danh sách dịch vụ của Readme và principal `codepipeline.amazonaws.com` vắng mặt trong trust policy đã đọc. Quyền tạo pipeline và khả năng assume role chưa được xác minh. Cần xác nhận với GVHD trước khi triển khai pipeline. |
| ALB và target group | `describe-load-balancers` và `describe-target-groups` thành công. Readme liệt kê ELB. VPC có subnet ở hai AZ phù hợp với thiết kế và mỗi subnet còn 4.091 IP lúc kiểm tra. Quyền tạo ALB và hai target group sẽ được xác minh ở Tuần 3. |

Đối chiếu trực tiếp **Readme → Service usage and other restrictions** trong [AWS Academy Learner Lab](https://awsacademy.instructure.com/courses/197937/modules/items/19588253) ngày 10/12/2026. Danh sách có CodeCommit, CodeDeploy và ELB. CodePipeline vắng mặt trong danh sách.

Trước khi dựng pipeline, cần GVHD xác nhận phương án service role được phép trong Lab vì CodePipeline cần quyền assume role. Việc tạo ALB và hai target group được kiểm tra ở bước dựng luồng Canary. [Trust policy của CodePipeline](https://docs.aws.amazon.com/codepipeline/latest/userguide/pipelines-create-service-role-cli.html)

## Bằng chứng AWS

- [CodeCommit, S3 và trust của CodeDeploy](bang-chung/codecommit-s3.jpg)
- [Danh sách EC2, EBS, instance profile và security group](bang-chung/ec2-ebs.jpg)
- [Kết quả agent và trạng thái EC2 cuối buổi](bang-chung/agent-ec2-stopped.jpg)

## Dự toán Tuần 1

Giá tham chiếu USD tại `us-east-1`, đối chiếu ngày 09/12/2026. Giả định 5 máy chạy 8 giờ/máy, giữ EBS và 1 GB S3 trong 7 ngày của tháng 30 ngày. Tính giá On-Demand trước credit và thuế. Giả định CodeCommit nằm trong hạn mức miễn phí và VPC có sẵn cấp đường ra phù hợp cho EC2.

| Khoản | Công thức | USD |
|---|---|---:|
| EC2 Linux `t3.micro` | 5 × 8 giờ × 0,0104 USD/giờ | 0,4160 |
| EBS gp3 mặc định | 50 GiB × 0,08 USD/GiB-tháng × 7/30 | 0,9333 |
| S3 Standard | 1 GB × 0,023 USD/GB-tháng × 7/30 | 0,0054 |
| S3 requests | 100 PUT × 0,005/1.000 + 1.000 GET × 0,0004/1.000 | 0,0009 |
| **Tổng dự kiến** | | **1,36** |
| IPv4 công khai nếu cần cho cả 5 EC2 | 5 × 8 giờ × 0,005 USD/giờ | +0,20 |

Nếu mỗi máy dùng một IPv4 công khai trong 8 giờ, tổng dự kiến là **1,56 USD**. EBS giữ lại vẫn tính phí khi EC2 dừng. Dự toán chưa gồm NAT Gateway, truyền dữ liệu, snapshot hay CPU credit vượt baseline. Chọn chế độ CPU credit **Standard** cho demo để giữ đúng giả định chi phí.

Các tuần sau, một ALB công khai chạy 8 giờ với giả định trung bình 0,1 LCU và 2 IPv4 công khai thêm khoảng **0,27 USD**. CodePipeline V2 dùng 60 phút action thêm tối đa **0,12 USD** trước hạn mức miễn phí. CodeDeploy trên EC2 không có phí dịch vụ riêng. CloudWatch và SNS tính riêng theo lượng log, dashboard, alarm và số thông báo sử dụng.

[AWS Pricing Calculator](https://calculator.aws/) · [EC2 T3](https://aws.amazon.com/ec2/instance-types/t3/) · [EBS](https://aws.amazon.com/ebs/pricing/) · [S3](https://aws.amazon.com/s3/pricing/) · [IPv4](https://aws.amazon.com/vpc/pricing/) · [ALB](https://aws.amazon.com/elasticloadbalancing/pricing/) · [CodeCommit](https://aws.amazon.com/codecommit/pricing/) · [CodePipeline](https://aws.amazon.com/codepipeline/pricing/) · [CodeDeploy](https://aws.amazon.com/codedeploy/pricing/) · [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/) · [SNS](https://aws.amazon.com/sns/pricing/)
