# Kiến trúc CI/CD trên EC2

Thiết kế dùng `us-east-1`. CodeCommit, S3, EC2 và CodeDeploy agent là nền tảng Tuần 1. CodeDeploy application và deployment group, CodePipeline, ALB và cảnh báo được cấu hình ở các tuần tiếp theo theo quyền của Learner Lab.

[Xem ảnh sơ đồ PNG](kien-truc-tuan-1.png) · [Mở tệp chỉnh sửa trong Draw.io](kien-truc-tuan-1.drawio)

## Luồng commit và artifact

```mermaid
flowchart TD
    G["Git push"] --> CC["CodeCommit · main"]
    CC --> CP["CodePipeline · Source"]
    CP -->|"Đóng gói source theo commit"| S3["S3 · Artifact riêng tư · SSE-S3"]
    S3 -->|"Cùng revision"| ST["CodeDeploy · Staging in-place"]
    ST --> TEST["BeforeInstall · Test trước cài đặt"]
    TEST -->|"Đạt, cài xong và /health OK"| A1["Duyệt kết quả Staging"]
    A1 --> CA["CodeDeploy · Canary in-place"]
    CA -->|"Target khỏe"| SPLIT["ALB · Canary 10% / Production 90%"]
    SPLIT --> A2["Quan sát CloudWatch và duyệt Production"]
    A2 -->|"Đạt"| PR["CodeDeploy · Production in-place"]
    PR -->|"/health OK"| DONE["ALB · Production 100%"]
    TEST -->|"Test lỗi"| STOP["Dừng promotion"]
    CA -->|"Deploy lỗi"| RB["CodeDeploy · Triển khai lại revision tốt gần nhất"]
    ST -->|"Deploy hoặc health lỗi"| RB
    PR -->|"Deploy hoặc health lỗi"| RB
    A2 -->|"Alarm, health lỗi hoặc từ chối"| RESET["Trả ALB về Production 100% · Dừng promotion"]
```

Trong mỗi deployment group, rollback tự động cần có revision tốt đã triển khai trước đó. Khi mở Canary lần đầu, phải có baseline Production khỏe để phục vụ 90% traffic. Nếu target Canary lỗi, người vận hành hoặc bước điều phối đưa trọng số Canary về 0. ALB weighted forward rule giữ trọng số cấu hình khi một target group mất target khỏe.

## Luồng HTTP và giám sát

```mermaid
flowchart TD
    CLIENT["Người xem demo"] -->|"TCP 80 · IP demo được phép"| ALB["Application Load Balancer · 2 AZ"]
    ALB -->|"HTTP 8080 · 0% hoặc 10%"| C["Canary target group · /health"]
    ALB -->|"HTTP 8080 · 100% hoặc 90%"| P["Production target group · /health"]
    C --> EC["2 EC2 Canary · mỗi AZ 1 máy"]
    P --> EP["2 EC2 Production · mỗi AZ 1 máy"]
    ST["1 EC2 Staging · kiểm tra cục bộ"] -->|"Log ứng dụng và agent"| CW["CloudWatch · Logs, dashboard và alarms"]
    ALB -->|"5xx, độ trễ, số target khỏe"| CW
    EC -->|"Log ứng dụng và agent"| CW
    EP -->|"Log ứng dụng và agent"| CW
    CD["CodeDeploy · Trạng thái deployment"] --> EB["EventBridge · Quy tắc sự kiện"]
    EB --> SNS["SNS · Thông báo"]
    CW -->|"Alarm"| SNS
```

| Nguồn | Đích | Kết nối |
|---|---|---|
| IP của người xem demo | ALB | Listener TCP 80, security group giới hạn theo CIDR demo |
| Security group ALB | Canary và Production | TCP 8080 cho request và health check |
| Shell trên Staging | App Staging | Loopback TCP 8080 |
| EC2 có `LabInstanceProfile` | S3 và endpoint AWS cần thiết | HTTPS TCP 443 qua đường ra mạng của Lab |
| Người vận hành | EC2 | Session Manager nếu Lab hỗ trợ |

Các log ứng dụng và agent lên CloudWatch Logs cần cấu hình tác nhân gửi log. Dashboard theo dõi HTTP 5xx, độ trễ và số target khỏe trong cửa sổ quan sát Canary. CodeDeploy nhắm EC2 theo `Project=CloudComputing-R2` và `Env` trong hai tag group riêng.

[AWS CodeCommit source action](https://docs.aws.amazon.com/codepipeline/latest/userguide/action-reference-CodeCommit.html) · [CodeDeploy tag groups](https://docs.aws.amazon.com/codedeploy/latest/userguide/instances-tagging.html) · [Weighted forward của ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-action-types.html) · [CodeDeploy events](https://docs.aws.amazon.com/codedeploy/latest/userguide/monitoring-cloudwatch-events.html)
