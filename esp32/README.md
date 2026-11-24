# 🔌 ESP32 Smart Classroom Controller Guide

This folder contains the complete Arduino firmware sketch for the **ESP32 microcontroller** responsible for controlling the **2 Lights** and **3 E-Fans**, featuring automatic synchronization with the FastAPI backend and a **7:00 PM (19:00) time-based auto-shutoff**.

---

## 🛠️ Hardware Requirements

| Component | Quantity | Description |
|---|---|---|
| **ESP32 Development Board** | 1 | 30-pin or 38-pin ESP-WROOM-32 DevKit |
| **5-Channel (or 8-Channel) 5V Relay Module** | 1 | Optocoupler-isolated relay module |
| **5V 2A DC Power Supply** | 1 | Powers the relay board and ESP32 |
| **AC Appliances** | 5 | 2 Lights (220V AC) + 3 Electric Fans (220V AC) |
| **Female-to-Female Jumper Wires** | 7+ | Connections between ESP32 and Relay board |

---

## 📌 GPIO Relay Pinout Mapping

| Device | ESP32 GPIO Pin | Relay Channel | Device Type | Default State |
|---|---|---|---|---|
| **Light 1 (Front Board)** | `GPIO 18` | IN 1 | Light | `OFF` |
| **Light 2 (Rear Room)** | `GPIO 19` | IN 2 | Light | `OFF` |
| **E-Fan 1 (Left Wall)** | `GPIO 21` | IN 3 | E-Fan | `OFF` |
| **E-Fan 2 (Center Ceiling)**| `GPIO 22` | IN 4 | E-Fan | `OFF` |
| **E-Fan 3 (Right Wall)** | `GPIO 23` | IN 5 | E-Fan | `OFF` |

### Power Wiring:
- **ESP32 `GND`** &rarr; **Relay `GND`** *(Must share common Ground)*
- **External 5V `VCC`** &rarr; **Relay `VCC`**
- **ESP32 `VIN` / `5V`** &rarr; **5V Power Source**

---

## ⏰ How the 7:00 PM Auto-Shutoff Works

The system features **dual fail-safe automation**:

1. **Server-Side Automation (Primary)**:
   - The FastAPI backend checks the local clock every 5 seconds.
   - At exactly **19:00 (7:00 PM)**, the backend automatically flips `light_1`, `light_2`, `fan_1`, `fan_2`, and `fan_3` to `FALSE`, logs an audit entry in PostgreSQL, and alerts the frontend.
   - When the ESP32 polls `http://<SERVER_IP>:8000/api/v1/devices/esp32/status`, it immediately cuts power to all 5 relays.

2. **On-Board ESP32 Clock Fail-Safe (Secondary)**:
   - The ESP32 also synchronizes its internal RTC with NTP (`pool.ntp.org` UTC+8).
   - If the classroom Wi-Fi temporarily disconnects right before 7:00 PM, the ESP32's internal timer detects `19:00:00` and physically turns off all 5 relays on its own!

---

## 💻 Arduino IDE Setup Instructions

### 1. Install ESP32 Board in Arduino IDE:
1. Open Arduino IDE &rarr; **File** &rarr; **Preferences**.
2. In **Additional boards manager URLs**, add:
   ```
   https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   ```
3. Go to **Tools** &rarr; **Board** &rarr; **Boards Manager** &rarr; search for **ESP32** by Espressif Systems and click **Install**.

### 2. Install ArduinoJson Library:
1. Go to **Sketch** &rarr; **Include Library** &rarr; **Manage Libraries...**.
2. Search for **`ArduinoJson`** (by Benoit Blanchon) &rarr; install version **6.x** or **7.x**.

### 3. Configure the Sketch:
1. Open [esp32_smart_classroom.ino](file:///c:/Users/ACER-Pc/Downloads/Thesis%20Real/Thesis/esp32/esp32_smart_classroom.ino).
2. Edit lines 16–22 with your Wi-Fi name, password, and your computer's IP address:
   ```cpp
   const char* WIFI_SSID     = "Your_WiFi_Name";
   const char* WIFI_PASSWORD = "Your_WiFi_Password";
   const char* BACKEND_SERVER_IP = "192.168.1.xxx"; // Run 'ipconfig' in PowerShell to find your IPv4
   ```
3. Connect your ESP32 via micro-USB.
4. Select your COM Port under **Tools** &rarr; **Port**.
5. Click **Upload** (Arrow icon).

---

## 🔍 How to Test the ESP32 Connection

1. Open the **Serial Monitor** in Arduino IDE at **115200 baud**.
2. You will see:
   ```
   [WiFi] Connecting to: Your_WiFi_Name...
   [WiFi] Connected successfully!
   [WiFi] ESP32 IP Address: 192.168.1.150
   [SYNC] Updated States: L1=0, L2=0, F1=0, F2=0, F3=0
   ```
3. In your web browser, open the Smart Devices Hub: **[http://localhost:5000/devices](http://localhost:5000/devices)**.
4. Click **"TURN ON"** on any Light or E-Fan &rarr; within 1.5 seconds, the ESP32 Serial Monitor logs the change and physically clicks the corresponding relay ON!
5. Click **"⚡ Test 7 PM Shutoff"** on the dashboard &rarr; all 5 relays immediately click OFF!
