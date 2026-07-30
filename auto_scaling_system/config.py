"""Configuration loader for the Auto Scaling System."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Resolve config directory relative to the project root
_PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_DIR = _PROJECT_ROOT / "config"


def _load_yaml(filename: str) -> dict[str, Any]:
    """Load a YAML config file, return empty dict if not found."""
    path = CONFIG_DIR / filename
    if not path.exists():
        logger.warning("Config file not found: %s", path)
        return {}
    with open(path) as f:
        return yaml.safe_load(f) or {}


class Settings:
    """Application-wide settings loaded from settings.yaml."""

    def __init__(self) -> None:
        raw = _load_yaml("settings.yaml")
        app = raw.get("app", {})
        monitoring = raw.get("monitoring", {})
        scaling = raw.get("scaling", {})

        self.app_name: str = app.get("name", "Auto Scaling System")
        self.app_version: str = app.get("version", "1.0.0")
        self.host: str = os.getenv("HOST", app.get("host", "0.0.0.0"))
        self.port: int = int(os.getenv("PORT", app.get("port", 8000)))
        self.debug: bool = app.get("debug", False)

        self.monitoring_interval: int = monitoring.get("interval_seconds", 10)
        self.history_size: int = monitoring.get("history_size", 100)
        self.metrics_retention_minutes: int = monitoring.get("metrics_retention_minutes", 60)

        self.min_instances: int = scaling.get("min_instances", 1)
        self.max_instances: int = scaling.get("max_instances", 20)
        self.cooldown_seconds: int = scaling.get("cooldown_seconds", 60)
        self.evaluation_periods: int = scaling.get("evaluation_periods", 2)


class ScalingPolicyConfig:
    """Scaling policy rules loaded from scaling-policy.yaml."""

    def __init__(self) -> None:
        raw = _load_yaml("scaling-policy.yaml")
        policies = raw.get("policies", {})

        tt = policies.get("target_tracking", {})
        self.tt_enabled: bool = tt.get("enabled", True)
        self.tt_metric: str = tt.get("metric", "cpu_utilization")
        self.tt_target: float = tt.get("target_value", 60.0)
        self.tt_scale_out_cooldown: int = tt.get("scale_out_cooldown", 60)
        self.tt_scale_in_cooldown: int = tt.get("scale_in_cooldown", 120)

        ss = policies.get("step_scaling", {})
        self.step_enabled: bool = ss.get("enabled", True)
        self.step_metric: str = ss.get("metric", "cpu_utilization")
        self.step_out_steps: list[dict] = ss.get("scale_out_steps", [])
        self.step_in_steps: list[dict] = ss.get("scale_in_steps", [])

        simp = policies.get("simple_scaling", {})
        self.simple_enabled: bool = simp.get("enabled", True)
        self.simple_scale_out_threshold: float = simp.get("scale_out_threshold", 80.0)
        self.simple_scale_in_threshold: float = simp.get("scale_in_threshold", 30.0)
        self.simple_scale_out_adj: int = simp.get("scale_out_adjustment", 2)
        self.simple_scale_in_adj: int = simp.get("scale_in_adjustment", -1)
        self.simple_cooldown: int = simp.get("cooldown_seconds", 90)


class ThresholdsConfig:
    """Alert and scaling thresholds loaded from thresholds.yaml."""

    def __init__(self) -> None:
        raw = _load_yaml("thresholds.yaml")
        t = raw.get("thresholds", {})

        self.cpu: dict[str, float] = t.get("cpu_utilization", {})
        self.memory: dict[str, float] = t.get("memory_usage", {})
        self.request_rate: dict[str, float] = t.get("request_rate", {})
        self.response_time: dict[str, float] = t.get("response_time", {})

        hc = raw.get("health_check", {})
        self.hc_healthy_threshold: int = hc.get("healthy_threshold", 2)
        self.hc_unhealthy_threshold: int = hc.get("unhealthy_threshold", 3)
        self.hc_interval: int = hc.get("interval_seconds", 30)
        self.hc_timeout: int = hc.get("timeout_seconds", 5)


# Module-level singletons — import these directly
settings = Settings()
policy_config = ScalingPolicyConfig()
thresholds_config = ThresholdsConfig()
