from typing import List, Optional
from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.routes import devices
from app.services.camera_stream import (
    camera_stream_manager,
    scan_rtsp_subnet,
    test_rtsp_connection,
)

router = APIRouter(prefix="/cameras", tags=["Tapo C310 CCTV Cameras"])


class CameraConfigUpdateRequest(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    model: Optional[str] = Field(default="Tapo C310")
    ip_address: Optional[str] = None
    rtsp_port: Optional[int] = Field(default=None, ge=1, le=65535)
    username: Optional[str] = None
    password: Optional[str] = None
    clear_password: Optional[bool] = False
    stream_profile: Optional[str] = Field(default=None, description="'stream1' (HD) or 'stream2' (SD)")
    custom_rtsp_url: Optional[str] = None
    enabled: Optional[bool] = None
    fps_target: Optional[int] = Field(default=None, ge=1, le=30)


class CameraTestConnectionRequest(BaseModel):
    camera_id: Optional[str] = None
    ip_address: str = ""
    rtsp_port: int = Field(default=554, ge=1, le=65535)
    username: str = ""
    password: str = ""
    stream_profile: str = "stream1"
    custom_rtsp_url: Optional[str] = None


class CameraDiscoverRequest(BaseModel):
    subnet_prefix: str = Field(default="192.168.1", description="First 3 octets, e.g. '192.168.1'")
    port: int = Field(default=554, ge=1, le=65535)


def _is_camera_powered(camera_id: str) -> bool:
    if camera_id == "cam-1":
        return bool(devices.classroom_state.cctv_1)
    if camera_id == "cam-2":
        return bool(devices.classroom_state.cctv_2)
    return True


@router.get("", summary="List configured Tapo C310 CCTV cameras")
async def list_cameras():
    cameras = camera_stream_manager.list_cameras()
    return {
        "total": len(cameras),
        "cameras": cameras,
    }


@router.post("/test-connection", summary="Test Tapo C310 RTSP connection")
async def test_camera_connection(payload: CameraTestConnectionRequest):
    return test_rtsp_connection(
        ip_address=payload.ip_address,
        username=payload.username,
        password=payload.password,
        rtsp_port=payload.rtsp_port,
        stream_profile=payload.stream_profile,
        custom_rtsp_url=payload.custom_rtsp_url,
        camera_id_for_saved_password=payload.camera_id,
        manager=camera_stream_manager,
    )


@router.post("/discover", summary="Scan local subnet for RTSP port 554 cameras")
async def discover_cameras(payload: CameraDiscoverRequest):
    try:
        devices_found = scan_rtsp_subnet(payload.subnet_prefix, port=payload.port)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {
        "subnet": f"{payload.subnet_prefix.strip().rstrip('.')}.0/24",
        "port": payload.port,
        "count": len(devices_found),
        "devices": devices_found,
    }


@router.get("/{camera_id}", summary="Get single CCTV camera details and live status")
async def get_camera(camera_id: str):
    cam = camera_stream_manager.get_camera(camera_id)
    if not cam:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    return cam


@router.put("/{camera_id}/config", summary="Configure & connect a Tapo C310 camera")
async def update_camera_config(camera_id: str, payload: CameraConfigUpdateRequest):
    updates = payload.model_dump(exclude_unset=True)
    updated = camera_stream_manager.update_camera_config(
        camera_id=camera_id,
        updates=updates,
        powered_on=_is_camera_powered(camera_id),
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    return {"success": True, "camera": updated}


@router.post("/{camera_id}/reconnect", summary="Reconnect camera RTSP stream")
async def reconnect_camera(camera_id: str):
    updated = camera_stream_manager.reconnect_camera(
        camera_id, powered_on=_is_camera_powered(camera_id)
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    return {"success": True, "camera": updated}


@router.post("/{camera_id}/disconnect", summary="Disconnect camera RTSP stream")
async def disconnect_camera(camera_id: str):
    updated = camera_stream_manager.disconnect_camera(camera_id)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    return {"success": True, "camera": updated}


@router.get("/{camera_id}/stream", summary="Live MJPEG video stream from Tapo C310")
def stream_camera(camera_id: str):
    worker = camera_stream_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    if not worker.config.is_configured():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Camera '{camera_id}' is not configured yet.",
        )
    if not worker._powered_on:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Camera '{camera_id}' is currently powered OFF (standby).",
        )
    if not worker.is_running() and worker.config.enabled:
        worker.start()

    return StreamingResponse(
        worker.iter_mjpeg(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{camera_id}/snapshot", summary="Latest JPEG frame from Tapo C310")
def snapshot_camera(camera_id: str):
    worker = camera_stream_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    jpeg = worker.get_latest_jpeg()
    if not jpeg:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"No live frame available yet for '{camera_id}'.",
        )
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )
