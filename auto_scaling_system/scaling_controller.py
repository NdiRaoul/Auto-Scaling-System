"""
Scaling Controller — the brain of the system.
Orchestrates the full 5-step workflow:
  Monitor → Evaluate → Decide → Execute → Optimize
Runs as a continuous background loop.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

from .alert_manager import AlertManager
from .auto_scaling_group import AutoScalingGroup
from .config import ScalingPolicyConfig, Settings, ThresholdsConfig
from .metrics_collector import MetricsCollector
from .models import ScalingDecision, ScalingEvent
from .scaling_evaluator import ScalingEvaluator

logger = logging.getLogger(__name__)


class ScalingController:
    """
    Central orchestrator.  Wires all components together and drives
    the evaluation loop every *settings.monitoring_interval* seconds.
    """

    def __init__(
        self,
        settings: Settings,
        policy_config: ScalingPolicyConfig,
        thresholds_config: ThresholdsConfig,
    ) -> None:
        self._settings = settings
        self._running = False
        self._loop_task: asyncio.Task | None = None
        self._cycle_count = 0
        self._last_decision: Optional[ScalingDecision] = None
        self._last_event: Optional[ScalingEvent] = None

        # Instantiate all subsystems
        self.metrics_collector = MetricsCollector(
            history_size=settings.history_size,
            interval_seconds=settings.monitoring_interval,
        )
        self.asg = AutoScalingGroup(settings, thresholds_config)
        self.evaluator = ScalingEvaluator(policy_config, thresholds_config)
        self.alert_manager = AlertManager(thresholds_config)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start all subsystems and the controller loop."""
        if self._running:
            return
        self._running = True

        # Step 1: start metric collection
        await self.metrics_collector.start()
        # Start health-check loop
        await self.asg.start()

        # Wait for the first metrics sample before starting the eval loop
        for _ in range(20):
            if self.metrics_collector.current():
                break
            await asyncio.sleep(0.5)

        self._loop_task = asyncio.create_task(self._control_loop(), name="scaling-controller")
        logger.info("ScalingController started")

    async def stop(self) -> None:
        """Gracefully stop all subsystems."""
        self._running = False
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        await self.metrics_collector.stop()
        await self.asg.stop()
        logger.info("ScalingController stopped")

    # ------------------------------------------------------------------
    # Main control loop
    # ------------------------------------------------------------------

    async def _control_loop(self) -> None:
        """
        Continuous Monitoring & Feedback Loop as shown in the architecture diagram.
        Each cycle: Monitor → Evaluate → Decide → Execute → Optimize
        """
        while self._running:
            try:
                cycle_start = time.time()
                self._cycle_count += 1

                # ── Step 1: MONITOR ─────────────────────────────────────
                metrics = self.metrics_collector.average(
                    window=self._settings.evaluation_periods
                )

                # Check alerts
                self.alert_manager.evaluate(metrics)

                # ── Step 2 & 3: EVALUATE → DECIDE ───────────────────────
                decision = self.evaluator.evaluate(
                    metrics=metrics,
                    current_instances=self.asg.running_count,
                    last_scale_time=self.asg.last_scale_time,
                )
                self._last_decision = decision

                logger.debug(
                    "Cycle %d — %s: %s",
                    self._cycle_count,
                    decision.action.value,
                    decision.reason,
                )

                # ── Step 4: EXECUTE ──────────────────────────────────────
                event = await self.asg.apply_decision(decision)
                if event:
                    self._last_event = event

                # ── Step 5: OPTIMIZE ─────────────────────────────────────
                await self.asg.optimize()

            except Exception:
                logger.exception("Error in scaling controller loop (cycle %d)", self._cycle_count)

            # Sleep until the next evaluation cycle
            elapsed = time.time() - cycle_start
            sleep_time = max(0.0, self._settings.monitoring_interval - elapsed)
            await asyncio.sleep(sleep_time)

    # ------------------------------------------------------------------
    # Status & diagnostics
    # ------------------------------------------------------------------

    def status(self) -> dict:
        metrics = self.metrics_collector.current()
        asg_state = self.asg.get_state()
        return {
            "controller": {
                "running": self._running,
                "cycle_count": self._cycle_count,
                "monitoring_interval_seconds": self._settings.monitoring_interval,
            },
            "instances": {
                "running": asg_state.running_count,
                "healthy": asg_state.healthy_count,
                "min": asg_state.min_size,
                "max": asg_state.max_size,
                "last_scale_time": asg_state.last_scale_time,
            },
            "metrics": metrics.to_dict() if metrics else None,
            "last_decision": self._last_decision.to_dict() if self._last_decision else None,
            "last_event": self._last_event.to_dict() if self._last_event else None,
            "active_alerts": self.alert_manager.active_alert_count(),
        }
