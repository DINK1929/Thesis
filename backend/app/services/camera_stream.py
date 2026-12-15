"""Tapo C310 RTSP Camera Stream Manager.

Maintains a single persistent RTSP-over-TCP capture thread per configured camera,
buffering the latest decoded frame (for future AI detection hooks) and JPEG bytes
(for low-latency MJPEG streaming and snapshot capture).
"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import os
import re
import socket
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional
from urllib.parse import quote, urlsplit, urlunsplit

try:
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - handled gracefully if cv2 is absent locally
    cv2 = None  # type: ignore

LOCAL_TZ = timezone(timedelta(hours=8))

# Prefer RTSP over TCP with 5-second socket I/O timeout for Tapo C310 reliability.
os.environ.setdefault(
    "OPENCV_FFMPEG_CAPTURE_OPTIONS",
    "rtsp_transport;tcp|stimeout;5000000|rw_timeout;5000000",
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = BACKEND_ROOT / "data" / "cameras_config.json"


def build_tapo_rtsp_url(
    ip_address: str,
    username: str,
    password: str,
    rtsp_port: int = 554,
    stream_profile: str = "stream1",
    custom_rtsp_url: Optional[str] = None,
) -> str:
    """Build a properly escaped RTSP URL for TP-Link Tapo C310 cameras."""
    if custom_rtsp_url and custom_rtsp_url.strip():
        return custom_rtsp_url.strip()

    ip = ip_address.strip()
    if not ip:
        return ""

    profile = (stream_profile or "stream1").strip().lstrip("/")
    if profile not in ("stream1", "stream2"):
        profile = "stream1"

    user_enc = quote(username.strip(), safe="") if username else ""
    pass_enc = quote(password, safe="") if password else ""

    if user_enc and pass_enc:
        auth = f"{user_enc}:{pass_enc}@"
    elif user_enc:
        auth = f"{user_enc}@"
    else:
        auth = ""

    return f"rtsp://{auth}{ip}:{int(rtsp_port)}/{profile}"


def mask_rtsp_url(rtsp_url: str) -> str:
    """Return an RTSP URL with any password replaced by '****'."""
    if not rtsp_url:
        return ""
    try:
        parsed = urlsplit(rtsp_url)
        if parsed.password is not None:
            user = parsed.username or ""
            host = parsed.hostname or ""
            port = f":{parsed.port}" if parsed.port else ""
            netloc = f"{user}:****@{host}{port}" if user else f"****@{host}{port}"
            return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    except Exception:
        pass
    return re.sub(r"(rtsp://[^:/@]+:)([^@]+)(@)", r"\1****\3", rtsp_url)


def _friendly_rtsp_error(raw_error: str, ip_address: str, port: int) -> str:
    """Translate low-level OpenCV/FFmpeg failures into actionable Tapo C310 hints."""
    msg = (raw_error or "").strip()
    lower = msg.lower()
    if "401" in lower or "unauthorized" in lower:
        return "Authentication failed (401). Check your Tapo Camera Account username and password in the Tapo app (Advanced Settings -> Camera Account)."
    if "timed out" in lower or "timeout" in lower:
        return f"Connection timed out reaching {ip_address}:{port}. Confirm the camera is powered on and on the same network."
    if "refused" in lower:
        return f"Connection refused by {ip_address}:{port}. Verify RTSP is enabled via Camera Account in the Tapo app."
    if not msg:
        return (
            f"Unable to open RTSP stream at {ip_address or 'camera'}:{port}. "
            "Verify the IP address, RTSP port (554), and Tapo Camera Account credentials."
        )
    return msg


@dataclass
class CameraConfig:
    """Persistent configuration for a classroom Tapo C310 CCTV camera."""

    id: str
    name: str
    location: str
    model: str = "Tapo C310"
    ip_address: str = ""
    rtsp_port: int = 554
    username: str = ""
    password: str = ""
    stream_profile: str = "stream1"  # 'stream1' (HD) or 'stream2' (SD 360p)
    custom_rtsp_url: str = ""
    enabled: bool = True
    fps_target: int = 15
    resolution: str = "1920x1080"
    codec: str = "H.264"
    ai_detection: List[str] = field(
        default_factory=lambda: ["Vaping", "Unauthorized Use of Smartphone"]
    )

    def is_configured(self) -> bool:
        return bool(self.custom_rtsp_url.strip() or self.ip_address.strip())

    def get_rtsp_url(self) -> str:
        return build_tapo_rtsp_url(
            ip_address=self.ip_address,
            username=self.username,
            password=self.password,
            rtsp_port=self.rtsp_port,
            stream_profile=self.stream_profile,
            custom_rtsp_url=self.custom_rtsp_url,
        )

    def to_storage_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CameraConfig":
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            location=str(data.get("location", "")),
            model=str(data.get("model", "Tapo C310")),
            ip_address=str(data.get("ip_address", "")),
            rtsp_port=int(data.get("rtsp_port", 554)),
            username=str(data.get("username", "")),
            password=str(data.get("password", "")),
            stream_profile=str(data.get("stream_profile", "stream1")),
            custom_rtsp_url=str(data.get("custom_rtsp_url", "")),
            enabled=bool(data.get("enabled", True)),
            fps_target=int(data.get("fps_target", 15)),
            resolution=str(data.get("resolution", "1920x1080")),
            codec=str(data.get("codec", "H.264")),
            ai_detection=list(
                data.get("ai_detection", ["Vaping", "Unauthorized Use of Smartphone"])
            ),
        )


def _default_cameras_from_env() -> Dict[str, CameraConfig]:
    """Build initial camera configs, optionally seeded from TAPO_CAM1_* / TAPO_CAM2_* env vars."""
    return {
        "cam-1": CameraConfig(
            id="cam-1",
            name=os.getenv("TAPO_CAM1_NAME", "Classroom CCTV 1 (Front Board & Podium)"),
            location=os.getenv("TAPO_CAM1_LOCATION", "Room 301 - Front Area"),
            model="Tapo C310",
            ip_address=os.getenv("TAPO_CAM1_IP", ""),
            rtsp_port=int(os.getenv("TAPO_CAM1_PORT", "554")),
            username=os.getenv("TAPO_CAM1_USER", ""),
            password=os.getenv("TAPO_CAM1_PASSWORD", ""),
            stream_profile=os.getenv("TAPO_CAM1_STREAM", "stream1"),
            custom_rtsp_url=os.getenv("TAPO_CAM1_RTSP_URL", ""),
        ),
        "cam-2": CameraConfig(
            id="cam-2",
            name=os.getenv("TAPO_CAM2_NAME", "Classroom CCTV 2 (Rear Desks Wide-Angle)"),
            location=os.getenv("TAPO_CAM2_LOCATION", "Room 301 - Rear Area"),
            model="Tapo C310",
            ip_address=os.getenv("TAPO_CAM2_IP", ""),
            rtsp_port=int(os.getenv("TAPO_CAM2_PORT", "554")),
            username=os.getenv("TAPO_CAM2_USER", ""),
            password=os.getenv("TAPO_CAM2_PASSWORD", ""),
            stream_profile=os.getenv("TAPO_CAM2_STREAM", "stream1"),
            custom_rtsp_url=os.getenv("TAPO_CAM2_RTSP_URL", ""),
        ),
    }


class CameraStreamWorker:
    """Background RTSP capture worker for one camera."""

    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self._lock = threading.Lock()
        self._frame_cond = threading.Condition(self._lock)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._latest_frame: Any = None  # np.ndarray (BGR) for future AI detection
        self._latest_jpeg: Optional[bytes] = None
        self._frame_id: int = 0
        self._last_frame_at: Optional[str] = None
        self._actual_fps: float = 0.0
        self._actual_resolution: str = config.resolution
        self._connection_state: str = (
            "connecting" if config.is_configured() and config.enabled else "unconfigured"
        )
        self._last_error: Optional[str] = None
        self._powered_on: bool = True
        # Reserved hook for upcoming AI detection process on the Cameras page.
        self._frame_processor: Optional[Callable[[str, Any], Any]] = None

    def set_frame_processor(self, processor: Optional[Callable[[str, Any], Any]]) -> None:
        """Attach or clear a future AI detection callback without restarting RTSP."""
        with self._lock:
            self._frame_processor = processor

    def update_config(self, new_config: CameraConfig, powered_on: bool = True) -> None:
        was_running = self.is_running()
        if was_running:
            self.stop()
        with self._lock:
            self.config = new_config
            self._powered_on = powered_on
            self._latest_frame = None
            self._latest_jpeg = None
            self._actual_fps = 0.0
            self._actual_resolution = new_config.resolution
            self._last_error = None
            if not powered_on:
                self._connection_state = "standby"
            elif not new_config.is_configured():
                self._connection_state = "unconfigured"
            elif not new_config.enabled:
                self._connection_state = "disconnected"
            else:
                self._connection_state = "connecting"

        if powered_on and new_config.is_configured() and new_config.enabled:
            self.start()

    def set_power(self, powered_on: bool) -> None:
        with self._lock:
            self._powered_on = powered_on
        if not powered_on:
            self.stop()
            with self._lock:
                self._connection_state = "standby"
                self._actual_fps = 0.0
                self._latest_frame = None
                self._latest_jpeg = None
        else:
            if self.config.is_configured() and self.config.enabled:
                self.start()
            else:
                with self._lock:
                    self._connection_state = "unconfigured"

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running():
            return
        if not self.config.is_configured() or not self.config.enabled or not self._powered_on:
            return
        if cv2 is None:
            with self._lock:
                self._connection_state = "error"
                self._last_error = "OpenCV (opencv-python-headless) is not installed in this environment."
            return

        self._stop_event.clear()
        with self._lock:
            self._connection_state = "connecting"
            self._last_error = None
        self._thread = threading.Thread(
            target=self._capture_loop,
            name=f"tapo-rtsp-{self.config.id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        with self._frame_cond:
            self._frame_cond.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            if self._connection_state not in ("unconfigured", "standby"):
                self._connection_state = "disconnected" if self.config.is_configured() else "unconfigured"
            self._actual_fps = 0.0

    def _capture_loop(self) -> None:
        backoff_seconds = 2.0
        while not self._stop_event.is_set():
            rtsp_url = self.config.get_rtsp_url()
            if not rtsp_url:
                with self._lock:
                    self._connection_state = "unconfigured"
                return

            cap = None
            try:
                cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

                if not cap.isOpened():
                    raise RuntimeError(
                        _friendly_rtsp_error("", self.config.ip_address, self.config.rtsp_port)
                    )

                fps_counter = 0
                fps_window_start = time.monotonic()
                backoff_seconds = 2.0

                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        raise RuntimeError("RTSP stream interrupted while reading frame.")

                    height, width = frame.shape[:2]
                    res_str = f"{width}x{height}"

                    # Future AI detection hook (kept non-invasive while detection is on hold)
                    processor = self._frame_processor
                    if processor is not None:
                        try:
                            processed = processor(self.config.id, frame)
                            if processed is not None:
                                frame = processed
                        except Exception:
                            pass

                    enc_ok, encoded = cv2.imencode(
                        ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
                    )
                    if not enc_ok:
                        continue

                    jpeg_bytes = encoded.tobytes()
                    fps_counter += 1
                    now_mono = time.monotonic()
                    elapsed = now_mono - fps_window_start
                    measured_fps: Optional[float] = None
                    if elapsed >= 1.0:
                        measured_fps = round(fps_counter / elapsed, 1)
                        fps_counter = 0
                        fps_window_start = now_mono

                    now_iso = datetime.now(LOCAL_TZ).isoformat()
                    with self._frame_cond:
                        self._latest_frame = frame
                        self._latest_jpeg = jpeg_bytes
                        self._frame_id += 1
                        self._last_frame_at = now_iso
                        self._actual_resolution = res_str
                        if measured_fps is not None:
                            self._actual_fps = measured_fps
                        self._connection_state = "connected"
                        self._last_error = None
                        self._frame_cond.notify_all()

                    # Throttle slightly if camera sends high framerate to save CPU
                    target_fps = max(1, min(30, self.config.fps_target))
                    min_interval = 1.0 / (target_fps + 5)
                    if min_interval > 0:
                        time.sleep(min(0.02, min_interval))

            except Exception as exc:
                err_msg = _friendly_rtsp_error(
                    str(exc), self.config.ip_address, self.config.rtsp_port
                )
                with self._frame_cond:
                    if not self._stop_event.is_set():
                        self._connection_state = "reconnecting"
                        self._last_error = err_msg
                        self._actual_fps = 0.0
                    self._frame_cond.notify_all()
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass

            if self._stop_event.wait(backoff_seconds):
                break
            backoff_seconds = min(5.0, backoff_seconds + 1.0)

    def get_latest_frame(self) -> Any:
        """Return a copy of the latest BGR numpy frame for AI processing."""
        with self._lock:
            if self._latest_frame is None:
                return None
            return self._latest_frame.copy()

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def iter_mjpeg(self) -> Generator[bytes, None, None]:
        """Yield multipart MJPEG frames as they arrive from the RTSP worker."""
        last_sent_id = -1
        while not self._stop_event.is_set():
            with self._frame_cond:
                if self._frame_id == last_sent_id or self._latest_jpeg is None:
                    self._frame_cond.wait(timeout=1.5)
                if self._stop_event.is_set():
                    break
                if self._latest_jpeg is None or self._frame_id == last_sent_id:
                    continue
                jpeg = self._latest_jpeg
                last_sent_id = self._frame_id

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                + jpeg
                + b"\r\n"
            )

    def get_public_status(self) -> Dict[str, Any]:
        with self._lock:
            cfg = self.config
            configured = cfg.is_configured()
            conn_state = self._connection_state
            if not self._powered_on:
                ui_status = "standby"
            elif conn_state == "connected":
                ui_status = "online"
            elif conn_state in ("connecting", "reconnecting"):
                ui_status = "connecting"
            elif conn_state == "error":
                ui_status = "error"
            elif configured and not cfg.enabled:
                ui_status = "disconnected"
            else:
                ui_status = "unconfigured"

            return {
                "id": cfg.id,
                "name": cfg.name,
                "location": cfg.location,
                "model": cfg.model,
                "status": ui_status,
                "connection_state": conn_state,
                "configured": configured,
                "enabled": cfg.enabled,
                "powered_on": self._powered_on,
                "recording": ui_status == "online",
                "ip_address": cfg.ip_address,
                "rtsp_port": cfg.rtsp_port,
                "username": cfg.username,
                "has_password": bool(cfg.password),
                "stream_profile": cfg.stream_profile,
                "custom_rtsp_url": mask_rtsp_url(cfg.custom_rtsp_url) if cfg.custom_rtsp_url else "",
                "masked_rtsp_url": mask_rtsp_url(cfg.get_rtsp_url()) if configured else "",
                "fps": self._actual_fps if self._actual_fps > 0 else cfg.fps_target,
                "actual_fps": self._actual_fps,
                "resolution": self._actual_resolution or cfg.resolution,
                "codec": cfg.codec,
                "stream_url": f"/api/cameras/{cfg.id}/stream",
                "snapshot_url": f"/api/cameras/{cfg.id}/snapshot",
                "last_frame_at": self._last_frame_at,
                "last_error": self._last_error,
                "ai_detection": list(cfg.ai_detection),
            }


class CameraStreamManager:
    """Coordinates Tapo C310 configs, persistence, and RTSP capture workers."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._lock = threading.Lock()
        self._configs: Dict[str, CameraConfig] = {}
        self._workers: Dict[str, CameraStreamWorker] = {}
        self._load_configs()

    def _load_configs(self) -> None:
        defaults = _default_cameras_from_env()
        loaded: Dict[str, CameraConfig] = {}
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                for cam_id, item in raw.items():
                    loaded[cam_id] = CameraConfig.from_dict(item)
            except Exception as exc:
                print(f"Warning: failed to load {self.config_path}: {exc}")

        for cam_id, default_cfg in defaults.items():
            if cam_id not in loaded:
                loaded[cam_id] = default_cfg

        self._configs = loaded
        self._workers = {cam_id: CameraStreamWorker(cfg) for cam_id, cfg in loaded.items()}

    def _save_configs(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {cam_id: cfg.to_storage_dict() for cam_id, cfg in self._configs.items()}
        self.config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def start_configured_streams(self) -> None:
        for worker in self._workers.values():
            if worker.config.is_configured() and worker.config.enabled:
                worker.start()

    def stop_all_streams(self) -> None:
        for worker in self._workers.values():
            worker.stop()

    def list_cameras(self) -> List[Dict[str, Any]]:
        with self._lock:
            workers = [self._workers[k] for k in sorted(self._workers.keys())]
        return [w.get_public_status() for w in workers]

    def get_camera(self, camera_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            worker = self._workers.get(camera_id)
        return worker.get_public_status() if worker else None

    def get_worker(self, camera_id: str) -> Optional[CameraStreamWorker]:
        with self._lock:
            return self._workers.get(camera_id)

    def update_camera_config(
        self,
        camera_id: str,
        updates: Dict[str, Any],
        powered_on: bool = True,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            cfg = self._configs.get(camera_id)
            worker = self._workers.get(camera_id)
            if not cfg or not worker:
                return None

            data = cfg.to_storage_dict()
            for field_name in (
                "name",
                "location",
                "model",
                "ip_address",
                "rtsp_port",
                "username",
                "stream_profile",
                "custom_rtsp_url",
                "enabled",
                "fps_target",
                "resolution",
                "codec",
            ):
                if field_name in updates and updates[field_name] is not None:
                    data[field_name] = updates[field_name]

            # Only replace stored password if a non-empty password was explicitly sent,
            # or if clear_password is requested.
            if updates.get("clear_password"):
                data["password"] = ""
            elif "password" in updates and updates["password"]:
                data["password"] = updates["password"]

            new_cfg = CameraConfig.from_dict(data)
            self._configs[camera_id] = new_cfg
            self._save_configs()

        worker.update_config(new_cfg, powered_on=powered_on)
        return worker.get_public_status()

    def reconnect_camera(self, camera_id: str, powered_on: bool = True) -> Optional[Dict[str, Any]]:
        worker = self.get_worker(camera_id)
        if not worker:
            return None
        with self._lock:
            cfg = self._configs[camera_id]
            cfg.enabled = True
            self._save_configs()
        worker.update_config(cfg, powered_on=powered_on)
        return worker.get_public_status()

    def disconnect_camera(self, camera_id: str) -> Optional[Dict[str, Any]]:
        worker = self.get_worker(camera_id)
        if not worker:
            return None
        with self._lock:
            cfg = self._configs[camera_id]
            cfg.enabled = False
            self._save_configs()
        worker.update_config(cfg, powered_on=worker._powered_on)
        return worker.get_public_status()

    def set_camera_power(self, camera_id: str, powered_on: bool) -> None:
        targets = list(self._workers.keys()) if camera_id.upper() == "ALL" else [camera_id]
        for target_id in targets:
            worker = self.get_worker(target_id)
            if worker:
                worker.set_power(powered_on)


def test_rtsp_connection(
    ip_address: str = "",
    username: str = "",
    password: str = "",
    rtsp_port: int = 554,
    stream_profile: str = "stream1",
    custom_rtsp_url: Optional[str] = None,
    camera_id_for_saved_password: Optional[str] = None,
    manager: Optional[CameraStreamManager] = None,
) -> Dict[str, Any]:
    """Perform a quick RTSP handshake + 1-frame capture to verify Tapo C310 settings."""
    effective_password = password
    if not effective_password and camera_id_for_saved_password and manager:
        with manager._lock:
            existing = manager._configs.get(camera_id_for_saved_password)
            if existing:
                effective_password = existing.password

    rtsp_url = build_tapo_rtsp_url(
        ip_address=ip_address,
        username=username,
        password=effective_password,
        rtsp_port=rtsp_port,
        stream_profile=stream_profile,
        custom_rtsp_url=custom_rtsp_url,
    )
    if not rtsp_url:
        return {
            "success": False,
            "message": "Please enter a camera IP address or custom RTSP URL.",
            "masked_rtsp_url": "",
        }

    # First check raw TCP reachability if IP is provided (fast fail before FFmpeg blocks)
    target_ip = ip_address.strip()
    target_port = int(rtsp_port)
    if not target_ip and custom_rtsp_url:
        parsed = urlsplit(custom_rtsp_url)
        target_ip = parsed.hostname or ""
        target_port = parsed.port or 554

    start_ts = time.monotonic()
    if target_ip:
        try:
            with socket.create_connection((target_ip, target_port), timeout=2.5):
                pass
        except OSError as exc:
            return {
                "success": False,
                "message": _friendly_rtsp_error(str(exc), target_ip, target_port),
                "masked_rtsp_url": mask_rtsp_url(rtsp_url),
            }

    if cv2 is None:
        return {
            "success": False,
            "message": "TCP port 554 is reachable, but OpenCV is not installed to decode RTSP video.",
            "masked_rtsp_url": mask_rtsp_url(rtsp_url),
        }

    cap = None
    try:
        cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            return {
                "success": False,
                "message": _friendly_rtsp_error("", target_ip, target_port),
                "masked_rtsp_url": mask_rtsp_url(rtsp_url),
            }

        ok, frame = cap.read()
        if not ok or frame is None:
            return {
                "success": False,
                "message": "Connected to RTSP port, but no video frame was received. Verify Tapo Camera Account credentials and stream path (/stream1 or /stream2).",
                "masked_rtsp_url": mask_rtsp_url(rtsp_url),
            }

        latency_ms = round((time.monotonic() - start_ts) * 1000)
        height, width = frame.shape[:2]
        enc_ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
        preview_data_url = (
            f"data:image/jpeg;base64,{base64.b64encode(encoded.tobytes()).decode('ascii')}"
            if enc_ok
            else None
        )
        return {
            "success": True,
            "message": f"Tapo C310 RTSP stream verified ({width}x{height}, {latency_ms} ms).",
            "resolution": f"{width}x{height}",
            "latency_ms": latency_ms,
            "masked_rtsp_url": mask_rtsp_url(rtsp_url),
            "preview_data_url": preview_data_url,
        }
    except Exception as exc:
        return {
            "success": False,
            "message": _friendly_rtsp_error(str(exc), target_ip, target_port),
            "masked_rtsp_url": mask_rtsp_url(rtsp_url),
        }
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def scan_rtsp_subnet(subnet_prefix: str = "192.168.1", port: int = 554, timeout: float = 0.35) -> List[Dict[str, Any]]:
    """Scan a /24 IPv4 subnet (e.g. '192.168.1') for devices listening on RTSP port 554."""
    cleaned = subnet_prefix.strip().rstrip(".")
    parts = cleaned.split(".")
    if len(parts) != 3 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise ValueError("Subnet prefix must be 3 IPv4 octets, e.g. '192.168.1' or '192.168.0'.")

    def _probe(host_octet: int) -> Optional[Dict[str, Any]]:
        ip = f"{cleaned}.{host_octet}"
        t0 = time.monotonic()
        try:
            with socket.create_connection((ip, int(port)), timeout=timeout):
                return {
                    "ip_address": ip,
                    "port": int(port),
                    "latency_ms": round((time.monotonic() - t0) * 1000),
                    "hint": "RTSP Port 554 Open (Possible Tapo C310)",
                }
        except OSError:
            return None

    found: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        for result in pool.map(_probe, range(1, 255)):
            if result is not None:
                found.append(result)
    return found


# Shared singleton used by FastAPI routes and lifespan
camera_stream_manager = CameraStreamManager()
