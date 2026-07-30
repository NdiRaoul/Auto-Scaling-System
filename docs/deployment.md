# Deployment Guide

## Local Development

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the server
python main.py

# 3. Open the interactive API docs
open http://localhost:8000/docs
```

## Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "main.py"]
```

```bash
docker build -t auto-scaling-system .
docker run -p 8000:8000 auto-scaling-system
```

## Environment Variables

| Variable | Default   | Description         |
| -------- | --------- | ------------------- |
| `HOST`   | `0.0.0.0` | Server bind address |
| `PORT`   | `8000`    | Server port         |

## Configuration Files

| File                         | Purpose                                                  |
| ---------------------------- | -------------------------------------------------------- |
| `config/settings.yaml`       | App settings, monitoring interval, instance limits       |
| `config/scaling-policy.yaml` | Target tracking, step scaling, and simple scaling rules  |
| `config/thresholds.yaml`     | Warning/critical alert thresholds, health check settings |

## Key API Endpoints

| Method | Path                | Description                   |
| ------ | ------------------- | ----------------------------- |
| GET    | `/`                 | System overview               |
| GET    | `/health`           | Health check                  |
| GET    | `/status`           | Full system status            |
| GET    | `/metrics/current`  | Current metrics snapshot      |
| GET    | `/metrics/history`  | Metrics history               |
| GET    | `/instances`        | List all instances            |
| GET    | `/scaling/events`   | Scaling event log             |
| POST   | `/scaling/manual`   | Manually trigger scale-out/in |
| GET    | `/alerts`           | Alert log                     |
| POST   | `/simulate/traffic` | Inject traffic spike or drop  |

## Production Integration

Replace the simulated instance management in `auto_scaling_group.py`:

```python
# AWS example
import boto3
ec2 = boto3.client("ec2")

async def _launch_instance(self) -> Instance:
    resp = ec2.run_instances(
        ImageId="ami-xxxxx",
        InstanceType="t3.micro",
        MinCount=1, MaxCount=1,
    )
    instance_id = resp["Instances"][0]["InstanceId"]
    ...

async def _terminate_instance(self, inst: Instance) -> bool:
    ec2.terminate_instances(InstanceIds=[inst.instance_id])
    ...
```

Similarly, replace `MetricsCollector._collect()` with calls to
CloudWatch, Prometheus, Datadog, or your preferred metrics backend.
