"""
Step 1 – MONITOR
Collects real-time metrics (CPU, Memory, Request Rate, Response Time).
In production this would integrate with CloudWatch / Prometheus / Datadog.
Here we use psutil for real host metrics and simulate request-level metrics.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import deque
from typing import Deque

import psutil

from .models import Metrics

logger = logging.getLogger(__name__)


class MetricsCollector:
    """
    Collects system metrics on a configurable interval and maintains
    a rolling history window for trend analysis.
    """

    def __init__(self, history_size: int = 100, interval_seconds: int = 10) -> None:
        self.history_size = history_size
        self.interval_seconds = interval_seconds
        self._history: Deque[Metrics] = deque(maxlen=history_size)
        self._running = False
        self._task: asyncio.Task | None = None

        # Simulated traffic state (smoothed random walk)
        self._sim_rps: float = 100.0
        self._sim_response_ms: float = 120.0
        self._sim_connections: int = 50
        self._sim_error_rate: float = 0.5

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the background collection loop."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._collection_loop(), name="metrics-collector")
        logger.info("MetricsCollector started (interval=%ds)", self.interval_seconds)

    async def stop(self) -> None:
        """Stop the background collection loop gracefully."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("MetricsCollector stopped")

    def current(self) -> Metrics | None:
        """Return the most recently collected metrics snapshot."""
        return self._history[-1] if self._history else None

    def history(self, n: int | None = None) -> list[Metrics]:
        """Return the last *n* snapshots (all if n is None)."""
        items = list(self._history)
        return items[-n:] if n else items

    def average(self, window: int = 5) -> Metrics:
        """Return a Metrics object with averaged values over the last *window* samples."""
        recent = list(self._history)[-window:]
        if not recent:
            return Metrics()
        count = len(recent)
        return Metrics(
            cpu_utilization=sum(m.cpu_utilization for m in recent) / count,
            memory_usage=sum(m.memory_usage for m in recent) / count,
            request_rate=sum(m.request_rate for m in recent) / count,
            response_time=sum(m.response_time for m in recent) / count,
            active_connections=int(sum(m.active_connections for m in recent) / count),
            error_rate=sum(m.error_rate for m in recent) / count,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _collection_loop(self) -> None:
        while self._running:
            try:
                metrics = await self._collect()
                self._history.append(metrics)
                logger.debug(
                    "Metrics collected — CPU=%.1f%% MEM=%.1f%% RPS=%.0f RT=%.0fms",
                    metrics.cpu_utilization,
                    metrics.memory_usage,
                    metrics.request_rate,
                    metrics.response_time,
                )
            except Exception:
                logger.exception("Error collecting metrics")
            await asyncio.sleep(self.interval_seconds)

    async def _collect(self) -> Metrics:
        """Gather real host metrics and blend with simulated traffic metrics."""
        # Real host metrics via psutil
        cpu = psutil.cpu_percent(interval=1)
        mem = psutil.virtual_memory().percent

        # Simulate application-level traffic with a random walk
        self._sim_rps = max(10, min(2000, self._sim_rps + random.gauss(0, 30)))
        self._sim_response_ms = max(10, min(5000, self._sim_response_ms + random.gauss(0, 20)))
        self._sim_connections = max(1, int(self._sim_connections + random.gauss(0, 10)))
        self._sim_error_rate = max(0.0, min(50.0, self._sim_error_rate + random.gauss(0, 0.2)))

        return Metrics(
            cpu_utilization=cpu,
            memory_usage=mem,
            request_rate=round(self._sim_rps, 2),
            response_time=round(self._sim_response_ms, 2),
            active_connections=self._sim_connections,
            error_rate=round(self._sim_error_rate, 2),
            timestamp=time.time(),
        )

    def inject_traffic_spike(self, multiplier: float = 3.0) -> None:
        """Simulate a sudden traffic spike (useful for testing scale-out)."""
        self._sim_rps *= multiplier
        self._sim_response_ms *= multiplier * 0.8
        self._sim_connections = int(self._sim_connections * multiplier)
        logger.info("Traffic spike injected (x%.1f)", multiplier)

    def inject_traffic_drop(self, factor: float = 0.2) -> None:
        """Simulate a sudden traffic drop (useful for testing scale-in)."""
        self._sim_rps *= factor
        self._sim_response_ms *= factor * 1.2
        self._sim_connections = max(1, int(self._sim_connections * factor))
        logger.info("Traffic drop injected (x%.1f)", factor)
