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

## Ứng dụng demo

Tuần 1 chốt giao diện của app Python dự kiến cho Tuần 2. App lắng nghe ở cổng `8080`. Khi đã có mã nguồn của Tuần 2, chạy `python3 app/server.py` từ thư mục gốc và kiểm tra:

```bash
curl -fsS http://127.0.0.1:8080/
curl -fsS http://127.0.0.1:8080/health
```

`/` hiển thị version hoặc commit đang phục vụ. `/health` trả HTTP 200 khi app sẵn sàng. Trên Canary và Production, ALB dùng `/health` để kiểm tra target.
