# Auto Scaling System - Architecture Documentation

## Overview

The Auto Scaling System is a production-ready, cloud-native auto-scaling implementation that automatically adjusts compute resources based on real-time metrics. It follows a 5-step workflow: **Monitor → Evaluate → Decide → Execute → Optimize**.

### Core Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     ScalingController                            │
│                    (Central Orchestrator)                        │
└────────────┬────────────────────────────────────────────────────┘
             │
             ├──→ MetricsCollector (Step 1: Monitor)
             ├──→ ScalingEvaluator (Steps 2-3: Evaluate & Decide)
             ├──→ AutoScalingGroup (Step 4: Execute)
             ├──→ AlertManager (Continuous Monitoring)
             └──→ AutoScalingGroup.optimize() (Step 5: Optimize)
```

---

## Component Documentation

### 1. Data Models (`models.py`)

**Purpose**: Defines the core data structures used throughout the system.

#### Enums

- **`InstanceStatus`**: Lifecycle states of compute instances
  - `PENDING` - Instance being provisioned
  - `RUNNING` - Instance active and serving traffic
  - `STOPPING` - Instance shutdown in progress
  - `STOPPED` - Instance shut down but not terminated
  - `TERMINATED` - Instance permanently removed

- **`ScalingAction`**: Possible scaling decisions
  - `SCALE_OUT` - Add instances (increase capacity)
  - `SCALE_IN` - Remove instances (decrease capacity)
  - `NO_ACTION` - Maintain current capacity

- **`ScalingPolicyType`**: Available scaling strategies
  - `TARGET_TRACKING` - Proportional scaling to maintain target metric
  - `STEP_SCALING` - Fixed adjustments based on metric ranges
  - `SIMPLE_SCALING` - Simple threshold-based scaling

- **`HealthStatus`**: Instance health check results
  - `HEALTHY` - Passing all health checks
  - `UNHEALTHY` - Failing health checks
  - `UNKNOWN` - Health status not yet determined

- **`AlertSeverity`**: Alert priority levels
  - `INFO` - Informational
  - `WARNING` - Warning threshold breached
  - `CRITICAL` - Critical threshold breached

#### Data Classes

- **`Metrics`**: Real-time system metrics snapshot
  - `cpu_utilization` - CPU usage percentage
  - `memory_usage` - Memory usage percentage
  - `request_rate` - Requests per second
  - `response_time` - Response time in milliseconds
  - `active_connections` - Number of active connections
  - `error_rate` - Error rate percentage
  - `timestamp` - Collection timestamp
  - **Use Case**: Passed to scaling evaluator for decision making

- **`Instance`**: Represents a single compute instance
  - `instance_id` - Unique identifier (e.g., "i-abc12345")
  - `name` - Human-readable name (e.g., "web-server-01")
  - `status` - Current lifecycle state
  - `health` - Current health status
  - `cpu_utilization` - Instance CPU usage
  - `memory_usage` - Instance memory usage
  - `launch_time` - When instance was created
  - `consecutive_healthy` - Count of consecutive healthy checks
  - `consecutive_unhealthy` - Count of consecutive unhealthy checks
  - **Use Case**: Managed by AutoScalingGroup, displayed in UI

- **`ScalingDecision`**: Result of scaling evaluation
  - `action` - What action to take
  - `policy_type` - Which policy made the decision
  - `reason` - Human-readable explanation
  - `adjustment` - Number of instances to add/remove
  - `current_metric_value` - Metric value that triggered decision
  - `threshold_value` - Threshold that was crossed
  - **Use Case**: Passed to AutoScalingGroup for execution

- **`ScalingEvent`**: Record of completed scaling operation
  - `event_id` - Unique event identifier
  - `action` - Action that was taken
  - `instances_before` - Instance count before scaling
  - `instances_after` - Instance count after scaling
  - `policy_type` - Policy that triggered the action
  - `reason` - Why scaling occurred
  - `success` - Whether scaling succeeded
  - `duration_seconds` - How long scaling took
  - **Use Case**: Audit trail, displayed in UI events table

- **`Alert`**: Monitoring alert triggered by threshold breach
  - `alert_id` - Unique alert identifier
  - `severity` - Alert severity level
  - `metric` - Metric that triggered alert
  - `message` - Human-readable alert message
  - `value` - Current metric value
  - `threshold` - Threshold that was breached
  - `resolved` - Whether alert has been resolved
  - **Use Case**: Displayed in UI alerts panel, used for notifications

- **`AutoScalingGroupState`**: Full state snapshot of the scaling group
  - `desired_capacity` - Target number of instances
  - `min_size` - Minimum instance limit
  - `max_size` - Maximum instance limit
  - `instances` - List of all instances
  - `last_scale_time` - When last scaling occurred
  - `active_policy` - Currently active policy type
  - **Use Case**: Returned by API endpoints, used for status reporting

---

### 2. Configuration Management (`config.py`)

**Purpose**: Loads and manages configuration from YAML files with environment variable overrides.

#### Classes

- **`Settings`**: Application-wide settings from `settings.yaml`
  - `app_name` - Application name
  - `app_version` - Application version
  - `host` - Server host (env var: `HOST`)
  - `port` - Server port (env var: `PORT`)
  - `debug` - Debug mode flag
  - `monitoring_interval` - Metrics collection interval (seconds)
  - `history_size` - Number of metrics samples to retain
  - `metrics_retention_minutes` - How long to keep metrics
  - `min_instances` - Minimum instance count
  - `max_instances` - Maximum instance count
  - `cooldown_seconds` - Cooldown period between scaling actions
  - `evaluation_periods` - Number of periods to average for evaluation
  - **Use Case**: Controls system behavior, configurable per deployment

- **`ScalingPolicyConfig`**: Scaling policy rules from `scaling-policy.yaml`
  - **Target Tracking Settings**:
    - `tt_enabled` - Whether target tracking is enabled
    - `tt_metric` - Metric to track (e.g., "cpu_utilization")
    - `tt_target` - Target value to maintain
    - `tt_scale_out_cooldown` - Cooldown after scaling out
    - `tt_scale_in_cooldown` - Cooldown after scaling in
  - **Step Scaling Settings**:
    - `step_enabled` - Whether step scaling is enabled
    - `step_metric` - Metric to evaluate
    - `step_out_steps` - List of scale-out step definitions
    - `step_in_steps` - List of scale-in step definitions
  - **Simple Scaling Settings**:
    - `simple_enabled` - Whether simple scaling is enabled
    - `simple_scale_out_threshold` - CPU threshold for scale-out
    - `simple_scale_in_threshold` - CPU threshold for scale-in
    - `simple_scale_out_adj` - Instances to add on scale-out
    - `simple_scale_in_adj` - Instances to remove on scale-in
    - `simple_cooldown` - Cooldown period
  - **Use Case**: Defines scaling behavior, tunable per workload

- **`ThresholdsConfig`**: Alert and health check thresholds from `thresholds.yaml`
  - **Metric Thresholds**:
    - `cpu` - CPU utilization thresholds (warning, critical)
    - `memory` - Memory usage thresholds
    - `request_rate` - Request rate thresholds
    - `response_time` - Response time thresholds
  - **Health Check Settings**:
    - `hc_healthy_threshold` - Consecutive checks to mark healthy
    - `hc_unhealthy_threshold` - Consecutive checks to mark unhealthy
    - `hc_interval` - Health check interval (seconds)
    - `hc_timeout` - Health check timeout (seconds)
  - **Use Case**: Triggers alerts, determines instance health

---

### 3. Scaling Controller (`scaling_controller.py`)

**Purpose**: Central orchestrator that wires all components together and drives the continuous evaluation loop.

#### Key Responsibilities

1. **Lifecycle Management**: Starts/stops all subsystems
2. **Control Loop**: Runs the 5-step workflow on a configurable interval
3. **Status Reporting**: Aggregates status from all components

#### The 5-Step Workflow

```
┌─────────────────────────────────────────────────────────────────┐
│                    Control Loop (every N seconds)               │
└─────────────────────────────────────────────────────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        │                 │                 │
        ▼                 ▼                 ▼
   Step 1:           Step 2-3:          Step 4:
  MONITOR         EVALUATE &         EXECUTE
                  DECIDE
        │                 │                 │
        │                 ▼                 ▼
        │            ScalingDecision   ApplyDecision
        │                 │                 │
        │                 │                 ▼
        │                 │           ScalingEvent
        │                 │                 │
        │                 │                 ▼
        │                 │            Step 5:
        │                 │           OPTIMIZE
        │                 │                 │
        └─────────────────┴─────────────────┘
                          │
                          ▼
                   Next Cycle
```

#### Methods

- **`start()`**: Initializes all subsystems and starts the control loop
  - Waits for initial metrics collection
  - Starts metrics collector background task
  - Starts ASG health check loop
  - Creates control loop task
  - **Use Case**: Called during application startup

- **`stop()`**: Gracefully shuts down all subsystems
  - Cancels control loop task
  - Stops metrics collector
  - Stops ASG health checks
  - **Use Case**: Called during application shutdown

- **`_control_loop()`**: Main evaluation loop
  - Collects averaged metrics
  - Evaluates alerts
  - Evaluates scaling policies
  - Executes scaling decisions
  - Optimizes instance health
  - Sleeps until next cycle
  - **Use Case**: Runs continuously while system is active

- **`status()`**: Returns comprehensive system status
  - Controller state (running, cycle count)
  - Instance counts (running, healthy, min, max)
  - Current metrics
  - Last decision and event
  - Active alert count
  - **Use Case**: API endpoint `/api/status`, WebSocket broadcasts

---

### 4. Scaling Evaluator (`scaling_evaluator.py`)

**Purpose**: Evaluates metrics against configured scaling policies and determines what action to take.

#### Policy Priority Order

Policies are evaluated in priority order. The first policy that requires an action wins:

1. **Target Tracking** (highest priority)
2. **Step Scaling**
3. **Simple Scaling** (lowest priority, fallback)

#### Policy Implementations

##### Target Tracking Scaling

Proportionally adjusts instance count to maintain a target metric value.

**Algorithm**:
- If metric > target × 1.1: Scale out
  - Calculate ideal instances: `current_instances × (metric / target)`
  - Adjustment: `ideal - current_instances`
- If metric < target × 0.5: Scale in
  - Calculate ideal instances: `current_instances × (metric / target)`
  - Adjustment: `ideal - current_instances`
- Otherwise: No action

**Use Case**: Workloads with predictable scaling patterns, maintaining steady performance

##### Step Scaling

Scales by fixed amounts based on predefined metric ranges.

**Algorithm**:
- For scale-out: Check each step's lower/upper bounds
  - If metric falls within range, apply fixed adjustment
- For scale-in: Check each step's bounds in reverse order
  - If metric falls within range, apply fixed adjustment

**Configuration Example**:
```yaml
scale_out_steps:
  - lower_bound: 60
    upper_bound: 75
    adjustment: 1
  - lower_bound: 75
    upper_bound: 90
    adjustment: 2
  - lower_bound: 90
    adjustment: 4
```

**Use Case**: Workloads with known load patterns, predictable scaling increments

##### Simple Scaling

Simple threshold-based scaling with fixed adjustments.

**Algorithm**:
- If CPU ≥ scale_out_threshold: Add fixed number of instances
- If CPU ≤ scale_in_threshold: Remove fixed number of instances
- Otherwise: No action

**Use Case**: Basic scaling needs, fallback policy

#### Cooldown Management

- Prevents rapid successive scaling actions
- Uses target tracking scale-out cooldown
- Returns NO_ACTION if within cooldown period
- **Use Case**: Prevents oscillation, reduces costs

---

### 5. Metrics Collector (`metrics_collector.py`)

**Purpose**: Collects real-time system metrics and maintains a rolling history for trend analysis.

#### Metrics Collected

- **CPU Utilization** - Real host CPU usage via `psutil`
- **Memory Usage** - Real host memory usage via `psutil`
- **Request Rate** - Simulated requests per second (random walk)
- **Response Time** - Simulated response time in milliseconds (random walk)
- **Active Connections** - Simulated connection count (random walk)
- **Error Rate** - Simulated error rate percentage (random walk)

#### Key Features

- **Rolling History**: Maintains configurable history window (default: 100 samples)
- **Averaging**: Provides averaged metrics over configurable window
- **Simulation**: Uses random walk for application-level metrics
- **Traffic Injection**: Supports spike/drop injection for testing

#### Methods

- **`start()`**: Starts background collection loop
  - **Use Case**: Called during system startup

- **`stop()`**: Stops collection gracefully
  - **Use Case**: Called during system shutdown

- **`current()`**: Returns most recent metrics snapshot
  - **Use Case**: Real-time monitoring, dashboard display

- **`history(n)`**: Returns last n metrics snapshots
  - **Use Case**: Trend analysis, charting

- **`average(window)`**: Returns averaged metrics over window
  - **Use Case**: Smoothing noisy data, scaling evaluation

- **`inject_traffic_spike(multiplier)`**: Simulates traffic surge
  - **Use Case**: Testing scale-out behavior

- **`inject_traffic_drop(factor)`**: Simulates traffic drop
  - **Use Case**: Testing scale-in behavior

#### Production Integration

In production, replace simulated metrics with real monitoring integrations:
- **AWS**: CloudWatch metrics
- **Google Cloud**: Cloud Monitoring
- **Azure**: Azure Monitor
- **Kubernetes**: Prometheus + Custom Metrics API
- **Generic**: StatsD, Datadog, New Relic

---

### 6. Alert Manager (`alert_manager.py`)

**Purpose**: Monitors metrics against configured thresholds and fires alerts when thresholds are breached.

#### Alert Lifecycle

```
Metric exceeds threshold → Alert created → Alert active → Metric returns to normal → Alert resolved
```

#### Alert Types

- **WARNING**: Metric exceeds warning threshold
- **CRITICAL**: Metric exceeds critical threshold

#### Key Features

- **Deduplication**: Only one active alert per metric/severity combination
- **Auto-resolution**: Alerts automatically resolve when metric returns to normal
- **Configurable thresholds**: Per-metric warning and critical levels
- **Alert history**: Maintains rolling log of all alerts

#### Methods

- **`evaluate(metrics)`**: Checks metrics against thresholds
  - Returns new alerts raised this cycle
  - Auto-resolves resolved alerts
  - **Use Case**: Called every control loop cycle

- **`get_alerts(limit, severity, include_resolved)`**: Retrieves alerts
  - Supports filtering by severity
  - Supports including/excluding resolved alerts
  - **Use Case**: API endpoint, UI display

- **`active_alert_count()`**: Returns count of active alerts
  - **Use Case**: Status reporting, UI badge

#### Threshold Configuration

Configured in `thresholds.yaml`:
```yaml
thresholds:
  cpu_utilization:
    warning: 70
    critical: 90
  memory_usage:
    warning: 80
    critical: 95
  response_time:
    warning: 500
    critical: 2000
```

---

### 7. Auto Scaling Group (`auto_scaling_group.py`)

**Purpose**: Manages the pool of compute instances - launches, terminates, and health-checks them.

#### Key Responsibilities

1. **Instance Lifecycle**: Launch and terminate instances
2. **Health Monitoring**: Continuous health checks on all instances
3. **Scaling Execution**: Apply scaling decisions from controller
4. **Optimization**: Replace unhealthy instances

#### Instance Management

- **Launch**: Creates new instances with sequential naming (web-server-01, web-server-02, etc.)
- **Terminate**: Removes instances, preferring least-loaded first
- **Health Checks**: Periodic checks with configurable thresholds
- **Metrics Simulation**: Each instance has independent CPU/memory metrics

#### Methods

- **`start()`**: Starts health check loop
  - **Use Case**: Called during system startup

- **`stop()`**: Stops health check loop
  - **Use Case**: Called during system shutdown

- **`apply_decision(decision)`**: Executes scaling decision
  - Returns ScalingEvent if action taken
  - Respects min/max instance limits
  - **Use Case**: Called by scaling controller

- **`optimize()`**: Replaces unhealthy instances
  - Terminates unhealthy instances
  - Launches replacement instances
  - **Use Case**: Called by scaling controller (Step 5)

- **`get_state()`**: Returns current ASG state
  - **Use Case**: Status reporting, API endpoints

- **`get_instance(instance_id)`**: Retrieves specific instance
  - **Use Case**: API endpoint `/api/instances/{id}`

- **`get_events(limit)`**: Returns scaling event history
  - **Use Case**: API endpoint, UI display

#### Health Check Logic

- **Interval**: Configurable (default: 30 seconds)
- **Healthy Threshold**: Consecutive healthy checks required (default: 2)
- **Unhealthy Threshold**: Consecutive unhealthy checks required (default: 3)
- **Failure Simulation**: ~5% random failure rate for testing

#### Production Integration

In production, replace simulation with real cloud provider SDK calls:
- **AWS**: boto3 (`EC2.run_instances`, `EC2.terminate_instances`)
- **Google Cloud**: google-cloud-compute
- **Azure**: azure-mgmt-compute
- **Kubernetes**: Kubernetes API (scale Deployments/ReplicaSets)

---

## System Flow

### Startup Sequence

```
1. Load configuration (config.py)
2. Initialize ScalingController
3. Initialize subsystems:
   - MetricsCollector
   - AutoScalingGroup
   - ScalingEvaluator
   - AlertManager
4. Start MetricsCollector (begins collecting metrics)
5. Start AutoScalingGroup (begins health checks)
6. Wait for initial metrics
7. Start control loop
8. System ready
```

### Evaluation Cycle

```
Every N seconds (configurable):

1. MONITOR
   - Collect averaged metrics from MetricsCollector
   - Check alert thresholds with AlertManager

2. EVALUATE & DECIDE
   - Pass metrics to ScalingEvaluator
   - Check cooldown period
   - Evaluate policies in priority order
   - Return ScalingDecision

3. EXECUTE
   - Pass decision to AutoScalingGroup
   - Launch/terminate instances as needed
   - Record ScalingEvent

4. OPTIMIZE
   - Replace unhealthy instances
   - Maintain desired capacity

5. Sleep until next cycle
```

### Scaling Decision Flow

```
Metrics Collected
       │
       ▼
In Cooldown? ──Yes──► NO_ACTION (cooldown message)
       │ No
       ▼
Target Tracking Enabled?
       │ Yes
       ▼
Metric > target × 1.1? ──Yes──► SCALE_OUT (proportional)
       │ No
       ▼
Metric < target × 0.5? ──Yes──► SCALE_IN (proportional)
       │ No
       ▼
Step Scaling Enabled?
       │ Yes
       ▼
Metric in scale-out range? ──Yes──► SCALE_OUT (fixed)
       │ No
       ▼
Metric in scale-in range? ──Yes──► SCALE_IN (fixed)
       │ No
       ▼
Simple Scaling Enabled?
       │ Yes
       ▼
CPU ≥ threshold? ──Yes──► SCALE_OUT (fixed)
       │ No
       ▼
CPU ≤ threshold? ──Yes──► SCALE_IN (fixed)
       │ No
       ▼
NO_ACTION (all metrics normal)
```

---

## Configuration Files

### settings.yaml

Application-wide settings:
```yaml
app:
  name: "Auto Scaling System"
  version: "1.0.0"
  host: "0.0.0.0"
  port: 8000
  debug: false

monitoring:
  interval_seconds: 10
  history_size: 100
  metrics_retention_minutes: 60

scaling:
  min_instances: 1
  max_instances: 20
  cooldown_seconds: 60
  evaluation_periods: 2
```

### scaling-policy.yaml

Scaling policy definitions:
```yaml
policies:
  target_tracking:
    enabled: true
    metric: "cpu_utilization"
    target_value: 60.0
    scale_out_cooldown: 60
    scale_in_cooldown: 120

  step_scaling:
    enabled: true
    metric: "cpu_utilization"
    scale_out_steps:
      - lower_bound: 60
        upper_bound: 75
        adjustment: 1
      - lower_bound: 75
        upper_bound: 90
        adjustment: 2
      - lower_bound: 90
        adjustment: 4
    scale_in_steps:
      - upper_bound: 30
        adjustment: -2
      - lower_bound: 30
        upper_bound: 45
        adjustment: -1

  simple_scaling:
    enabled: true
    scale_out_threshold: 80.0
    scale_in_threshold: 30.0
    scale_out_adjustment: 2
    scale_in_adjustment: -1
    cooldown_seconds: 90
```

### thresholds.yaml

Alert and health check thresholds:
```yaml
thresholds:
  cpu_utilization:
    warning: 70
    critical: 90
  memory_usage:
    warning: 80
    critical: 95
  request_rate:
    warning: 1000
    critical: 2000
  response_time:
    warning: 500
    critical: 2000

health_check:
  healthy_threshold: 2
  unhealthy_threshold: 3
  interval_seconds: 30
  timeout_seconds: 5
```

---

## API Endpoints

### System Status

- `GET /api/health` - Health check endpoint
- `GET /api/status` - Full system status
- `WS /ws` - WebSocket for real-time updates

### Metrics

- `GET /api/metrics/current` - Current metrics snapshot
- `GET /api/metrics/history` - Metrics history
- `GET /api/metrics/average` - Averaged metrics

### Instances

- `GET /api/instances` - List all instances
- `GET /api/instances/{instance_id}` - Get specific instance

### Scaling

- `GET /api/scaling/events` - Scaling event history
- `GET /api/scaling/decision` - Last scaling decision
- `POST /api/scaling/manual` - Manual scale action

### Alerts

- `GET /api/alerts` - Alert log with filtering

### Simulation

- `POST /api/simulate/traffic` - Inject traffic spike/drop

---

## Use Cases

### 1. Web Application Auto Scaling

**Scenario**: E-commerce website with variable traffic patterns

**Configuration**:
- Target tracking on CPU utilization (target: 60%)
- Step scaling as backup for sudden spikes
- Min instances: 2, Max instances: 20

**Benefits**:
- Maintains consistent performance during traffic spikes
- Reduces costs during off-peak hours
- Automatic recovery from instance failures

### 2. API Service Scaling

**Scenario**: REST API with predictable daily patterns

**Configuration**:
- Simple scaling on CPU (scale-out at 80%, scale-in at 30%)
- Response time alerts for SLA monitoring
- Min instances: 3, Max instances: 10

**Benefits**:
- Simple, predictable scaling behavior
- SLA monitoring via alerts
- Cost-effective baseline capacity

### 3. Batch Processing

**Scenario**: Background job processing with queue-based scaling

**Configuration**:
- Target tracking on request rate (queue length)
- Aggressive scale-out for job backlog
- Conservative scale-in to prevent job starvation

**Benefits**:
- Processes jobs quickly during backlog
- Minimizes idle resources
- Prevents job timeouts

### 4. Microservices Architecture

**Scenario**: Multiple services with different scaling needs

**Configuration**:
- Per-service policy configurations
- Service-specific metrics (CPU, memory, custom)
- Independent min/max per service

**Benefits**:
- Right-sized resources per service
- Isolated failure domains
- Cost optimization

---

## Production Considerations

### Security

1. **API Authentication**: Add JWT/OAuth to API endpoints
2. **WebSocket Security**: Implement WS authentication
3. **RBAC**: Role-based access control for manual scaling
4. **Secrets Management**: Use vault for sensitive config

### Reliability

1. **Persistence**: Store events/alerts in database
2. **Leader Election**: Single controller in multi-instance deployment
3. **Graceful Shutdown**: Complete in-flight scaling before exit
4. **Circuit Breakers**: Prevent cascading failures

### Monitoring

1. **Metrics Export**: Export to Prometheus/CloudWatch
2. **Distributed Tracing**: Trace scaling decisions
3. **Log Aggregation**: Centralize logs for debugging
4. **Health Checks**: Kubernetes-style readiness/liveness probes

### Scalability

1. **Horizontal Scaling**: Multiple controller instances
2. **Sharding**: Partition instances across controllers
3. **Caching**: Cache metrics for high-frequency queries
4. **Rate Limiting**: Protect API from abuse

---

## Testing

### Unit Testing

Test individual components:
- ScalingEvaluator policy logic
- AlertManager threshold evaluation
- MetricsCollector averaging
- AutoScalingGroup state management

### Integration Testing

Test component interactions:
- Full control loop execution
- Policy priority ordering
- Cooldown enforcement
- Alert lifecycle

### Load Testing

Test under realistic conditions:
- Sustained high load
- Rapid traffic fluctuations
- Instance failure simulation
- Network partition recovery

### Chaos Testing

Test failure scenarios:
- Controller crash
- Metrics collector failure
- API unavailability
- Configuration errors

---

## Troubleshooting

### Common Issues

**Issue**: Instances not scaling despite high CPU

**Possible Causes**:
- Cooldown period active
- At max instance limit
- Policy disabled
- Metrics not being collected

**Debug Steps**:
1. Check `/api/status` for last decision
2. Verify policy configuration
3. Check metrics history
4. Review cooldown timers

**Issue**: Frequent scaling oscillation

**Possible Causes**:
- Cooldown too short
- Target too aggressive
- Metric noise
- Multiple policies conflicting

**Debug Steps**:
1. Increase cooldown period
2. Widen target tracking tolerance
3. Increase evaluation periods
4. Disable conflicting policies

**Issue**: Instances marked unhealthy

**Possible Causes**:
- Health check thresholds too strict
- Actual instance issues
- Network problems
- Resource exhaustion

**Debug Steps**:
1. Check instance metrics
2. Review health check configuration
3. Verify network connectivity
4. Check system logs

---

## Extending the System

### Custom Metrics

Add new metrics to `Metrics` dataclass:
```python
@dataclass
class Metrics:
    # ... existing fields ...
    custom_metric: float = 0.0
```

Update `MetricsCollector._collect()` to gather the metric.

### Custom Policies

Add new policy type to `ScalingPolicyType` enum:
```python
class ScalingPolicyType(str, Enum):
    # ... existing types ...
    CUSTOM_POLICY = "custom_policy"
```

Implement evaluation logic in `ScalingEvaluator`.

### Custom Alert Rules

Extend `AlertManager.evaluate()` with custom logic:
```python
def evaluate(self, metrics: Metrics) -> list[Alert]:
    # ... existing checks ...
    if self._custom_condition(metrics):
        # Create custom alert
```

### Cloud Provider Integration

Replace simulation in `AutoScalingGroup`:
```python
async def _launch_instance(self) -> Optional[Instance]:
    # Use cloud provider SDK
    response = ec2.run_instances(...)
    # Create Instance from response
```

---

## Performance Considerations

### Metrics Collection

- **Interval**: Balance between responsiveness and overhead
- **History Size**: Limit memory usage (default: 100 samples)
- **Averaging Window**: Smooth noise without lag (default: 5 periods)

### Scaling Decisions

- **Cooldown**: Prevent oscillation (default: 60s)
- **Evaluation Periods**: Average multiple samples (default: 2)
- **Policy Priority**: Evaluate expensive policies last

### Instance Management

- **Batch Operations**: Launch/terminate in parallel
- **Health Check Interval**: Balance responsiveness and load (default: 30s)
- **Optimization Frequency**: Don't optimize every cycle

---

## License

[Add your license here]

## Contributing

[Add contribution guidelines here]
