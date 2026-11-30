import asyncio
import ipaddress
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

LOCAL_TZ = timezone(timedelta(hours=8))

SUPPORTED_VERSIONS = ("auto", "3.1", "3.2", "3.3", "3.4", "3.5")
AUTO_VERSION_ORDER = ("3.4", "3.5", "3.3", "3.1")
VALID_CLOUD_REGIONS = ("us", "eu", "cn", "in", "sg")


def normalize_version(version: Optional[str]) -> str:
    cleaned = (version or "auto").strip().lower()
    return cleaned if cleaned in SUPPORTED_VERSIONS else "auto"


def parse_dps_indices(dps_str: Optional[str]) -> List[int]:
    """Parses comma-separated Tuya DP indices (e.g. '1' or '1,2') into unique positive ints."""
    raw = (dps_str or "1").strip()
    indices: List[int] = []
    for part in raw.split(","):
        token = part.strip()
        if token.isdigit():
            val = int(token)
            if 1 <= val <= 32 and val not in indices:
                indices.append(val)
    return indices or [1]


def normalize_dps_string(dps_str: Optional[str]) -> str:
    return ",".join(str(idx) for idx in parse_dps_indices(dps_str))


def format_tuya_error(raw_error: Any) -> str:
    """Produces an actionable troubleshooting message for Tuya LAN/Cloud errors."""
    if isinstance(raw_error, (asyncio.TimeoutError, TimeoutError)):
        return (
            "Connection timed out. Make sure the Tuya wall switch and Mini PC are on the same "
            "2.4 GHz Wi-Fi network (no AP/client isolation) and verify the switch's local IP."
        )
    msg = str(raw_error).strip() if raw_error is not None else ""
    if not msg:
        msg = raw_error.__class__.__name__ if isinstance(raw_error, Exception) else "Unknown Tuya error"
    lower = msg.lower()

    if (
        "timed out" in lower
        or "timeout" in lower
        or "unreachable" in lower
        or "901" in lower
        or "905" in lower
        or "network error" in lower
    ):
        return (
            "Connection timed out / device unreachable. Make sure the Tuya wall switch is powered on, "
            "connected to the same 2.4 GHz Wi-Fi as the Mini PC, and verify its local IP."
        )
    if "connection refused" in lower or "errno 111" in lower or "winerror 10061" in lower:
        return (
            "Connection refused on TCP port 6668. Verify the IP belongs to your Tuya switch "
            "and check that no other app/hub is holding the local socket."
        )
    if (
        "914" in lower
        or "915" in lower
        or "key" in lower
        or "decrypt" in lower
        or "checksum" in lower
        or "hmac" in lower
        or "format" in lower
        or "unexpected payload" in lower
    ):
        return (
            "Tuya Local Key or Protocol Version mismatch. Double-check the 16-character Local Key "
            "and try Version 'Auto' (or 3.3 / 3.4 / 3.5)."
        )
    return msg


@dataclass
class TuyaSwitchNode:
    """Represents one physical Tuya Wi-Fi Smart Wall Switch on the LAN."""

    slot: str
    label: str
    device_id: str = ""
    ip: str = ""
    local_key: str = ""
    version: str = "auto"
    dps: str = "1"
    detected_version: Optional[str] = None
    device_on: Optional[bool] = None
    dps_state: Dict[str, Any] = field(default_factory=dict)
    last_sync_ok: bool = False
    last_error: Optional[str] = None
    last_synced_at: Optional[str] = None

    def is_configured(self) -> bool:
        return bool(self.device_id.strip() and self.ip.strip() and self.local_key.strip())

    def update(
        self,
        device_id: Optional[str] = None,
        ip: Optional[str] = None,
        local_key: Optional[str] = None,
        version: Optional[str] = None,
        dps: Optional[str] = None,
    ) -> None:
        if device_id is not None:
            self.device_id = device_id.strip()
        if ip is not None:
            self.ip = ip.strip()
        if local_key is not None and local_key.strip() != "":
            self.local_key = local_key.strip()
        if version is not None:
            self.version = normalize_version(version)
            if self.version != "auto":
                self.detected_version = self.version
        if dps is not None:
            self.dps = normalize_dps_string(dps)

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "slot": self.slot,
            "label": self.label,
            "configured": self.is_configured(),
            "device_id": self.device_id,
            "ip": self.ip,
            "has_local_key": bool(self.local_key),
            "version": self.version,
            "dps": self.dps,
            "detected_version": self.detected_version,
            "device_on": self.device_on,
            "dps_state": dict(self.dps_state),
            "last_sync_ok": self.last_sync_ok,
            "last_error": self.last_error,
            "last_synced_at": self.last_synced_at,
        }


class TuyaLightsService:
    """Async controller for 1 or 2 Tuya Wi-Fi Smart Wall Switches (e.g. RF433 2-Gang) over LAN."""

    def __init__(
        self,
        enabled: bool = False,
        switch_1_id: str = "",
        switch_1_ip: str = "",
        switch_1_key: str = "",
        switch_1_version: str = "auto",
        switch_1_dps: str = "1",
        switch_2_id: str = "",
        switch_2_ip: str = "",
        switch_2_key: str = "",
        switch_2_version: str = "auto",
        switch_2_dps: str = "1",
    ) -> None:
        self.enabled = bool(enabled)
        self.switches: Dict[str, TuyaSwitchNode] = {
            "switch_1": TuyaSwitchNode(
                slot="switch_1",
                label="Light Switch 1 (Front / Gang 1)",
                device_id=switch_1_id.strip(),
                ip=switch_1_ip.strip(),
                local_key=switch_1_key.strip(),
                version=normalize_version(switch_1_version),
                dps=normalize_dps_string(switch_1_dps),
            ),
            "switch_2": TuyaSwitchNode(
                slot="switch_2",
                label="Light Switch 2 (Rear / Optional)",
                device_id=switch_2_id.strip(),
                ip=switch_2_ip.strip(),
                local_key=switch_2_key.strip(),
                version=normalize_version(switch_2_version),
                dps=normalize_dps_string(switch_2_dps),
            ),
        }

    def configured_nodes(self) -> List[TuyaSwitchNode]:
        return [node for node in self.switches.values() if node.is_configured()]

    def is_configured(self) -> bool:
        return len(self.configured_nodes()) > 0

    def to_public_status(self) -> Dict[str, Any]:
        nodes = [self.switches["switch_1"], self.switches["switch_2"]]
        configured = [n for n in nodes if n.is_configured()]
        any_error = next((n.last_error for n in configured if n.last_error), None)
        all_ok = bool(configured) and all(n.last_sync_ok for n in configured)
        return {
            "enabled": self.enabled,
            "configured": bool(configured),
            "configured_count": len(configured),
            "last_sync_ok": all_ok,
            "last_error": any_error,
            "switch_1": self.switches["switch_1"].to_public_dict(),
            "switch_2": self.switches["switch_2"].to_public_dict(),
        }

    def update_config(
        self,
        enabled: Optional[bool] = None,
        switch_1: Optional[Dict[str, Any]] = None,
        switch_2: Optional[Dict[str, Any]] = None,
    ) -> None:
        if enabled is not None:
            self.enabled = bool(enabled)
        if switch_1:
            self.switches["switch_1"].update(
                device_id=switch_1.get("device_id"),
                ip=switch_1.get("ip"),
                local_key=switch_1.get("local_key"),
                version=switch_1.get("version"),
                dps=switch_1.get("dps"),
            )
        if switch_2:
            self.switches["switch_2"].update(
                device_id=switch_2.get("device_id"),
                ip=switch_2.get("ip"),
                local_key=switch_2.get("local_key"),
                version=switch_2.get("version"),
                dps=switch_2.get("dps"),
            )

    def _create_device(self, device_id: str, ip: str, local_key: str, version: str, timeout: float) -> Any:
        try:
            import tinytuya
        except ImportError as exc:
            raise RuntimeError("Python 'tinytuya' package is not installed in this environment.") from exc

        dev = tinytuya.OutletDevice(
            dev_id=device_id,
            address=ip,
            local_key=local_key,
            version=float(version),
            connection_timeout=timeout,
            connection_retry_limit=1,
            send_retry_limit=0,
        )
        if hasattr(dev, "set_socketTimeout"):
            dev.set_socketTimeout(timeout)
        if hasattr(dev, "set_socketRetryLimit"):
            dev.set_socketRetryLimit(1)
        return dev

    def _version_candidates(self, version: str, detected_version: Optional[str]) -> List[str]:
        norm = normalize_version(version)
        if norm != "auto":
            return [norm]
        ordered: List[str] = []
        if detected_version and detected_version in AUTO_VERSION_ORDER:
            ordered.append(detected_version)
        for ver in AUTO_VERSION_ORDER:
            if ver not in ordered:
                ordered.append(ver)
        return ordered

    def _probe_and_read_sync(
        self,
        device_id: str,
        ip: str,
        local_key: str,
        version: str,
        detected_version: Optional[str],
        timeout: float,
    ) -> Tuple[str, Dict[str, Any]]:
        last_err: Optional[str] = None
        for ver in self._version_candidates(version, detected_version):
            try:
                dev = self._create_device(device_id, ip, local_key, ver, timeout=timeout)
                resp = dev.status()
                if isinstance(resp, dict) and "dps" in resp and not resp.get("Error"):
                    return ver, resp
                err_text = resp.get("Error") if isinstance(resp, dict) else str(resp)
                last_err = err_text or "No DPS payload returned by switch."
                # Timeout / connection refused / unreachable will fail identically on all versions
                if any(tok in last_err.lower() for tok in ("timed out", "timeout", "refused", "unreachable", "901", "905")):
                    break
            except Exception as exc:
                last_err = str(exc) or exc.__class__.__name__
                if any(tok in last_err.lower() for tok in ("timed out", "timeout", "refused", "unreachable")):
                    break
        raise RuntimeError(last_err or "Failed to communicate with Tuya switch.")

    def _write_dps_sync(
        self,
        device_id: str,
        ip: str,
        local_key: str,
        version: str,
        detected_version: Optional[str],
        dp_map: Dict[str, bool],
        timeout: float,
    ) -> Tuple[str, Dict[str, Any]]:
        last_err: Optional[str] = None
        for ver in self._version_candidates(version, detected_version):
            try:
                dev = self._create_device(device_id, ip, local_key, ver, timeout=timeout)
                if len(dp_map) > 1 and hasattr(dev, "set_multiple_values"):
                    resp = dev.set_multiple_values(dp_map)
                else:
                    resp = None
                    for dp_key, val in dp_map.items():
                        resp = dev.set_status(bool(val), switch=int(dp_key))
                        if isinstance(resp, dict) and resp.get("Error"):
                            break

                if isinstance(resp, dict) and resp.get("Error"):
                    last_err = str(resp.get("Error"))
                    if any(tok in last_err.lower() for tok in ("timed out", "timeout", "refused", "unreachable", "901", "905")):
                        break
                    continue

                return ver, resp if isinstance(resp, dict) else {"dps": dp_map}
            except Exception as exc:
                last_err = str(exc) or exc.__class__.__name__
                if any(tok in last_err.lower() for tok in ("timed out", "timeout", "refused", "unreachable")):
                    break
        raise RuntimeError(last_err or "Failed to set Tuya switch state.")

    async def test_node(
        self,
        slot: str = "switch_1",
        device_id: Optional[str] = None,
        ip: Optional[str] = None,
        local_key: Optional[str] = None,
        version: Optional[str] = None,
        dps: Optional[str] = None,
        timeout: float = 4.0,
    ) -> Dict[str, Any]:
        node = self.switches.get(slot)
        if node is None:
            return {"ok": False, "slot": slot, "error": f"Unknown switch slot '{slot}'."}

        target_id = (device_id if device_id is not None else node.device_id).strip()
        target_ip = (ip if ip is not None else node.ip).strip()
        target_key = (local_key if (local_key is not None and local_key.strip() != "") else node.local_key).strip()
        target_ver = normalize_version(version if version is not None else node.version)
        target_dps = parse_dps_indices(dps if dps is not None else node.dps)

        if not target_id or not target_ip or not target_key:
            err = f"{node.label}: Device ID, Local IP, and Local Key are all required."
            node.last_sync_ok = False
            node.last_error = err
            node.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
            return {"ok": False, "slot": slot, "error": err, "switch": node.to_public_dict()}

        try:
            ver, data = await asyncio.wait_for(
                asyncio.to_thread(
                    self._probe_and_read_sync,
                    target_id,
                    target_ip,
                    target_key,
                    target_ver,
                    node.detected_version,
                    timeout,
                ),
                timeout=timeout + 2.5,
            )
            dps_dict = data.get("dps") if isinstance(data, dict) else {}
            if not isinstance(dps_dict, dict):
                dps_dict = {}

            watched_states = [bool(dps_dict[str(idx)]) for idx in target_dps if str(idx) in dps_dict]
            node.detected_version = ver
            node.dps_state = dps_dict
            if watched_states:
                node.device_on = any(watched_states)
            node.last_sync_ok = True
            node.last_error = None
            node.last_synced_at = datetime.now(LOCAL_TZ).isoformat()

            return {
                "ok": True,
                "slot": slot,
                "detected_version": ver,
                "dps": dps_dict,
                "switch": node.to_public_dict(),
            }
        except Exception as exc:
            err = format_tuya_error(exc)
            node.last_sync_ok = False
            node.last_error = err
            node.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
            return {"ok": False, "slot": slot, "error": err, "switch": node.to_public_dict()}

    async def test_all(self, timeout: float = 4.0) -> Dict[str, Any]:
        configured = self.configured_nodes()
        if not configured:
            return {
                "ok": False,
                "error": "Configure at least Switch 1 (Device ID, Local IP, and Local Key) first.",
                "results": [],
                "status": self.to_public_status(),
            }

        results = await asyncio.gather(*(self.test_node(node.slot, timeout=timeout) for node in configured))
        all_ok = all(r.get("ok") for r in results)
        first_err = next((r.get("error") for r in results if not r.get("ok")), None)
        return {
            "ok": all_ok,
            "error": first_err,
            "results": results,
            "status": self.to_public_status(),
        }

    async def set_lights_power(
        self,
        light_1: bool,
        light_2: Optional[bool] = None,
        timeout: float = 4.0,
    ) -> Dict[str, Any]:
        """Switches configured Tuya wall switch(es) ON or OFF over local Wi-Fi."""
        if not self.enabled:
            return {"ok": False, "skipped": True, "reason": "disabled", "status": self.to_public_status()}
        if not self.is_configured():
            return {"ok": False, "skipped": True, "reason": "unconfigured", "status": self.to_public_status()}

        target_l1 = bool(light_1)
        target_l2 = bool(light_1 if light_2 is None else light_2)

        sw1 = self.switches["switch_1"]
        sw2 = self.switches["switch_2"]

        tasks: List[Tuple[TuyaSwitchNode, Dict[str, bool]]] = []
        if sw1.is_configured() and sw2.is_configured():
            tasks.append((sw1, {str(idx): target_l1 for idx in parse_dps_indices(sw1.dps)}))
            tasks.append((sw2, {str(idx): target_l2 for idx in parse_dps_indices(sw2.dps)}))
        elif sw1.is_configured():
            dps_list = parse_dps_indices(sw1.dps)
            if len(dps_list) >= 2:
                dp_map = {str(dps_list[0]): target_l1, str(dps_list[1]): target_l2}
                for extra in dps_list[2:]:
                    dp_map[str(extra)] = target_l1 or target_l2
            else:
                dp_map = {str(dps_list[0]): target_l1 or target_l2}
            tasks.append((sw1, dp_map))
        elif sw2.is_configured():
            dps_list = parse_dps_indices(sw2.dps)
            dp_map = {str(idx): (target_l2 if light_2 is not None else target_l1) for idx in dps_list}
            tasks.append((sw2, dp_map))

        async def _apply(node: TuyaSwitchNode, dp_map: Dict[str, bool]) -> Dict[str, Any]:
            try:
                ver, resp = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._write_dps_sync,
                        node.device_id,
                        node.ip,
                        node.local_key,
                        node.version,
                        node.detected_version,
                        dp_map,
                        timeout,
                    ),
                    timeout=timeout + 2.5,
                )
                node.detected_version = ver
                if isinstance(resp, dict) and isinstance(resp.get("dps"), dict):
                    node.dps_state.update(resp["dps"])
                else:
                    node.dps_state.update(dp_map)
                node.device_on = any(dp_map.values())
                node.last_sync_ok = True
                node.last_error = None
                node.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
                return {"ok": True, "slot": node.slot, "ip": node.ip, "dp_map": dp_map}
            except Exception as exc:
                err = format_tuya_error(exc)
                node.last_sync_ok = False
                node.last_error = err
                node.last_synced_at = datetime.now(LOCAL_TZ).isoformat()
                return {"ok": False, "slot": node.slot, "ip": node.ip, "error": err}

        results = await asyncio.gather(*(_apply(node, dp_map) for node, dp_map in tasks))
        all_ok = all(r.get("ok") for r in results)
        first_err = next((r.get("error") for r in results if not r.get("ok")), None)
        return {
            "ok": all_ok,
            "error": first_err,
            "results": results,
            "status": self.to_public_status(),
        }

    async def scan_subnet(self, subnet_cidr: str) -> Dict[str, Any]:
        """Scans an IPv4 /24 (or smaller) subnet for Tuya devices listening on TCP port 6668."""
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

        async def _probe_port_6668(ip_str: str) -> Optional[str]:
            async with semaphore:
                try:
                    _reader, writer = await asyncio.wait_for(asyncio.open_connection(ip_str, 6668), timeout=0.45)
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:
                        pass
                    return ip_str
                except Exception:
                    return None

        # Run TCP port-6668 scan (works through Docker bridge) and best-effort UDP broadcast scan in parallel
        async def _udp_discover() -> Dict[str, Dict[str, Any]]:
            try:
                import tinytuya
            except ImportError:
                return {}
            try:
                raw = await asyncio.wait_for(
                    asyncio.to_thread(tinytuya.deviceScan, False, 1, False),
                    timeout=2.0,
                )
                found: Dict[str, Dict[str, Any]] = {}
                if isinstance(raw, dict):
                    for info in raw.values():
                        if isinstance(info, dict) and info.get("ip"):
                            found[str(info["ip"])] = {
                                "device_id": info.get("gwId") or info.get("id"),
                                "version": str(info.get("version")) if info.get("version") else None,
                                "product_key": info.get("productKey"),
                            }
                return found
            except Exception:
                return {}

        probe_results, udp_map = await asyncio.gather(
            asyncio.gather(*(_probe_port_6668(h) for h in hosts)),
            _udp_discover(),
        )
        open_ips = {ip for ip in probe_results if ip}
        all_ips = sorted(open_ips | set(udp_map.keys()))

        candidates: List[Dict[str, Any]] = []
        for ip_str in all_ips:
            meta = udp_map.get(ip_str, {})
            matched_slot: Optional[str] = None
            matched_version: Optional[str] = meta.get("version")

            # If Switch 1 or Switch 2 already has a Device ID & Local Key saved, identify which IP matches which switch
            if ip_str in open_ips:
                for slot_key in ("switch_1", "switch_2"):
                    node = self.switches[slot_key]
                    if node.device_id and node.local_key:
                        try:
                            ver, _ = await asyncio.wait_for(
                                asyncio.to_thread(
                                    self._probe_and_read_sync,
                                    node.device_id,
                                    ip_str,
                                    node.local_key,
                                    node.version,
                                    node.detected_version,
                                    1.5,
                                ),
                                timeout=3.0,
                            )
                            matched_slot = slot_key
                            matched_version = ver
                            break
                        except Exception:
                            pass

            candidates.append({
                "ip": ip_str,
                "port_6668_open": ip_str in open_ips,
                "udp_discovered": ip_str in udp_map,
                "device_id": meta.get("device_id"),
                "version": matched_version,
                "matched_slot": matched_slot,
            })

        return {
            "ok": True,
            "subnet": str(network),
            "scanned_hosts": len(hosts),
            "hosts": candidates,
        }

    async def fetch_cloud_devices(
        self,
        api_region: str,
        api_key: str,
        api_secret: str,
        any_device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """One-time helper to fetch Tuya Device IDs & Local Keys from Tuya IoT Cloud."""
        region = (api_region or "us").strip().lower()
        if region not in VALID_CLOUD_REGIONS:
            return {"ok": False, "error": f"Invalid Tuya region '{region}'. Choose from {', '.join(VALID_CLOUD_REGIONS)}.", "devices": []}

        key = (api_key or "").strip()
        secret = (api_secret or "").strip()
        dev_id = (any_device_id or "").strip() or None
        if not key or not secret:
            return {"ok": False, "error": "Tuya IoT Access ID (API Key) and Access Secret are required.", "devices": []}

        def _query_cloud() -> Any:
            try:
                import tinytuya
            except ImportError as exc:
                raise RuntimeError("Python 'tinytuya' package is not installed in this environment.") from exc
            cloud = tinytuya.Cloud(
                apiRegion=region,
                apiKey=key,
                apiSecret=secret,
                apiDeviceID=dev_id,
            )
            return cloud.getdevices(verbose=False)

        try:
            raw = await asyncio.wait_for(asyncio.to_thread(_query_cloud), timeout=10.0)
        except Exception as exc:
            return {"ok": False, "error": f"Tuya Cloud request failed: {exc}", "devices": []}

        if isinstance(raw, dict) and raw.get("Error"):
            return {"ok": False, "error": str(raw.get("Error")), "devices": []}
        if not isinstance(raw, list):
            return {"ok": False, "error": f"Unexpected Tuya Cloud response: {raw}", "devices": []}

        devices: List[Dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            devices.append({
                "id": item.get("id", ""),
                "name": item.get("name") or item.get("product_name") or "Tuya Device",
                "local_key": item.get("key", ""),
                "ip": item.get("ip", ""),
                "category": item.get("category", ""),
                "product_name": item.get("product_name", ""),
                "mac": item.get("mac", ""),
            })

        return {"ok": True, "count": len(devices), "devices": devices}
