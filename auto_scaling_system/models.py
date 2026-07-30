"""Data models for the Auto Scaling System."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class InstanceStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    TERMINATED = "terminated"


class ScalingAction(str, Enum):
    SCALE_OUT = "scale_out"
    SCALE_IN = "scale_in"
    NO_ACTION = "no_action"


class ScalingPolicyType(str, Enum):
    TARGET_TRACKING = "target_tracking"
    STEP_SCALING = "step_scaling"
    SIMPLE_SCALING = "simple_scaling"


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class AlertSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class Metrics:
    """Real-time system metrics snapshot."""

    cpu_utilization: float = 0.0       # percent
    memory_usage: float = 0.0          # percent
    request_rate: float = 0.0          # requests per second
    response_time: float = 0.0         # milliseconds
    active_connections: int = 0
    error_rate: float = 0.0            # percent
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "cpu_utilization": round(self.cpu_utilization, 2),
            "memory_usage": round(self.memory_usage, 2),
            "request_rate": round(self.request_rate, 2),
            "response_time": round(self.response_time, 2),
            "active_connections": self.active_connections,
            "error_rate": round(self.error_rate, 2),
            "timestamp": self.timestamp,
        }


@dataclass
class Instance:
    """Represents a single compute instance in the auto scaling group."""

    instance_id: str
    name: str = ""
    status: InstanceStatus = InstanceStatus.PENDING
    health: HealthStatus = HealthStatus.UNKNOWN
    cpu_utilization: float = 0.0
    memory_usage: float = 0.0
    launch_time: float = field(default_factory=time.time)
    consecutive_healthy: int = 0
    consecutive_unhealthy: int = 0

    def to_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "name": self.name,
            "status": self.status.value,
            "health": self.health.value,
            "cpu_utilization": round(self.cpu_utilization, 2),
            "memory_usage": round(self.memory_usage, 2),
            "launch_time": self.launch_time,
            "uptime_seconds": round(time.time() - self.launch_time, 1),
        }


@dataclass
class ScalingDecision:
    """Result of the scaling evaluation logic."""

    action: ScalingAction
    policy_type: ScalingPolicyType
    reason: str
    adjustment: int = 0               # positive = scale out, negative = scale in
    current_metric_value: float = 0.0
    threshold_value: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "action": self.action.value,
            "policy_type": self.policy_type.value,
            "reason": self.reason,
            "adjustment": self.adjustment,
            "current_metric_value": round(self.current_metric_value, 2),
            "threshold_value": round(self.threshold_value, 2),
            "timestamp": self.timestamp,
        }


@dataclass
class ScalingEvent:
    """A record of a completed scaling operation."""

    event_id: str
    action: ScalingAction
    instances_before: int
    instances_after: int
    policy_type: ScalingPolicyType
    reason: str
    success: bool
    timestamp: float = field(default_factory=time.time)
    duration_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "action": self.action.value,
            "instances_before": self.instances_before,
            "instances_after": self.instances_after,
            "policy_type": self.policy_type.value,
            "reason": self.reason,
            "success": self.success,
            "timestamp": self.timestamp,
            "duration_seconds": round(self.duration_seconds, 3),
        }


@dataclass
class Alert:
    """A monitoring alert triggered by threshold breach."""

    alert_id: str
    severity: AlertSeverity
    metric: str
    message: str
    value: float
    threshold: float
    resolved: bool = False
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "severity": self.severity.value,
            "metric": self.metric,
            "message": self.message,
            "value": round(self.value, 2),
            "threshold": round(self.threshold, 2),
            "resolved": self.resolved,
            "timestamp": self.timestamp,
        }


@dataclass
class AutoScalingGroupState:
    """Full state snapshot of the auto scaling group."""

    desired_capacity: int
    min_size: int
    max_size: int
    instances: list[Instance]
    last_scale_time: Optional[float] = None
    active_policy: Optional[ScalingPolicyType] = None

    @property
    def running_count(self) -> int:
        return sum(1 for i in self.instances if i.status == InstanceStatus.RUNNING)

    @property
    def healthy_count(self) -> int:
        return sum(
            1
            for i in self.instances
            if i.status == InstanceStatus.RUNNING and i.health == HealthStatus.HEALTHY
        )
