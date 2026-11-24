/*
 * ===================================================================================
 * Thesis Project: Smart Classroom Device Controller
 * Hardware: ESP32 DevKit V1 (30 or 38 pins)
 * Devices Controlled: 2 Lights (GPIO 18, 19) + 3 E-Fans (GPIO 21, 22, 23)
 * Feature: Real-time API Sync + 7:00 PM (19:00) Automatic Time-Based Shutoff
 * ===================================================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <time.h>

// -----------------------------------------------------------------------------------
// 1. Wi-Fi & Backend Configuration
// -----------------------------------------------------------------------------------
const char* WIFI_SSID     = "YOUR_WIFI_NAME";        // Replace with your Wi-Fi SSID
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";    // Replace with your Wi-Fi Password

// Replace with your computer's local IP address on the same Wi-Fi (e.g. 192.168.1.100)
// To check your computer IP: Open PowerShell and run 'ipconfig'
const char* BACKEND_SERVER_IP   = "192.168.1.100";
const int   BACKEND_SERVER_PORT = 8000;

// API Endpoints
String STATUS_ENDPOINT    = String("http://") + BACKEND_SERVER_IP + ":" + BACKEND_SERVER_PORT + "/api/v1/devices/esp32/status";
String HEARTBEAT_ENDPOINT = String("http://") + BACKEND_SERVER_IP + ":" + BACKEND_SERVER_PORT + "/api/v1/devices/esp32/heartbeat";

// -----------------------------------------------------------------------------------
// 2. Hardware Relay Pin Assignments
// -----------------------------------------------------------------------------------
const int RELAY_LIGHT_1 = 18;  // Light 1 (Front Board Area)
const int RELAY_LIGHT_2 = 19;  // Light 2 (Rear Classroom Area)
const int RELAY_FAN_1   = 21;  // E-Fan 1 (Left Wall)
const int RELAY_FAN_2   = 22;  // E-Fan 2 (Center Ceiling)
const int RELAY_FAN_3   = 23;  // E-Fan 3 (Right Wall)

// Relay Logic: Most 5V relay modules are ACTIVE-LOW (LOW = ON, HIGH = OFF).
// If your relay module is Active-HIGH, set this to false.
const bool RELAY_ACTIVE_LOW = true;

#define RELAY_STATE_ON  (RELAY_ACTIVE_LOW ? LOW : HIGH)
#define RELAY_STATE_OFF (RELAY_ACTIVE_LOW ? HIGH : LOW)

// -----------------------------------------------------------------------------------
// 3. NTP Time Configuration (UTC+8 for Philippines / Local Timezone)
// -----------------------------------------------------------------------------------
const char* NTP_SERVER          = "pool.ntp.org";
const long  GMT_OFFSET_SEC      = 8 * 3600;  // UTC+8: 28800 seconds
const int   DAYLIGHT_OFFSET_SEC = 0;

// -----------------------------------------------------------------------------------
// 4. Timing Variables
// -----------------------------------------------------------------------------------
unsigned long lastPollTime      = 0;
const unsigned long POLL_INTERVAL = 1500;  // Poll backend every 1.5 seconds

unsigned long lastHeartbeatTime = 0;
const unsigned long HEARTBEAT_INTERVAL = 30000; // Heartbeat every 30 seconds

int lastAutoShutoffDay = -1;  // Prevent repeating shutoff multiple times during 19:00 minute

// Track current physical state of relays
bool state_light_1 = false;
bool state_light_2 = false;
bool state_fan_1   = false;
bool state_fan_2   = false;
bool state_fan_3   = false;

// -----------------------------------------------------------------------------------
// Helper: Apply Relay States to Physical Pins
// -----------------------------------------------------------------------------------
void applyRelays(bool l1, bool l2, bool f1, bool f2, bool f3) {
    state_light_1 = l1;
    state_light_2 = l2;
    state_fan_1   = f1;
    state_fan_2   = f2;
    state_fan_3   = f3;

    digitalWrite(RELAY_LIGHT_1, l1 ? RELAY_STATE_ON : RELAY_STATE_OFF);
    digitalWrite(RELAY_LIGHT_2, l2 ? RELAY_STATE_ON : RELAY_STATE_OFF);
    digitalWrite(RELAY_FAN_1,   f1 ? RELAY_STATE_ON : RELAY_STATE_OFF);
    digitalWrite(RELAY_FAN_2,   f2 ? RELAY_STATE_ON : RELAY_STATE_OFF);
    digitalWrite(RELAY_FAN_3,   f3 ? RELAY_STATE_ON : RELAY_STATE_OFF);
}

// -----------------------------------------------------------------------------------
// Helper: Turn OFF All 5 Smart Devices (Emergency / 7:00 PM Shutoff)
// -----------------------------------------------------------------------------------
void shutOffAllDevices(const char* reason) {
    Serial.println(String("[SHUTOFF] >>> ") + reason + " - Turning OFF all 5 devices!");
    applyRelays(false, false, false, false, false);
}

// -----------------------------------------------------------------------------------
// Helper: Check Local Clock for 7:00 PM (19:00) Auto-Shutoff Fail-safe
// -----------------------------------------------------------------------------------
void checkLocalTimeSchedule() {
    struct tm timeinfo;
    if (!getLocalTime(&timeinfo)) {
        return; // Time not yet synced via NTP
    }

    // 7:00 PM is 19:00:00
    if (timeinfo.tm_hour == 19 && timeinfo.tm_min == 0) {
        if (lastAutoShutoffDay != timeinfo.tm_mday) {
            lastAutoShutoffDay = timeinfo.tm_mday;
            shutOffAllDevices("Local 7:00 PM Clock Reached");
        }
    }
}

// -----------------------------------------------------------------------------------
// Helper: Connect to Wi-Fi
// -----------------------------------------------------------------------------------
void connectWiFi() {
    if (WiFi.status() == WL_CONNECTED) return;

    Serial.print("[WiFi] Connecting to: ");
    Serial.println(WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    int attempts = 0;
    while (WiFi.status() != WL_CONNECTED && attempts < 20) {
        delay(500);
        Serial.print(".");
        attempts++;
    }

    if (WiFi.status() == WL_CONNECTED) {
        Serial.println("\n[WiFi] Connected successfully!");
        Serial.print("[WiFi] ESP32 IP Address: ");
        Serial.println(WiFi.localIP());
        configTime(GMT_OFFSET_SEC, DAYLIGHT_OFFSET_SEC, NTP_SERVER);
    } else {
        Serial.println("\n[WiFi] Connection timed out. Will retry...");
    }
}

// -----------------------------------------------------------------------------------
// Polling Function: Fetch Relay States & Server Time from Backend
// -----------------------------------------------------------------------------------
void pollBackendStatus() {
    if (WiFi.status() != WL_CONNECTED) return;

    HTTPClient http;
    http.begin(STATUS_ENDPOINT);
    http.setTimeout(1200);

    int httpCode = http.GET();
    if (httpCode == HTTP_CODE_OK) {
        String payload = http.getString();

        StaticJsonDocument<768> doc;
        DeserializationError error = deserializeJson(doc, payload);

        if (!error) {
            bool l1 = doc["devices"]["light_1"] | false;
            bool l2 = doc["devices"]["light_2"] | false;
            bool f1 = doc["devices"]["fan_1"]   | false;
            bool f2 = doc["devices"]["fan_2"]   | false;
            bool f3 = doc["devices"]["fan_3"]   | false;

            // Only update and log if states changed
            if (l1 != state_light_1 || l2 != state_light_2 ||
                f1 != state_fan_1   || f2 != state_fan_2   || f3 != state_fan_3) {
                Serial.printf("[SYNC] Updated States: L1=%d, L2=%d, F1=%d, F2=%d, F3=%d\n",
                              l1, l2, f1, f2, f3);
                applyRelays(l1, l2, f1, f2, f3);
            }
        }
    } else {
        // HTTP request failed
        // Serial.printf("[HTTP] GET failed, code: %d\n", httpCode);
    }
    http.end();
}

// -----------------------------------------------------------------------------------
// Heartbeat Function: Send telemetry to Backend
// -----------------------------------------------------------------------------------
void sendHeartbeat() {
    if (WiFi.status() != WL_CONNECTED) return;

    HTTPClient http;
    http.begin(HEARTBEAT_ENDPOINT);
    http.addHeader("Content-Type", "application/json");

    StaticJsonDocument<256> doc;
    doc["ip_address"]      = WiFi.localIP().toString();
    doc["wifi_rssi"]       = WiFi.RSSI();
    doc["uptime_seconds"]  = millis() / 1000;
    doc["mac_address"]     = WiFi.macAddress();
    doc["firmware_version"]= "1.0.0";

    String jsonString;
    serializeJson(doc, jsonString);

    int httpCode = http.POST(jsonString);
    if (httpCode == HTTP_CODE_OK) {
        // Heartbeat acknowledged
    }
    http.end();
}

// -----------------------------------------------------------------------------------
// SETUP
// -----------------------------------------------------------------------------------
void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println("\n========================================================");
    Serial.println("   ESP32 SMART CLASSROOM CONTROLLER INITIALIZING");
    Serial.println("========================================================");

    // Initialize Relay Output Pins
    pinMode(RELAY_LIGHT_1, OUTPUT);
    pinMode(RELAY_LIGHT_2, OUTPUT);
    pinMode(RELAY_FAN_1,   OUTPUT);
    pinMode(RELAY_FAN_2,   OUTPUT);
    pinMode(RELAY_FAN_3,   OUTPUT);

    // Default: Start with all devices OFF for safety
    shutOffAllDevices("Initial Boot Default");

    // Connect to Wi-Fi
    connectWiFi();
}

// -----------------------------------------------------------------------------------
// MAIN LOOP
// -----------------------------------------------------------------------------------
void loop() {
    // 1. Maintain Wi-Fi connection
    if (WiFi.status() != WL_CONNECTED) {
        connectWiFi();
    }

    // 2. Poll Backend status every POLL_INTERVAL ms
    unsigned long currentMillis = millis();
    if (currentMillis - lastPollTime >= POLL_INTERVAL) {
        lastPollTime = currentMillis;
        pollBackendStatus();
    }

    // 3. Fail-safe local clock check for 7:00 PM auto shutoff
    checkLocalTimeSchedule();

    // 4. Send telemetry heartbeat every HEARTBEAT_INTERVAL ms
    if (currentMillis - lastHeartbeatTime >= HEARTBEAT_INTERVAL) {
        lastHeartbeatTime = currentMillis;
        sendHeartbeat();
    }
}
