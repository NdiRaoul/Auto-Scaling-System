"""
Alert Manager — monitors metrics against thresholds and fires alerts.
Part of the continuous monitoring & feedback loop.
"""

from __future__ import annotations

import logging
import uuid
from collections import deque
from typing import Deque

from .config import ThresholdsConfig
from .models import Alert, AlertSeverity, Metrics

logger = logging.getLogger(__name__)


class AlertManager:
    """
    Checks each metrics snapshot against configured thresholds and
    maintains an in-memory alert log (warning / critical).
    """

    def __init__(self, thresholds: ThresholdsConfig, max_alerts: int = 500) -> None:
        self._thresholds = thresholds
        self._alerts: Deque[Alert] = deque(maxlen=max_alerts)
        self._active_alert_keys: set[str] = set()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(self, metrics: Metrics) -> list[Alert]:
        """Check all metrics and return any new alerts raised this cycle."""
        new_alerts: list[Alert] = []

        checks = [
            ("cpu_utilization", metrics.cpu_utilization, self._thresholds.cpu),
            ("memory_usage", metrics.memory_usage, self._thresholds.memory),
            ("request_rate", metrics.request_rate, self._thresholds.request_rate),
            ("response_time", metrics.response_time, self._thresholds.response_time),
        ]

        active_keys_this_cycle: set[str] = set()

        for metric_name, value, thresholds in checks:
            critical = thresholds.get("critical", float("inf"))
            warning = thresholds.get("warning", float("inf"))

            if value >= critical:
                key = f"{metric_name}:critical"
                active_keys_this_cycle.add(key)
                if key not in self._active_alert_keys:
                    alert = self._make_alert(
                        severity=AlertSeverity.CRITICAL,
                        metric=metric_name,
                        message=f"CRITICAL: {metric_name}={value:.1f} exceeds critical threshold {critical}",
                        value=value,
                        threshold=critical,
                    )
                    self._alerts.append(alert)
                    self._active_alert_keys.add(key)
                    new_alerts.append(alert)
                    logger.critical("Alert CRITICAL: %s=%.1f (threshold=%.1f)", metric_name, value, critical)

            elif value >= warning:
                key = f"{metric_name}:warning"
                active_keys_this_cycle.add(key)
                if key not in self._active_alert_keys:
                    alert = self._make_alert(
                        severity=AlertSeverity.WARNING,
                        metric=metric_name,
                        message=f"WARNING: {metric_name}={value:.1f} exceeds warning threshold {warning}",
                        value=value,
                        threshold=warning,
                    )
                    self._alerts.append(alert)
                    self._active_alert_keys.add(key)
                    new_alerts.append(alert)
                    logger.warning("Alert WARNING: %s=%.1f (threshold=%.1f)", metric_name, value, warning)

        # Auto-resolve alerts whose metric is back in range
        resolved_keys = self._active_alert_keys - active_keys_this_cycle
        for key in resolved_keys:
            self._resolve_alert(key)
        self._active_alert_keys -= resolved_keys

        return new_alerts

    def get_alerts(
        self,
        limit: int = 100,
        severity: AlertSeverity | None = None,
        include_resolved: bool = True,
    ) -> list[Alert]:
        alerts = list(self._alerts)
        if severity:
            alerts = [a for a in alerts if a.severity == severity]
        if not include_resolved:
            alerts = [a for a in alerts if not a.resolved]
        return alerts[-limit:]

    def active_alert_count(self) -> int:
        return len(self._active_alert_keys)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_alert(
        severity: AlertSeverity,
        metric: str,
        message: str,
        value: float,
        threshold: float,
    ) -> Alert:
        return Alert(
            alert_id=str(uuid.uuid4())[:8],
            severity=severity,
            metric=metric,
            message=message,
            value=value,
            threshold=threshold,
        )

    def _resolve_alert(self, key: str) -> None:
        metric, severity = key.split(":")
        for alert in reversed(self._alerts):
            if alert.metric == metric and alert.severity.value == severity and not alert.resolved:
                alert.resolved = True
                logger.info("Alert resolved: %s (%s)", metric, severity)
                break
