# ESP32 Smart Classroom Hardware Guide

Firmware sketch and wiring guide for the **ESP32 microcontroller** connected to the classroom **breaker** (Lights) and time-based auto-shutoff synchronization.

> **Note on E-Fans:** The 4 Classroom E-Fans are **not** wired to the ESP32. They are plugged into a single **TP-Link Tapo Mini Smart Wi-Fi Plug**, which is controlled directly over the local Wi-Fi network by the FastAPI backend.

---

## Hardware Pin Mapping

| Circuit Switch | Controller | Hardware Nodes | ESP32 GPIO Pins / Interface |
|---|---|---|---|
| **Lights (1 Master Switch)** | **ESP32 (Breaker)** | Light 1 (Front) &amp; Light 2 (Rear) | `GPIO 18`, `GPIO 19` (Relay IN 1, IN 2) |
| **E-Fans (1 Master Switch)** | **Tapo Smart Wi-Fi Plug** | E-Fan 1, E-Fan 2, E-Fan 3 &amp; E-Fan 4 | Local Wi-Fi LAN (Direct from Backend) |

- **Power:** Share a common `GND` between the ESP32 and your breaker Relay Module.

---

## Automated Features

1. **Unified Breaker Switch Sync:** Toggling the single **Lights** switch activates/deactivates both `GPIO 18` and `GPIO 19` together.
2. **Time-Based Switch Off (Enable / Disable):**
   - Polls `auto_shutoff_enabled` and `auto_shutoff_time` (default `19:00:00` / 7:00 PM) from `GET /api/v1/devices/esp32/status`.
   - When **Enabled**, the ESP32 NTP fail-safe clock cuts power to the Lights breaker while the FastAPI backend turns OFF the Tapo Smart Plug (4 E-Fans) and ends CCTV Detection.
   - When **Disabled** in the dashboard, both the server scheduler and the ESP32 fail-safe stay bypassed.

---

## Setup Instructions

1. Install **ESP32 by Espressif Systems** in Arduino IDE Boards Manager.
2. Install **`ArduinoJson`** from Arduino Library Manager.
3. Open [esp32_smart_classroom.ino](file:///c:/Users/ACER-Pc/Downloads/Thesis%20Real/Thesis/esp32/esp32_smart_classroom.ino) and update:
   - `WIFI_SSID`
   - `WIFI_PASSWORD`
   - `BACKEND_SERVER_IP` (run `ipconfig` on your PC to get your IPv4 address)
4. Upload to your ESP32 and open Serial Monitor at `115200` baud.
