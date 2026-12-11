# AWS CI/CD EC2 Fleet

Dự án thiết kế luồng triển khai cùng một revision từ CodeCommit lên EC2 bằng CodeDeploy in-place tại `us-east-1`. Tuần 1 đã dựng CodeCommit, S3 và 5 EC2, kiểm tra CodeDeploy agent qua SSM và dừng cả 5 EC2 cuối buổi.

## Learner Lab Tuần 1

| Nội dung | Tệp |
|---|---|
| Yêu cầu và worklog | [work/Tuan-1.md](work/Tuan-1.md) |
| Thứ tự dựng nền tảng và kiểm tra trên AWS | [guide/Tuan-1.md](guide/Tuan-1.md) |
| Sơ đồ pipeline, luồng traffic và rollback | [docs/kien-truc.md](docs/kien-truc.md) |
| Danh mục tài nguyên, quyền Lab và dự toán | [docs/baseline-tuan-1.md](docs/baseline-tuan-1.md) |
| Kiểm tra quyền đọc và tài nguyên trong phiên Lab | [learner/kiem-tra-tuan-1.sh](learner/kiem-tra-tuan-1.sh) |
| EC2 User data cài CodeDeploy agent | [learner/ec2-user-data.sh](learner/ec2-user-data.sh) |

## Learner Lab Tuần 2

| Nội dung | Tệp |
|---|---|
| Yêu cầu, tiêu chí bằng chứng và worklog | [work/Tuan-2.md](work/Tuan-2.md) |
| App mẫu, lifecycle hooks, deploy Staging, pre-deploy gate và automatic rollback | [guide/Tuan-2.md](guide/Tuan-2.md) |

Guide Tuần 2 hướng dẫn thực hành trên nền tảng Tuần 1. Các lần deploy Tuần 2 chưa được xác minh trên AWS; chỉ ghi hoàn thành khi có commit, deployment ID và log thật. Phần CodePipeline phụ thuộc xác nhận quyền Lab với GVHD.
