"""
Steps 2 & 3 – EVALUATE then DECIDE
Compares current metrics against scaling rules and decides what action to take.
Supports three policy types: Target Tracking, Step Scaling, Simple Scaling.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from .config import ScalingPolicyConfig, ThresholdsConfig
from .models import Metrics, ScalingAction, ScalingDecision, ScalingPolicyType

logger = logging.getLogger(__name__)


class ScalingEvaluator:
    """
    Evaluates metrics against configured policies and returns a ScalingDecision.
    Policies are evaluated in priority order: Target Tracking → Step → Simple.
    The first policy that requires an action wins.
    """

    def __init__(
        self,
        policy_config: ScalingPolicyConfig,
        thresholds_config: ThresholdsConfig,
    ) -> None:
        self._policy = policy_config
        self._thresholds = thresholds_config

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        metrics: Metrics,
        current_instances: int,
        last_scale_time: Optional[float],
    ) -> ScalingDecision:
        """
        Run the full evaluation pipeline and return the best scaling decision.

        Cooldown is checked first — if we're still within the cooldown window
        no further scaling is permitted regardless of metrics.
        """
        if self._in_cooldown(last_scale_time):
            remaining = self._policy.tt_scale_out_cooldown - (time.time() - (last_scale_time or 0))
            return ScalingDecision(
                action=ScalingAction.NO_ACTION,
                policy_type=ScalingPolicyType.TARGET_TRACKING,
                reason=f"In cooldown period — {remaining:.0f}s remaining",
                current_metric_value=metrics.cpu_utilization,
                threshold_value=0,
            )

        # Priority 1: Target Tracking
        if self._policy.tt_enabled:
            decision = self._target_tracking(metrics, current_instances)
            if decision.action != ScalingAction.NO_ACTION:
                return decision

        # Priority 2: Step Scaling
        if self._policy.step_enabled:
            decision = self._step_scaling(metrics, current_instances)
            if decision.action != ScalingAction.NO_ACTION:
                return decision

        # Priority 3: Simple Scaling
        if self._policy.simple_enabled:
            decision = self._simple_scaling(metrics, current_instances)
            if decision.action != ScalingAction.NO_ACTION:
                return decision

        return ScalingDecision(
            action=ScalingAction.NO_ACTION,
            policy_type=ScalingPolicyType.TARGET_TRACKING,
            reason="All metrics within acceptable range — no scaling needed",
            current_metric_value=metrics.cpu_utilization,
            threshold_value=self._policy.tt_target,
        )

    # ------------------------------------------------------------------
    # Policy implementations
    # ------------------------------------------------------------------

    def _target_tracking(self, metrics: Metrics, current_instances: int) -> ScalingDecision:
        """
        Target Tracking: maintain CPU at the configured target.
        Calculates the number of instances needed to bring the metric to target.
        """
        metric_value = self._get_metric(metrics, self._policy.tt_metric)
        target = self._policy.tt_target

        if metric_value > target * 1.1:          # 10% tolerance band
            # Proportional scale-out: how many instances needed?
            ideal = max(1, round(current_instances * (metric_value / target)))
            adjustment = max(1, ideal - current_instances)
            return ScalingDecision(
                action=ScalingAction.SCALE_OUT,
                policy_type=ScalingPolicyType.TARGET_TRACKING,
                reason=(
                    f"Target Tracking: {self._policy.tt_metric}={metric_value:.1f}% "
                    f"exceeds target {target:.1f}% — scale out by {adjustment}"
                ),
                adjustment=adjustment,
                current_metric_value=metric_value,
                threshold_value=target,
            )

        if metric_value < target * 0.5:          # 50% of target → scale in
            ideal = max(1, round(current_instances * (metric_value / target)))
            adjustment = min(-1, ideal - current_instances)
            return ScalingDecision(
                action=ScalingAction.SCALE_IN,
                policy_type=ScalingPolicyType.TARGET_TRACKING,
                reason=(
                    f"Target Tracking: {self._policy.tt_metric}={metric_value:.1f}% "
                    f"well below target {target:.1f}% — scale in by {abs(adjustment)}"
                ),
                adjustment=adjustment,
                current_metric_value=metric_value,
                threshold_value=target,
            )

        return ScalingDecision(
            action=ScalingAction.NO_ACTION,
            policy_type=ScalingPolicyType.TARGET_TRACKING,
            reason="Target Tracking: metric within acceptable range",
            current_metric_value=metric_value,
            threshold_value=target,
        )

    def _step_scaling(self, metrics: Metrics, current_instances: int) -> ScalingDecision:
        """
        Step Scaling: scale by a fixed number of instances based on metric ranges.
        """
        metric_value = self._get_metric(metrics, self._policy.step_metric)

        # Check scale-out steps (ascending thresholds)
        for step in sorted(self._policy.step_out_steps, key=lambda s: s["lower_bound"]):
            lower = step["lower_bound"]
            upper = step.get("upper_bound")
            if metric_value >= lower and (upper is None or metric_value < upper):
                adj = step["adjustment"]
                return ScalingDecision(
                    action=ScalingAction.SCALE_OUT,
                    policy_type=ScalingPolicyType.STEP_SCALING,
                    reason=(
                        f"Step Scaling: {self._policy.step_metric}={metric_value:.1f}% "
                        f"in range [{lower}, {upper or '∞'}] — add {adj} instance(s)"
                    ),
                    adjustment=adj,
                    current_metric_value=metric_value,
                    threshold_value=lower,
                )

        # Check scale-in steps (descending thresholds)
        for step in sorted(
            self._policy.step_in_steps,
            key=lambda s: s.get("upper_bound") or 0,
            reverse=True,
        ):
            lower = step.get("lower_bound")
            upper = step["upper_bound"]
            if metric_value <= upper and (lower is None or metric_value > lower):
                adj = step["adjustment"]  # already negative
                return ScalingDecision(
                    action=ScalingAction.SCALE_IN,
                    policy_type=ScalingPolicyType.STEP_SCALING,
                    reason=(
                        f"Step Scaling: {self._policy.step_metric}={metric_value:.1f}% "
                        f"in range [{lower or '0'}, {upper}] — remove {abs(adj)} instance(s)"
                    ),
                    adjustment=adj,
                    current_metric_value=metric_value,
                    threshold_value=upper,
                )

        return ScalingDecision(
            action=ScalingAction.NO_ACTION,
            policy_type=ScalingPolicyType.STEP_SCALING,
            reason="Step Scaling: no matching step for current metric value",
            current_metric_value=metric_value,
            threshold_value=0,
        )

    def _simple_scaling(self, metrics: Metrics, current_instances: int) -> ScalingDecision:
        """
        Simple Scaling: fixed threshold — scale out or in by a fixed amount.
        """
        metric_value = metrics.cpu_utilization

        if metric_value >= self._policy.simple_scale_out_threshold:
            adj = self._policy.simple_scale_out_adj
            return ScalingDecision(
                action=ScalingAction.SCALE_OUT,
                policy_type=ScalingPolicyType.SIMPLE_SCALING,
                reason=(
                    f"Simple Scaling: CPU={metric_value:.1f}% >= "
                    f"threshold {self._policy.simple_scale_out_threshold:.1f}% — add {adj}"
                ),
                adjustment=adj,
                current_metric_value=metric_value,
                threshold_value=self._policy.simple_scale_out_threshold,
            )

        if metric_value <= self._policy.simple_scale_in_threshold:
            adj = self._policy.simple_scale_in_adj  # negative
            return ScalingDecision(
                action=ScalingAction.SCALE_IN,
                policy_type=ScalingPolicyType.SIMPLE_SCALING,
                reason=(
                    f"Simple Scaling: CPU={metric_value:.1f}% <= "
                    f"threshold {self._policy.simple_scale_in_threshold:.1f}% — remove {abs(adj)}"
                ),
                adjustment=adj,
                current_metric_value=metric_value,
                threshold_value=self._policy.simple_scale_in_threshold,
            )

        return ScalingDecision(
            action=ScalingAction.NO_ACTION,
            policy_type=ScalingPolicyType.SIMPLE_SCALING,
            reason="Simple Scaling: CPU within safe range",
            current_metric_value=metric_value,
            threshold_value=self._policy.simple_scale_out_threshold,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_metric(metrics: Metrics, name: str) -> float:
        return {
            "cpu_utilization": metrics.cpu_utilization,
            "memory_usage": metrics.memory_usage,
            "request_rate": metrics.request_rate,
            "response_time": metrics.response_time,
            "error_rate": metrics.error_rate,
        }.get(name, metrics.cpu_utilization)

    def _in_cooldown(self, last_scale_time: Optional[float]) -> bool:
        if last_scale_time is None:
            return False
        elapsed = time.time() - last_scale_time
        return elapsed < self._policy.tt_scale_out_cooldown
