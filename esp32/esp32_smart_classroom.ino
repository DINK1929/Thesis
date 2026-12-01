/*
 * =====================================================================
 * ESP32 Smart Classroom Breaker Controller (Lights + Time Auto-Shutoff)
 * =====================================================================
 * Hardware Architecture:
 *   - ESP32 is connected ONLY to the Classroom Breaker (Lights):
 *       -> GPIO 18 & GPIO 19 drive Light 1 & Light 2 together
 *   - Classroom E-Fans (4 units) are NOT connected to the ESP32; they are
 *     plugged into a single Tapo Mini Smart Wi-Fi Plug controlled directly
 *     over the local network by the FastAPI backend.
 *   - Syncs Time-Based Auto-Shutoff status (Enabled/Disabled + Target Time)
 *     with dual fail-safe local NTP clock shutoff for the breaker.
 *
 * Dependencies (Install via Arduino Library Manager):
 *   - ArduinoJson (v6.x or v7.x) by Benoit Blanchon
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <time.h>

// ---------------------------------------------------------------------
// 1. CONFIGURATION (EDIT THESE FOR YOUR NETWORK)
// ---------------------------------------------------------------------
const char* WIFI_SSID         = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD     = "YOUR_WIFI_PASSWORD";
const char* BACKEND_SERVER_IP = "192.168.1.100"; // Run 'ipconfig' to find PC IPv4
const int   BACKEND_PORT      = 8000;

// Relay logic: true = Active-LOW (0V triggers relay), false = Active-HIGH (3.3V triggers relay)
const bool RELAY_ACTIVE_LOW   = true;

// Polling & Heartbeat Intervals
const unsigned long POLL_INTERVAL_MS      = 1500;
const unsigned long HEARTBEAT_INTERVAL_MS = 15000;

// NTP Timezone (UTC+8 = 28800 seconds)
const long GMT_OFFSET_SEC      = 8 * 3600;
const int  DAYLIGHT_OFFSET_SEC = 0;
const char* NTP_SERVER         = "pool.ntp.org";

// ---------------------------------------------------------------------
// 2. GPIO PIN DEFINITIONS (ESP32 Breaker Relays Only)
// ---------------------------------------------------------------------
const int PIN_LIGHT_1 = 18;
const int PIN_LIGHT_2 = 19;

// ---------------------------------------------------------------------
// 3. STATE VARIABLES
// ---------------------------------------------------------------------
bool stateLightsOn        = false;
bool autoShutoffEnabled   = true;
int  shutoffTargetHour    = 19; // Default 7:00 PM
int  shutoffTargetMinute  = 0;
int  lastTriggeredDay     = -1;

unsigned long lastPollTime      = 0;
unsigned long lastHeartbeatTime = 0;

void writeRelay(int pin, bool isOn) {
  if (RELAY_ACTIVE_LOW) {
    digitalWrite(pin, isOn ? LOW : HIGH);
  } else {
    digitalWrite(pin, isOn ? HIGH : LOW);
  }
}

void applyBreakerRelays() {
  writeRelay(PIN_LIGHT_1, stateLightsOn);
  writeRelay(PIN_LIGHT_2, stateLightsOn);
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("[WiFi] Connecting to ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n[WiFi] Connected! IP: " + WiFi.localIP().toString());
    configTime(GMT_OFFSET_SEC, DAYLIGHT_OFFSET_SEC, NTP_SERVER);
  } else {
    Serial.println("\n[WiFi] Connection failed, retrying later.");
  }
}

void parseShutoffTime(const char* timeStr) {
  if (!timeStr) return;
  int h = 19, m = 0;
  if (sscanf(timeStr, "%d:%d", &h, &m) == 2) {
    shutoffTargetHour   = h;
    shutoffTargetMinute = m;
  }
}

void pollBackendStatus() {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = "http://" + String(BACKEND_SERVER_IP) + ":" + String(BACKEND_PORT) + "/api/v1/devices/esp32/status";
  http.begin(url);
  http.setTimeout(2500);

  int httpCode = http.GET();
  if (httpCode == HTTP_CODE_OK) {
    String payload = http.getString();
    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, payload);

    if (!err) {
      bool newLights = doc["lights_on"] | false;
      autoShutoffEnabled = doc["auto_shutoff_enabled"] | true;
      parseShutoffTime(doc["auto_shutoff_time"] | "19:00:00");

      if (newLights != stateLightsOn) {
        stateLightsOn = newLights;
        applyBreakerRelays();
        Serial.printf("[SYNC] Breaker Lights=%s | AutoShutoff=%s (%02d:%02d)\n",
                      stateLightsOn ? "ON" : "OFF",
                      autoShutoffEnabled ? "ENABLED" : "DISABLED",
                      shutoffTargetHour, shutoffTargetMinute);
      }
    }
  } else {
    Serial.printf("[HTTP] Poll failed: %d\n", httpCode);
  }
  http.end();
}

void sendHeartbeat() {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  String url = "http://" + String(BACKEND_SERVER_IP) + ":" + String(BACKEND_PORT) + "/api/v1/devices/esp32/heartbeat";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(2000);

  JsonDocument doc;
  doc["ip_address"]       = WiFi.localIP().toString();
  doc["wifi_rssi"]        = WiFi.RSSI();
  doc["uptime_seconds"]   = millis() / 1000;
  doc["mac_address"]      = WiFi.macAddress();
  doc["firmware_version"] = "1.2.0";

  String body;
  serializeJson(doc, body);
  http.POST(body);
  http.end();
}

void checkLocalFailSafeShutoff() {
  if (!autoShutoffEnabled) return;

  struct tm timeinfo;
  if (!getLocalTime(&timeinfo, 100)) return;

  if (timeinfo.tm_hour == shutoffTargetHour &&
      timeinfo.tm_min == shutoffTargetMinute &&
      lastTriggeredDay != timeinfo.tm_mday) {
    lastTriggeredDay = timeinfo.tm_mday;
    Serial.println("[FAIL-SAFE] Scheduled auto-shutoff triggered! Turning OFF Breaker Lights.");
    stateLightsOn = false;
    applyBreakerRelays();
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(PIN_LIGHT_1, OUTPUT);
  pinMode(PIN_LIGHT_2, OUTPUT);
  applyBreakerRelays();

  connectWiFi();
  pollBackendStatus();
  sendHeartbeat();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  unsigned long now = millis();
  if (now - lastPollTime >= POLL_INTERVAL_MS) {
    lastPollTime = now;
    pollBackendStatus();
  }

  if (now - lastHeartbeatTime >= HEARTBEAT_INTERVAL_MS) {
    lastHeartbeatTime = now;
    sendHeartbeat();
  }

  checkLocalFailSafeShutoff();
}
