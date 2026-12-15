import asyncio
import ipaddress
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

LOCAL_TZ = timezone(timedelta(hours=8))

SUPPORTED_MODELS = ("generic", "p100", "p105", "p110", "p115")


def _extract_info_dict(info_obj: Any) -> Dict[str, Any]:
    """Converts a tapo DeviceInfo object or dict into a normalized plain dict."""
    if info_obj is None:
        return {}
    if isinstance(info_obj, dict):
        return dict(info_obj)
    if hasattr(info_obj, "to_dict"):
        try:
            return dict(info_obj.to_dict())
        except Exception:
            pass
    result: Dict[str, Any] = {}
    for attr in (
        "device_id",
        "device_on",
        "nickname",
        "model",
        "mac",
        "rssi",
        "ip",
        "fw_ver",
        "hw_ver",
        "on_time",
        "signal_level",
    ):
        if hasattr(info_obj, attr):
            result[attr] = getattr(info_obj, attr)
    return result


def format_tapo_error(exc: Exception) -> str:
    """Produces an actionable troubleshooting message for common Tapo LAN errors."""
    msg = str(exc).strip() or exc.__class__.__name__
    lower = msg.lower()
    if isinstance(exc, asyncio.TimeoutError) or "timed out" in lower or "timeout" in lower:
        return (
            "Connection timed out. Ensure the Tapo plug and mini PC are on the same Wi-Fi/local network "
            "(no AP/client isolation) and verify the plug's local IP address."
        )
    if "connection refused" in lower or "connect call failed" in lower:
        return "Connection refused by plug IP. Check that the IP address belongs to the Tapo plug and it is powered on."
    if "hash_mismatch" in lower:
        return (
            "Tapo HASH_MISMATCH: The plug (reached on LAN) rejected the email/password hash. "
            "Check exact email capitalization (case-sensitive in Tapo), ensure the plug had internet briefly "
            "when Third-Party Compatibility was enabled so it synced, or factory-reset and re-add the plug "
            "with Third-Party Compatibility already ON."
        )
    if "403" in lower or "unauthorized" in lower or "credential" in lower or "password" in lower or "session" in lower:
        return (
            "Tapo authentication failed. Verify your TP-Link/Tapo email & password, and ensure "
            "'Third-Party Compatibility' is enabled in the Tapo mobile app."
        )
    return msg


class TapoPlugService:
    """Async controller for TP-Link Tapo Mini Smart Wi-Fi Plugs (P100/P105/P110/P115)."""

    def __init__(
        self,
        enabled: bool = False,
        plug_ip: str = "",
        username: str = "",
        password: str = "",
        plug_model: str = "generic",
    ) -> None:
        self.enabled = enabled
        self.plug_ip = plug_ip.strip()
        self.username = username.strip()
        self.password = password
        self.plug_model = self.normalize_model(plug_model)

        self.plug_name: Optional[str] = None
        self.mac_address: Optional[str] = None
        self.detected_model: Optional[str] = None
        self.rssi: Optional[int] = None
        self.device_on: Optional[bool] = None
        self.last_sync_ok: bool = False
        self.last_error: Optional[str] = None
        self.last_synced_at: Optional[str] = None

    @staticmethod
    def normalize_model(model: Optional[str]) -> str:
        cleaned = (model or "generic").strip().lower()
        return cleaned if cleaned in SUPPORTED_MODELS else "generic"

    def is_configured(self) -> bool:
        return bool(self.plug_ip and self.username and self.password)

    def to_public_status(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "configured": self.is_configured(),
            "plug_ip": self.plug_ip,
            "username": self.username,
            "has_password": bool(self.password),
            "plug_model": self.plug_model,
            "plug_name": self.plug_name,
            "mac_address": self.mac_address,
            "detected_model": self.detected_model,
            "rssi": self.rssi,
            "device_on": self.device_on,
            "last_sync_ok": self.last_sync_ok,
            "last_error": self.last_error,
            "last_synced_at": self.last_synced_at,
        }

    def update_config(
        self,
        enabled: Optional[bool] = None,
        plug_ip: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        plug_model: Optional[str] = None,
    ) -> None:
        if enabled is not None:
            self.enabled = bool(enabled)
        if plug_ip is not None:
            self.plug_ip = plug_ip.strip()
        if username is not None:
            self.username = username.strip()
        if password is not None and password != "":
            self.password = password
        if plug_model is not None:
            self.plug_model = self.normalize_model(plug_model)

    async def _get_device_handle(
        self,
        ip: str,
        username: str,
        password: str,
        model: str = "generic",
        timeout: float = 4.0,
    ) -> Any:
        try:
            from tapo import ApiClient
        except ImportError as exc:
            raise RuntimeError("Python 'tapo' package is not installed in this environment.") from exc

        client = ApiClient(username, password)
        normalized = self.normalize_model(model)
        method_order = {
            "p100": ["p100", "p105", "p110"],
            "p105": ["p105", "p100", "p110"],
            "p110": ["p110", "p115", "p100"],
            "p115": ["p115", "p110", "p105"],
            "generic": ["p100", "p105", "p110", "p115"],
        }[normalized]

        last_exc: Optional[Exception] = None
        for method_name in method_order:
            factory = getattr(client, method_name, None)
            if factory is None:
                continue
            try:
                return await asyncio.wait_for(factory(ip), timeout=timeout)
            except Exception as exc:
                last_exc = exc
                # Retry next handler only on method/attribute incompatibility, not timeouts/auth
                if isinstance(exc, asyncio.TimeoutError):
                    raise
        if last_exc:
            raise last_exc
        raise RuntimeError("No compatible Tapo client handler found.")

    async def test_connection(
        self,
        ip: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 5.0,
    ) -> Dict[str, Any]:
        target_ip = (ip if ip is not None else self.plug_ip).strip()
        target_user = (username if username is not None else self.username).strip()
        target_pass = password if (password is not None and password != "") else self.password
        target_model = self.normalize_model(model if model is not None else self.plug_model)

        if not target_ip or not target_user or not target_pass:
            err = "Tapo Plug IP, TP-Link account email, and password are all required."
            self.last_sync_ok = False
            self.last_error = err
            return {"ok": False, "error": err, "status": self.to_public_status()}

        try:
            device = await self._get_device_handle(target_ip, target_user, target_pass, target_model, timeout=timeout)
            raw_info = await asyncio.wait_for(device.get_device_info(), timeout=timeout)
            info = _extract_info_dict(raw_info)

            now_iso = datetime.now(LOCAL_TZ).isoformat()
            self.plug_name = info.get("nickname") or self.plug_name or "Tapo Smart Plug"
            self.mac_address = info.get("mac") or self.mac_address
            self.detected_model = info.get("model") or target_model.upper()
            self.rssi = info.get("rssi")
            if "device_on" in info and info["device_on"] is not None:
                self.device_on = bool(info["device_on"])
            self.last_sync_ok = True
            self.last_error = None
            self.last_synced_at = now_iso

            return {
                "ok": True,
                "device_info": info,
                "status": self.to_public_status(),
            }
        except Exception as exc:
            err = format_tapo_error(exc)
            self.last_sync_ok = False
            self.last_error = err
            self.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
            return {"ok": False, "error": err, "status": self.to_public_status()}

    async def set_power(self, is_on: bool, timeout: float = 4.0) -> Dict[str, Any]:
        """Switches the physical Tapo plug ON or OFF when enabled and configured."""
        if not self.enabled:
            return {"ok": False, "skipped": True, "reason": "disabled", "status": self.to_public_status()}
        if not self.is_configured():
            return {"ok": False, "skipped": True, "reason": "unconfigured", "status": self.to_public_status()}

        try:
            device = await self._get_device_handle(
                self.plug_ip,
                self.username,
                self.password,
                self.plug_model,
                timeout=timeout,
            )
            if is_on:
                await asyncio.wait_for(device.on(), timeout=timeout)
            else:
                await asyncio.wait_for(device.off(), timeout=timeout)

            now_iso = datetime.now(LOCAL_TZ).isoformat()
            self.device_on = bool(is_on)
            self.last_sync_ok = True
            self.last_error = None
            self.last_synced_at = now_iso

            # Best-effort info refresh for nickname / RSSI
            try:
                info = _extract_info_dict(await asyncio.wait_for(device.get_device_info(), timeout=2.0))
                if info.get("nickname"):
                    self.plug_name = info["nickname"]
                if info.get("mac"):
                    self.mac_address = info["mac"]
                if info.get("model"):
                    self.detected_model = info["model"]
                if info.get("rssi") is not None:
                    self.rssi = info["rssi"]
            except Exception:
                pass

            return {"ok": True, "device_on": bool(is_on), "status": self.to_public_status()}
        except Exception as exc:
            err = format_tapo_error(exc)
            self.last_sync_ok = False
            self.last_error = err
            self.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
            return {"ok": False, "error": err, "status": self.to_public_status()}

    async def scan_subnet(
        self,
        subnet_cidr: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        model: str = "generic",
    ) -> Dict[str, Any]:
        """
        Scans a local subnet (prefix >= 24) for hosts listening on TCP port 80.
        If Tapo credentials are provided, verifies which hosts respond to the Tapo protocol.
        """
        try:
            network = ipaddress.ip_network(subnet_cidr.strip(), strict=False)
        except ValueError as exc:
            return {"ok": False, "error": f"Invalid subnet CIDR: {exc}", "hosts": []}

        if network.version != 4 or network.prefixlen < 24:
            return {
                "ok": False,
                "error": "Please use an IPv4 /24 or smaller subnet (e.g. 192.168.1.0/24 or 172.20.10.0/28).",
                "hosts": [],
            }

        hosts = [str(ip) for ip in network.hosts()]
        semaphore = asyncio.Semaphore(64)

        async def _probe_port_80(ip_str: str) -> Optional[str]:
            async with semaphore:
                try:
                    reader, writer = await asyncio.wait_for(asyncio.open_connection(ip_str, 80), timeout=0.45)
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:
                        pass
                    return ip_str
                except Exception:
                    return None

        probe_results = await asyncio.gather(*(_probe_port_80(h) for h in hosts))
        open_ips = [ip for ip in probe_results if ip]

        target_user = (username if username is not None else self.username).strip()
        target_pass = password if (password is not None and password != "") else self.password

        candidates: List[Dict[str, Any]] = []
        for ip_str in open_ips:
            entry: Dict[str, Any] = {"ip": ip_str, "port_80_open": True, "tapo_verified": False}
            if target_user and target_pass:
                try:
                    device = await self._get_device_handle(ip_str, target_user, target_pass, model, timeout=2.0)
                    info = _extract_info_dict(await asyncio.wait_for(device.get_device_info(), timeout=2.0))
                    entry["tapo_verified"] = True
                    entry["nickname"] = info.get("nickname")
                    entry["model"] = info.get("model")
                    entry["mac"] = info.get("mac")
                    entry["device_on"] = info.get("device_on")
                except Exception:
                    pass
            candidates.append(entry)

        # Sort verified Tapo devices first
        candidates.sort(key=lambda item: (not item["tapo_verified"], item["ip"]))
        return {
            "ok": True,
            "subnet": str(network),
            "scanned_hosts": len(hosts),
            "hosts": candidates,
        }
