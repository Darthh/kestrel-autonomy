"""Optional external renderer frame bridge (Cosys-AirSim, ProjectAirSim, Isaac Sim, Pegasus).

Keeps Kestrel dynamics as the fast headless core while exchanging JSON pose->velocity frames
over a local TCP socket or an in-process callback. No flight uses it by itself: Flight.set_camera of
kestrel_py calls renderer(t, p, q, contrast) and takes a body velocity or None, so wrap request_frame() to fly on it.
"""

from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from typing import Callable


@dataclass
class RenderFrameRequest:
    t: float
    p: tuple[float, float, float]
    q_wxyz: tuple[float, float, float, float]
    contrast: float = 1.0


@dataclass
class RenderFrameResponse:
    ok: bool
    v_body: tuple[float, float, float] | None = None
    quality: int = 100


class RendererBridge:
    """Protocol adapter bridging Kestrel poses to an external renderer callback or JSON TCP endpoint."""

    def __init__(self, handler: Callable[[RenderFrameRequest], RenderFrameResponse] | None = None,
                 *, host: str = "127.0.0.1", port: int | None = None, timeout_s: float = 1.0):
        self._handler = handler
        self._host = host
        self._port = port
        self._timeout_s = timeout_s

    def request_frame(self, req: RenderFrameRequest) -> RenderFrameResponse:
        if self._handler is not None:
            return self._handler(req)
        if self._port is None:
            return RenderFrameResponse(ok=False, quality=0)
        payload = json.dumps({"t": req.t, "p": list(req.p), "q_wxyz": list(req.q_wxyz),
                              "contrast": req.contrast}).encode("utf-8") + b"\n"
        try:
            with socket.create_connection((self._host, self._port), timeout=self._timeout_s) as sock:
                sock.sendall(payload)
                with sock.makefile("rb") as stream:
                    line = stream.readline(65536)
            if not line or not line.endswith(b"\n"):
                return RenderFrameResponse(ok=False, quality=0)
            data = json.loads(line.decode("utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return RenderFrameResponse(ok=False, quality=0)
        v = tuple(float(x) for x in data["v_body"]) if data.get("v_body") is not None else None
        return RenderFrameResponse(ok=bool(data.get("ok", False)), v_body=v, quality=int(data.get("quality", 0)))


def make_loopback_renderer(velocity_fn: Callable[[RenderFrameRequest], tuple[float, float, float]]) -> RendererBridge:
    """Create an in-process deterministic renderer bridge for local testing."""
    return RendererBridge(handler=lambda r: RenderFrameResponse(
        ok=r.contrast >= 0.35, v_body=velocity_fn(r) if r.contrast >= 0.35 else None,
        quality=100 if r.contrast >= 0.35 else 0,
    ))
