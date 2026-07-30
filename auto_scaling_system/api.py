"""
FastAPI application — REST API + UI for the Auto Scaling System.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import policy_config, settings, thresholds_config
from .models import AlertSeverity
from .scaling_controller import ScalingController

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).parent.parent / "static"

# ---------------------------------------------------------------------------
# Application state
# ---------------------------------------------------------------------------

controller: Optional[ScalingController] = None
_ws_clients: list[WebSocket] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    global controller
    controller = ScalingController(settings, policy_config, thresholds_config)
    await controller.start()
    # start the broadcast task
    broadcast_task = asyncio.create_task(_broadcast_loop(), name="ws-broadcast")
    logger.info("Auto Scaling System ready — http://%s:%s", settings.host, settings.port)
    yield
    broadcast_task.cancel()
    await controller.stop()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Auto Scaling System",
    description="Right Resources. Right Time. Right Cost.",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files (CSS, JS assets)
if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Pydantic request models
# ---------------------------------------------------------------------------

class ManualScaleRequest(BaseModel):
    action: str = Field(..., description="'scale_out' or 'scale_in'")
    count: int = Field(1, ge=1, le=10)
    reason: str = Field("Manual scaling via API")


class TrafficSimRequest(BaseModel):
    spike: bool = Field(True)
    multiplier: float = Field(3.0, ge=1.1, le=10.0)
    factor: float = Field(0.2, ge=0.01, le=0.9)


# ---------------------------------------------------------------------------
# UI endpoint
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def serve_ui():
    """Serve the dashboard UI."""
    ui_path = _STATIC_DIR / "index.html"
    if ui_path.exists():
        return FileResponse(str(ui_path))
    return JSONResponse({"name": settings.app_name, "ui": "static/index.html not found"})


# ---------------------------------------------------------------------------
# WebSocket — live push to the dashboard
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _ws_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()   # keep-alive / client ping
    except WebSocketDisconnect:
        _ws_clients.remove(websocket)


async def _broadcast_loop() -> None:
    """Push a status snapshot to all connected WebSocket clients every 2 s."""
    while True:
        await asyncio.sleep(2)
        if not _ws_clients or controller is None:
            continue
        try:
            payload = _build_dashboard_payload()
            text = json.dumps(payload)
            dead = []
            for ws in list(_ws_clients):
                try:
                    await ws.send_text(text)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                _ws_clients.remove(ws)
        except Exception:
            logger.exception("Broadcast error")


def _build_dashboard_payload() -> dict:
    """Assemble everything the dashboard needs in one dict."""
    s = controller.status()
    metrics_history = [m.to_dict() for m in controller.metrics_collector.history(30)]
    events = [e.to_dict() for e in controller.asg.get_events(10)]
    alerts = [a.to_dict() for a in controller.alert_manager.get_alerts(20, include_resolved=False)]
    instances = [i.to_dict() for i in controller.asg.get_state().instances]
    return {
        "status": s,
        "metrics_history": metrics_history,
        "events": events,
        "alerts": alerts,
        "instances": instances,
    }


# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------

@app.get("/api/health", summary="Health check")
async def health():
    if controller is None:
        raise HTTPException(status_code=503, detail="Controller not started")
    s = controller.status()
    healthy = s["instances"]["healthy"] > 0
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "healthy" if healthy else "degraded",
            "running_instances": s["instances"]["running"],
            "healthy_instances": s["instances"]["healthy"],
        },
    )


@app.get("/api/status", summary="Full system status")
async def api_status():
    _require_controller()
    return controller.status()


@app.get("/api/metrics/current", summary="Current metrics snapshot")
async def metrics_current():
    _require_controller()
    m = controller.metrics_collector.current()
    if not m:
        raise HTTPException(status_code=503, detail="No metrics collected yet")
    return m.to_dict()


@app.get("/api/metrics/history", summary="Metrics history")
async def metrics_history(n: int = Query(20, ge=1, le=100)):
    _require_controller()
    return [m.to_dict() for m in controller.metrics_collector.history(n)]


@app.get("/api/metrics/average", summary="Averaged metrics")
async def metrics_average(window: int = Query(5, ge=1, le=50)):
    _require_controller()
    return controller.metrics_collector.average(window).to_dict()


@app.get("/api/instances", summary="List instances")
async def list_instances():
    _require_controller()
    state = controller.asg.get_state()
    return {
        "count": len(state.instances),
        "running": state.running_count,
        "healthy": state.healthy_count,
        "min_size": state.min_size,
        "max_size": state.max_size,
        "instances": [i.to_dict() for i in state.instances],
    }


@app.get("/api/instances/{instance_id}", summary="Get instance")
async def get_instance(instance_id: str):
    _require_controller()
    inst = controller.asg.get_instance(instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instance '{instance_id}' not found")
    return inst.to_dict()


@app.get("/api/scaling/events", summary="Scaling event history")
async def scaling_events(limit: int = Query(20, ge=1, le=100)):
    _require_controller()
    events = controller.asg.get_events(limit)
    return {"count": len(events), "events": [e.to_dict() for e in events]}


@app.get("/api/scaling/decision", summary="Last scaling decision")
async def last_decision():
    _require_controller()
    d = controller._last_decision
    if not d:
        raise HTTPException(status_code=404, detail="No decision yet")
    return d.to_dict()


@app.post("/api/scaling/manual", summary="Manual scale action")
async def manual_scale(req: ManualScaleRequest):
    _require_controller()
    from .models import ScalingAction, ScalingDecision, ScalingPolicyType

    if req.action not in ("scale_out", "scale_in"):
        raise HTTPException(status_code=400, detail="action must be 'scale_out' or 'scale_in'")

    action = ScalingAction(req.action)
    adjustment = req.count if action == ScalingAction.SCALE_OUT else -req.count
    decision = ScalingDecision(
        action=action,
        policy_type=ScalingPolicyType.SIMPLE_SCALING,
        reason=req.reason,
        adjustment=adjustment,
        current_metric_value=0.0,
        threshold_value=0.0,
    )
    event = await controller.asg.apply_decision(decision)
    if not event:
        return {"message": "No scaling action performed (already at limit)"}
    return event.to_dict()


@app.get("/api/alerts", summary="Alert log")
async def alerts(
    limit: int = Query(50, ge=1, le=500),
    severity: Optional[str] = Query(None),
    include_resolved: bool = Query(True),
):
    _require_controller()
    sev = AlertSeverity(severity) if severity else None
    alert_list = controller.alert_manager.get_alerts(
        limit=limit, severity=sev, include_resolved=include_resolved
    )
    return {"count": len(alert_list), "alerts": [a.to_dict() for a in alert_list]}


@app.post("/api/simulate/traffic", summary="Simulate traffic spike or drop")
async def simulate_traffic(req: TrafficSimRequest):
    _require_controller()
    if req.spike:
        controller.metrics_collector.inject_traffic_spike(req.multiplier)
        return {"message": f"Traffic spike injected (×{req.multiplier:.1f})"}
    else:
        controller.metrics_collector.inject_traffic_drop(req.factor)
        return {"message": f"Traffic drop injected (factor={req.factor:.2f})"}


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _require_controller() -> None:
    if controller is None:
        raise HTTPException(status_code=503, detail="Scaling controller is not running")
