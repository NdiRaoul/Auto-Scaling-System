# Auto Scaling System

**Right Resources. Right Time. Right Cost.**

> A production-ready, cloud-native auto-scaling system that automatically adjusts compute resources based on real-time metrics. Ensures availability during high traffic and reduces costs during low usage.

![Dashboard](docs/screenshots/dashboard.png)

## Features

- **Responsive** — Reacts to metric changes within seconds
- **Cost Efficient** — Scales in aggressively during low traffic to minimize costs
- **High Availability** — Automatically replaces unhealthy instances
- **Automated** — Zero manual intervention required once configured
- **Scalable** — Supports 3 policy types to cover any workload pattern
- **Real-time Monitoring** — Live dashboard with WebSocket updates
- **Flexible Policies** — Target tracking, step scaling, and simple scaling
- **Alert Management** — Automatic threshold monitoring with alert resolution
- **REST API** — Full API for integration with external systems
- **Simulation Tools** — Traffic spike/drop injection for testing

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Start the system
python main.py

# Access the dashboard
# → http://localhost:8000
# → API docs: http://localhost:8000/api/docs
```

## Project Structure

```
auto-scaling-system/
├── config/
│   ├── settings.yaml          # App & monitoring settings
│   ├── scaling-policy.yaml    # Target tracking / step / simple policies
│   └── thresholds.yaml        # Warning & critical alert thresholds
├── auto_scaling_system/
│   ├── models.py              # Data models (Instance, Metrics, ScalingDecision …)
│   ├── config.py              # YAML config loaders
│   ├── metrics_collector.py   # Step 1 — MONITOR
│   ├── scaling_evaluator.py   # Steps 2 & 3 — EVALUATE → DECIDE
│   ├── auto_scaling_group.py  # Step 4 & 5 — EXECUTE → OPTIMIZE
│   ├── alert_manager.py       # Threshold alerting & auto-resolution
│   ├── scaling_controller.py  # Orchestrator — drives the 5-step loop
│   └── api.py                 # FastAPI REST API
├── docs/
│   ├── architecture.md        # Detailed architecture documentation
│   └── screenshots/           # UI screenshots
├── static/
│   └── index.html             # Dashboard UI
├── main.py                    # Entry point
└── requirements.txt
```

## 5-Step Workflow

The system follows a continuous monitoring and feedback loop:

| Step       | Component          | Description                               |
| ---------- | ------------------ | ----------------------------------------- |
| 1 Monitor  | `MetricsCollector` | Collects CPU, Memory, RPS, Response Time  |
| 2 Evaluate | `ScalingEvaluator` | Compares averaged metrics to policy rules |
| 3 Decide   | `ScalingEvaluator` | Chooses: scale-out / scale-in / no-action |
| 4 Execute  | `AutoScalingGroup` | Launches or terminates instances          |
| 5 Optimize | `AutoScalingGroup` | Replaces unhealthy instances              |

This loop runs continuously (default: every 10 seconds) to ensure responsive scaling.

## Scaling Policies

The system supports three scaling policy types, evaluated in priority order:

### 1. Target Tracking (Highest Priority)
Proportionally adjusts instance count to maintain a target metric value.
- Maintains CPU at configured target (default: 60%)
- Uses ±10% tolerance band to prevent oscillation
- Calculates ideal instances: `current_instances × (metric / target)`
- Best for: Workloads with predictable scaling patterns

### 2. Step Scaling
Adds/removes instances in fixed amounts based on metric ranges.
- Configurable step definitions with upper/lower bounds
- Different adjustments for different severity levels
- Best for: Workloads with known load patterns

### 3. Simple Scaling (Lowest Priority)
Fixed threshold-based scaling as a fallback.
- Scale-out when CPU ≥ threshold (default: 80%)
- Scale-in when CPU ≤ threshold (default: 30%)
- Fixed adjustment amounts
- Best for: Basic scaling needs, emergency fallback

## Dashboard & UI

The system includes a real-time dashboard with live updates via WebSocket:

### Dashboard View
![Dashboard](docs/screenshots/dashboard.png)
- Real-time metrics (CPU, Memory, RPS, Response Time)
- Instance count and health status
- Active alerts and last scaling decision
- Interactive charts for metrics history
- 5-step workflow visualization

### Instances View
![Instances](docs/screenshots/instances.png)
- List of all instances with names and IDs
- Real-time status and health indicators
- Per-instance CPU and memory utilization
- Uptime tracking

### Events View
![Events](docs/screenshots/events.png)
- Complete scaling event history
- Event details (before/after counts, policy type, reason)
- Duration tracking for each operation

### Simulation Tools
![Simulate](docs/screenshots/simulate.png)
- Traffic spike injection for testing scale-out
- Traffic drop injection for testing scale-in
- Manual scaling controls
- Real-time feedback on system response

## API Highlights

| Endpoint                 | Description                      |
| ------------------------ | -------------------------------- |
| `GET /api/health`        | Health check endpoint            |
| `GET /api/status`        | Full system status               |
| `GET /api/metrics/current` | Live metrics                     |
| `GET /api/metrics/history` | Metrics history                  |
| `GET /api/instances`     | All instances                    |
| `GET /api/instances/{id}` | Specific instance details        |
| `GET /api/scaling/events` | Scaling history                  |
| `GET /api/scaling/decision` | Last scaling decision            |
| `POST /api/scaling/manual` | Manual scale-out / scale-in      |
| `GET /api/alerts`        | Alert log with filtering         |
| `POST /api/simulate/traffic` | Inject spike or drop for testing |
| `WS /ws`                 | WebSocket for real-time updates  |

See full API documentation at `http://localhost:8000/api/docs` after starting the server.
