# Kiến trúc CI/CD trên EC2

Thiết kế dùng `us-east-1`. CodeCommit, S3, EC2 và CodeDeploy agent là nền tảng Tuần 1. CodeDeploy application và deployment group, CodePipeline, ALB và cảnh báo được cấu hình ở các tuần tiếp theo theo quyền của Learner Lab.

[Sơ đồ tổng quan](kien-truc-tuan-1.png) · [Tệp Draw.io tổng quan](kien-truc-tuan-1.drawio)

## Luồng commit và artifact

![Luồng commit và artifact](luong-commit-artifact.png)

[Link Draw.io](https://drive.google.com/file/d/1MSYPArjgjyk-Ye3uBcIq4wkWsh9tn7Hz/view?usp=sharing) · [Tệp Draw.io của sơ đồ](luong-commit-artifact.drawio)

Trong mỗi deployment group, rollback tự động cần có revision tốt đã triển khai trước đó. Khi mở Canary lần đầu, phải có baseline Production khỏe để phục vụ 90% traffic. Nếu target Canary lỗi, người vận hành hoặc bước điều phối đưa trọng số Canary về 0. ALB weighted forward rule giữ trọng số cấu hình khi một target group mất target khỏe.

## Luồng HTTP và giám sát

![Luồng HTTP và giám sát](luong-http-giam-sat.png)

[Link Draw.io](https://drive.google.com/file/d/1MSYPArjgjyk-Ye3uBcIq4wkWsh9tn7Hz/view?usp=sharing) · [Tệp Draw.io của sơ đồ](luong-http-giam-sat.drawio)

| Nguồn | Đích | Kết nối |
|---|---|---|
| IP của người xem demo | ALB | Listener HTTP 80, security group giới hạn theo CIDR demo |
| Security group ALB | Canary và Production | TCP 8080 cho request và health check |
| Shell trên Staging | App Staging | Loopback TCP 8080 |
| EC2 có `LabInstanceProfile` | S3 và endpoint AWS cần thiết | HTTPS TCP 443 qua đường ra mạng của Lab |
| Người vận hành | EC2 | Session Manager nếu Lab hỗ trợ |

Các log ứng dụng và agent lên CloudWatch Logs cần cấu hình tác nhân gửi log. Dashboard theo dõi HTTP 5xx, độ trễ và số target khỏe trong cửa sổ quan sát Canary. CodeDeploy nhắm EC2 theo `Project=CloudComputing-R2` và `Env` trong hai tag group riêng.

[AWS CodeCommit source action](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html) · [CodeDeploy tag groups](https://docs.aws.amazon.com/codedeploy/latest/userguide/instances-tagging.html) · [Weighted forward của ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-action-types.html) · [CodeDeploy events](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-cloudwatch-events.html)
