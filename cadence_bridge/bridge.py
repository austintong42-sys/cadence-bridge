"""cadence_bridge: drive Cadence Virtuoso from Python over a SKILL channel.

Architecture
------------
    Python (this library)  --TCP-->  skill_server.il (loaded in Virtuoso CIW)
                                      evals SKILL expressions, returns results

Without a running Virtuoso you can use MockTransport: every SKILL command is
recorded instead of sent, which is handy for demos, unit tests, and letting an
AI agent draft layout code before touching a real EDA host.
"""

from __future__ import annotations

import socket
import struct
import subprocess
from dataclasses import dataclass, field


# --------------------------------------------------------------------------
# SKILL formatting helpers
# --------------------------------------------------------------------------

def skill_str(s: str) -> str:
    """Quote a Python string as a SKILL string literal."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def skill_point(xy: tuple[float, float]) -> str:
    return f"list({xy[0]:g} {xy[1]:g})"


def skill_bbox(bbox: tuple[float, float, float, float]) -> str:
    x0, y0, x1, y1 = bbox
    return f"list(list({x0:g} {y0:g}) list({x1:g} {y1:g}))"


# --------------------------------------------------------------------------
# Transports
# --------------------------------------------------------------------------

class Transport:
    """Send one SKILL expression, return the printed result as text."""

    def eval(self, expr: str) -> str:
        raise NotImplementedError

    def close(self) -> None:
        pass


class SocketTransport(Transport):
    """Length-prefixed TCP channel to skill_server.il inside Virtuoso."""

    def __init__(self, host: str = "127.0.0.1", port: int = 18765, timeout: float = 60.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)

    def eval(self, expr: str) -> str:
        data = expr.encode("utf-8")
        self._sock.sendall(struct.pack(">I", len(data)) + data)
        header = self._recv_exact(4)
        (length,) = struct.unpack(">I", header)
        return self._recv_exact(length).decode("utf-8", errors="replace")

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Virtuoso bridge closed the connection")
            buf += chunk
        return buf

    def close(self) -> None:
        self._sock.close()


class SSHTransport(SocketTransport):
    """SocketTransport through an SSH tunnel to the EDA host.

    Opens `ssh -N -L <local>:127.0.0.1:<remote> user@host` in the background,
    then talks to the forwarded port. Authentication is whatever your normal
    ssh setup provides (keys/agent); no passwords are handled here.
    """

    def __init__(self, ssh_target: str, remote_port: int = 18765, local_port: int = 18766):
        self._proc = subprocess.Popen(
            ["ssh", "-N", "-o", "ExitOnForwardFailure=yes",
             "-L", f"{local_port}:127.0.0.1:{remote_port}", ssh_target],
        )
        try:
            super().__init__("127.0.0.1", local_port)
        except Exception:
            self._proc.terminate()
            raise

    def close(self) -> None:
        super().close()
        self._proc.terminate()


@dataclass
class MockTransport(Transport):
    """Offline transport: records SKILL commands, returns canned replies."""

    commands: list[str] = field(default_factory=list)
    replies: dict[str, str] = field(default_factory=dict)

    def eval(self, expr: str) -> str:
        self.commands.append(expr)
        for prefix, reply in self.replies.items():
            if expr.startswith(prefix):
                return reply
        return "t"


# --------------------------------------------------------------------------
# High-level Virtuoso API
# --------------------------------------------------------------------------

class VirtuosoBridge:
    """Small, agent-friendly wrapper around the Virtuoso SKILL API."""

    def __init__(self, transport: Transport):
        self._t = transport
        self._cv: str | None = None  # SKILL variable holding the open cellview

    # -- raw ---------------------------------------------------------------
    def eval_skill(self, expr: str) -> str:
        return self._t.eval(expr).strip()

    def close(self) -> None:
        self._t.close()

    # -- library / cellview -------------------------------------------------
    def list_cells(self, library: str) -> list[str]:
        out = self.eval_skill(
            f"foreach(mapcar c ddGetObj({skill_str(library)})~>cells c~>name)"
        )
        return [tok.strip('()"') for tok in out.split() if tok.strip('()"')]

    def open_cellview(self, library: str, cell: str, view: str = "layout",
                      mode: str = "a") -> str:
        self._cv = "cbCv"
        return self.eval_skill(
            f"{self._cv} = dbOpenCellViewByType({skill_str(library)} "
            f"{skill_str(cell)} {skill_str(view)} {skill_str(view)} {skill_str(mode)})"
        )

    def save_cellview(self) -> str:
        self._require_cv()
        return self.eval_skill(f"dbSave({self._cv})")

    # -- layout editing ------------------------------------------------------
    def create_instance(self, library: str, cell: str, name: str,
                        xy: tuple[float, float], view: str = "layout",
                        orient: str = "R0") -> str:
        self._require_cv()
        return self.eval_skill(
            f"dbCreateInst({self._cv} dbOpenCellViewByType({skill_str(library)} "
            f"{skill_str(cell)} {skill_str(view)} {skill_str(view)} \"r\") "
            f"{skill_str(name)} {skill_point(xy)} {skill_str(orient)})"
        )

    def draw_rect(self, layer: str, bbox: tuple[float, float, float, float],
                  purpose: str = "drawing") -> str:
        self._require_cv()
        return self.eval_skill(
            f"dbCreateRect({self._cv} list({skill_str(layer)} {skill_str(purpose)}) "
            f"{skill_bbox(bbox)})"
        )

    def draw_path(self, layer: str, points: list[tuple[float, float]], width: float,
                  purpose: str = "drawing") -> str:
        self._require_cv()
        pts = " ".join(skill_point(p) for p in points)
        return self.eval_skill(
            f"dbCreatePath({self._cv} list({skill_str(layer)} {skill_str(purpose)}) "
            f"list({pts}) {width:g})"
        )

    def create_label(self, layer: str, xy: tuple[float, float], text: str,
                     purpose: str = "label", height: float = 0.1) -> str:
        self._require_cv()
        return self.eval_skill(
            f"dbCreateLabel({self._cv} list({skill_str(layer)} {skill_str(purpose)}) "
            f"{skill_point(xy)} {skill_str(text)} \"centerCenter\" \"R0\" "
            f"\"roman\" {height:g})"
        )

    def create_pin(self, name: str, layer: str,
                   bbox: tuple[float, float, float, float],
                   direction: str = "inputOutput") -> str:
        self._require_cv()
        return self.eval_skill(
            f"let((fig) fig = dbCreateRect({self._cv} "
            f"list({skill_str(layer)} \"pin\") {skill_bbox(bbox)}) "
            f"dbCreatePin(dbCreateNet({self._cv} {skill_str(name)}) fig "
            f"{skill_str(name)} {skill_str(direction)}))"
        )

    # -- export ---------------------------------------------------------------
    def export_gds(self, library: str, cell: str, out_path: str,
                   view: str = "layout") -> str:
        """Stream out GDSII via strmout (run on the EDA host)."""
        cmd = (f"strmout -library {library} -topCell {cell} -view {view} "
               f"-strmFile {out_path} -runDir /tmp")
        return self.eval_skill(f"system({skill_str(cmd)})")

    # -- internals --------------------------------------------------------------
    def _require_cv(self) -> None:
        if self._cv is None:
            raise RuntimeError("no cellview open; call open_cellview() first")
