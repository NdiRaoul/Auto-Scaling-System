"""
Steps 4 & 5 – EXECUTE then OPTIMIZE
Manages the pool of instances: launches, terminates, and health-checks them.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from typing import Optional

from .config import Settings, ThresholdsConfig
from .models import (
    AutoScalingGroupState,
    HealthStatus,
    Instance,
    InstanceStatus,
    ScalingAction,
    ScalingDecision,
    ScalingEvent,
)

logger = logging.getLogger(__name__)


class AutoScalingGroup:
    """
    Simulates an auto-scaling group of compute instances.
    In production, replace _launch_instance / _terminate_instance with
    real cloud provider SDK calls (boto3, google-cloud, azure-sdk, etc.).
    """

    def __init__(self, settings: Settings, thresholds: ThresholdsConfig) -> None:
        self._settings = settings
        self._thresholds = thresholds
        self._instances: dict[str, Instance] = {}
        self._scaling_events: list[ScalingEvent] = []
        self._last_scale_time: Optional[float] = None
        self._health_task: asyncio.Task | None = None
        self._running = False
        self._instance_counter = 0

        # Boot with min_instances
        for _ in range(settings.min_instances):
            inst = self._create_instance()
            inst.status = InstanceStatus.RUNNING
            inst.health = HealthStatus.HEALTHY
            self._instances[inst.instance_id] = inst

        logger.info(
            "AutoScalingGroup ready — min=%d max=%d initial=%d",
            settings.min_instances,
            settings.max_instances,
            len(self._instances),
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._health_task = asyncio.create_task(
            self._health_check_loop(), name="health-checker"
        )

    async def stop(self) -> None:
        self._running = False
        if self._health_task:
            self._health_task.cancel()
            try:
                await self._health_task
            except asyncio.CancelledError:
                pass

    # ------------------------------------------------------------------
    # Scaling execution (Step 4)
    # ------------------------------------------------------------------

    async def apply_decision(self, decision: ScalingDecision) -> Optional[ScalingEvent]:
        """Execute a scaling decision and record the event."""
        if decision.action == ScalingAction.NO_ACTION:
            return None

        before = self.running_count
        start = time.time()
        event_id = str(uuid.uuid4())[:8]

        if decision.action == ScalingAction.SCALE_OUT:
            launched = await self._scale_out(decision.adjustment)
            action = ScalingAction.SCALE_OUT
            after = before + launched
            success = launched > 0
        else:
            terminated = await self._scale_in(abs(decision.adjustment))
            action = ScalingAction.SCALE_IN
            after = before - terminated
            success = terminated > 0

        self._last_scale_time = time.time()
        event = ScalingEvent(
            event_id=event_id,
            action=action,
            instances_before=before,
            instances_after=after,
            policy_type=decision.policy_type,
            reason=decision.reason,
            success=success,
            duration_seconds=time.time() - start,
        )
        self._scaling_events.append(event)

        logger.info(
            "Scaling event [%s]: %s %d→%d (%s)",
            event_id,
            action.value,
            before,
            after,
            decision.reason,
        )
        return event

    # ------------------------------------------------------------------
    # Optimization (Step 5) – rebalance unhealthy instances
    # ------------------------------------------------------------------

    async def optimize(self) -> None:
        """
        Replace unhealthy instances to maintain desired capacity and performance.
        Called periodically by the scaling controller after each evaluation cycle.
        """
        unhealthy = [
            i for i in self._instances.values()
            if i.status == InstanceStatus.RUNNING and i.health == HealthStatus.UNHEALTHY
        ]
        for inst in unhealthy:
            logger.warning("Replacing unhealthy instance %s", inst.instance_id)
            inst.status = InstanceStatus.TERMINATED
            new_inst = await self._launch_instance()
            if new_inst:
                self._instances[new_inst.instance_id] = new_inst

    # ------------------------------------------------------------------
    # State queries
    # ------------------------------------------------------------------

    @property
    def running_count(self) -> int:
        return sum(1 for i in self._instances.values() if i.status == InstanceStatus.RUNNING)

    @property
    def healthy_count(self) -> int:
        return sum(
            1
            for i in self._instances.values()
            if i.status == InstanceStatus.RUNNING and i.health == HealthStatus.HEALTHY
        )

    @property
    def last_scale_time(self) -> Optional[float]:
        return self._last_scale_time

    def get_state(self) -> AutoScalingGroupState:
        return AutoScalingGroupState(
            desired_capacity=self.running_count,
            min_size=self._settings.min_instances,
            max_size=self._settings.max_instances,
            instances=list(self._instances.values()),
            last_scale_time=self._last_scale_time,
        )

    def get_events(self, limit: int = 50) -> list[ScalingEvent]:
        return self._scaling_events[-limit:]

    def get_instance(self, instance_id: str) -> Optional[Instance]:
        return self._instances.get(instance_id)

    # ------------------------------------------------------------------
    # Internal: launch / terminate
    # ------------------------------------------------------------------

    async def _scale_out(self, count: int) -> int:
        """Launch up to *count* new instances, respecting max_instances."""
        current = self.running_count
        can_add = self._settings.max_instances - current
        to_add = min(count, can_add)

        if to_add <= 0:
            logger.warning("Already at max instances (%d)", self._settings.max_instances)
            return 0

        launched = 0
        tasks = [self._launch_instance() for _ in range(to_add)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Instance):
                self._instances[result.instance_id] = result
                launched += 1
        return launched

    async def _scale_in(self, count: int) -> int:
        """Terminate up to *count* instances, respecting min_instances."""
        current = self.running_count
        can_remove = current - self._settings.min_instances
        to_remove = min(count, can_remove)

        if to_remove <= 0:
            logger.warning("Already at min instances (%d)", self._settings.min_instances)
            return 0

        # Prefer to terminate the least-loaded instances first
        candidates = sorted(
            [i for i in self._instances.values() if i.status == InstanceStatus.RUNNING],
            key=lambda i: i.cpu_utilization,
        )[:to_remove]

        terminated = 0
        for inst in candidates:
            if await self._terminate_instance(inst):
                terminated += 1
        return terminated

    async def _launch_instance(self) -> Optional[Instance]:
        """Simulate launching a new instance (replace with real API call)."""
        self._instance_counter += 1
        instance_id = f"i-{uuid.uuid4().hex[:8]}"
        name = f"web-server-{self._instance_counter:02d}"
        inst = Instance(instance_id=instance_id, name=name, status=InstanceStatus.PENDING)
        self._instances[instance_id] = inst

        # Simulate startup delay (5-15 seconds in sim, would be minutes in prod)
        await asyncio.sleep(random.uniform(0.5, 1.5))

        inst.status = InstanceStatus.RUNNING
        inst.health = HealthStatus.HEALTHY
        inst.cpu_utilization = random.uniform(5, 20)
        inst.memory_usage = random.uniform(20, 40)
        logger.info("Instance launched: %s (%s)", instance_id, name)
        return inst

    async def _terminate_instance(self, inst: Instance) -> bool:
        """Simulate terminating an instance (replace with real API call)."""
        inst.status = InstanceStatus.STOPPING
        await asyncio.sleep(0.3)
        inst.status = InstanceStatus.TERMINATED
        logger.info("Instance terminated: %s", inst.instance_id)
        return True

    # ------------------------------------------------------------------
    # Health check loop
    # ------------------------------------------------------------------

    async def _health_check_loop(self) -> None:
        """Periodically simulate health checks on all running instances."""
        interval = self._thresholds.hc_interval
        healthy_thresh = self._thresholds.hc_healthy_threshold
        unhealthy_thresh = self._thresholds.hc_unhealthy_threshold

        while self._running:
            try:
                for inst in list(self._instances.values()):
                    if inst.status != InstanceStatus.RUNNING:
                        continue
                    self._simulate_instance_metrics(inst)
                    healthy = self._check_instance_health(inst)
                    if healthy:
                        inst.consecutive_healthy += 1
                        inst.consecutive_unhealthy = 0
                        if inst.consecutive_healthy >= healthy_thresh:
                            inst.health = HealthStatus.HEALTHY
                    else:
                        inst.consecutive_unhealthy += 1
                        inst.consecutive_healthy = 0
                        if inst.consecutive_unhealthy >= unhealthy_thresh:
                            inst.health = HealthStatus.UNHEALTHY
                            logger.warning("Instance %s marked UNHEALTHY", inst.instance_id)
            except Exception:
                logger.exception("Error in health check loop")
            await asyncio.sleep(interval)

    def _simulate_instance_metrics(self, inst: Instance) -> None:
        """Drift instance CPU/memory values with a random walk."""
        inst.cpu_utilization = max(0.0, min(100.0, inst.cpu_utilization + random.gauss(0, 5)))
        inst.memory_usage = max(0.0, min(100.0, inst.memory_usage + random.gauss(0, 3)))

    def _check_instance_health(self, inst: Instance) -> bool:
        """Return True if the instance passes the health check."""
        # Simulate occasional failures (~5% chance)
        if random.random() < 0.05:
            return False
        return inst.cpu_utilization < 95.0 and inst.memory_usage < 95.0

    def _create_instance(self) -> Instance:
        self._instance_counter += 1
        instance_id = f"i-{uuid.uuid4().hex[:8]}"
        name = f"web-server-{self._instance_counter:02d}"
        return Instance(instance_id=instance_id, name=name)
