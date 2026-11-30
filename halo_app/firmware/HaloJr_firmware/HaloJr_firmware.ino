// Halo Jr. firmware - ESP32 + Adafruit PCA9685
// Upload this ONCE. After that everything (levels, speed, directions, gimbal, tracking)
// is controlled from the web app on the laptop. The ESP32 only moves servos and the light.
//
// Talks over USB *and* Wi-Fi at the same time:
//   - The ESP32 makes its own Wi-Fi called "HaloJr" (password halojr123). Connect the laptop
//     to it and pick "Wi-Fi: HaloJr" in the app. No router or internet needed (works at uni).
//   - Optional: put your home Wi-Fi below and it also joins that network.
//
// Library: "Adafruit PWM Servo Driver Library"
// Board:   ESP32 Dev Module, Serial 115200 (classic ESP32, one USB port)
//
// Commands (one per line, sent by the web app):
//   T ms a0 a1 ... a15             move channels 0..15 to angle (0..180) over ms milliseconds, all together.
//                                  Use -1 for a channel you don't want to move.
//   L duty                         lamp light brightness 0..255 (LED / MOSFET on LIGHT_PIN)
//   C min max                      servo pulse range in microseconds (e.g. C 500 2400)
//   X                              release all servos (they go limp)
//   R                              report current angles
//   ?                              hello
//   W ip {json}                    send a WiZ bulb command (UDP 38899) to a bulb on the ESP32's Wi-Fi
//   F                              find WiZ bulbs on the ESP32's Wi-Fi (answers "WIZ <ip>" lines)
//   N name|password                rename the ESP32's Wi-Fi (saved; password 8+ chars, or empty = open)

#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Preferences.h>
#include <Adafruit_PWMServoDriver.h>

// ---- ESP32 -> PCA9685 wiring ----
// Classic ESP32: GPIO 34/35 are input-only (can't drive I2C), so I2C uses 32/33.
// (On an ESP32-S3 use 8/9 instead: 32/33 there belong to its memory chip.)
const int SDA_PIN = 32;            // -> PCA9685 SDA
const int SCL_PIN = 33;            // -> PCA9685 SCL

// ---- Wi-Fi ----
// If the ESP32 keeps restarting ("rst:" over and over in the Serial Monitor), its power dips when
// Wi-Fi starts. Use a better USB cable/port or 5 V on VIN, or set USE_WIFI to false (USB only).
const bool USE_WIFI = true;
// The ESP32's own network. Default HaloJr / halojr123; change it from the app (Settings) without
// re-uploading. Tip: give it your HOME Wi-Fi's name and password and a WiZ bulb set up at home
// will join it by itself anywhere (it thinks it's home).
String apSsid = "HaloJr";
String apPass = "halojr123";
Preferences prefs;
WiFiUDP udp;
const int WIZ_PORT = 38899;
const char* HOME_SSID = "";             // optional: your router's name, or leave ""
const char* HOME_PASS = "";
const int   TCP_PORT  = 3333;
WiFiServer server(TCP_PORT);
WiFiClient client;
String netLine;
bool pcaFound = false;

Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

const int NCH = 16;
const int LIGHT_PIN = 25;          // optional: gate of a logic-level MOSFET driving the lamp LED

int pulseMin = 500, pulseMax = 2400;
float cur[NCH], fromA[NCH], toA[NCH];
unsigned long t0[NCH], dur[NCH];
bool active[NCH];    // channel has received at least one target
bool moving[NCH];
unsigned long lastTick = 0;
unsigned long lastCheck = 0;
uint8_t goodPrescale = 0;          // what the PCA9685 should hold; a power dip resets it to 30
int pcaResets = 0;
String line;

// ESP32-S3 has two USB sockets: "USB" (built-in) and "COM"/"UART" (USB chip). With "USB CDC On Boot"
// Enabled, Serial is the USB socket; Serial0 is the COM socket. We listen and answer on BOTH,
// so the app works whichever socket the cable is in.
#if ARDUINO_USB_CDC_ON_BOOT
#define UART_TOO 1
String line0;
#endif

float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

void writeAngle(int ch, float a) {
  a = clampf(a, 0, 180);
  float us = pulseMin + a * (pulseMax - pulseMin) / 180.0;
  pwm.writeMicroseconds(ch, (uint16_t)(us + 0.5));
}

void report(Print& out) {
  out.print("P");
  for (int i = 0; i < NCH; i++) {
    out.print(" ");
    if (active[i]) out.print(cur[i], 1); else out.print("-1");
  }
  out.println();
}

String i2cSeen = "";                // what answered on the I2C wires (for the hello line)
int sdaUsed = SDA_PIN, sclUsed = SCL_PIN;

// Look for the PCA9685. Tries the pins both ways round (in case SDA/SCL are swapped) and any address.
bool findPCA() {
  // Both wires must sit HIGH when idle (the PCA9685 board has pull-ups). If they read LOW, the
  // driver has no power or a wire is off: skip the scan instead of hanging on a dead bus.
  pinMode(SDA_PIN, INPUT_PULLUP);
  pinMode(SCL_PIN, INPUT_PULLUP);
  delay(5);
  if (digitalRead(SDA_PIN) == LOW || digitalRead(SCL_PIN) == LOW) {
    i2cSeen = (digitalRead(SDA_PIN) == LOW) ? " SDA wire stuck LOW" : " SCL wire stuck LOW";
    Wire.begin(SDA_PIN, SCL_PIN);
    Wire.setTimeOut(20);
    return false;
  }
  int pins[2][2] = {{SDA_PIN, SCL_PIN}, {SCL_PIN, SDA_PIN}};
  for (int k = 0; k < 2; k++) {
    if (k == 1) Wire.end();
    Wire.begin(pins[k][0], pins[k][1]);
    Wire.setClock(100000);
    Wire.setTimeOut(20);              // never wait long for a missing device
    i2cSeen = "";
    int pcaAddr = -1;
    for (int a = 1; a < 127; a++) {
      Wire.beginTransmission(a);
      if (Wire.endTransmission() == 0) {
        char buf[8];
        snprintf(buf, sizeof(buf), " 0x%02X", a);
        i2cSeen += buf;
        if (pcaAddr < 0 && a >= 0x40 && a <= 0x7F && a != 0x70) pcaAddr = a;   // 0x70 = PCA "all call"
      }
    }
    if (pcaAddr >= 0) {
      sdaUsed = pins[k][0];
      sclUsed = pins[k][1];
      pwm = Adafruit_PWMServoDriver(pcaAddr, Wire);
      return true;
    }
  }
  Wire.end();
  Wire.begin(SDA_PIN, SCL_PIN);
  return false;
}

void hello(Print& out) {
  out.print("HALO OK v4 (PCA9685 ");
  if (pcaFound) {
    out.print("found");
    if (sdaUsed != SDA_PIN) out.print(", SDA/SCL wires are swapped but it works");
  } else {
    out.print("NOT FOUND - check SDA GPIO32, SCL GPIO33, VCC 3V3, GND; I2C sees:");
    out.print(i2cSeen.length() ? i2cSeen : String(" nothing"));
  }
  out.print(") wifi ");
  out.print(apSsid);
  out.print(" ");
  out.print(WiFi.softAPIP());
  if (WiFi.status() == WL_CONNECTED) { out.print(" home "); out.print(WiFi.localIP()); }
  out.println();
}

// every reply goes back to whoever sent the command (USB or Wi-Fi)
void handle(String s, Print& out) {
  s.trim();
  if (s.length() == 0) return;
  char c = toupper(s.charAt(0));
  const char* p = s.c_str() + 1;

  if (c == 'T') {
    float v[NCH + 1];
    int n = 0;
    char* end;
    while (n < NCH + 1) {
      float x = strtof(p, &end);
      if (end == p) break;
      v[n++] = x;
      p = end;
    }
    if (n < 2) { out.println("ERR T"); return; }
    unsigned long ms = (unsigned long)max(0.0f, v[0]);
    for (int i = 0; i < n - 1 && i < NCH; i++) {
      float a = v[i + 1];
      if (a < 0) continue;
      a = clampf(a, 0, 180);
      if (!active[i] || ms == 0) {          // first command for a channel: go there directly
        active[i] = true;
        cur[i] = fromA[i] = toA[i] = a;
        moving[i] = false;
        writeAngle(i, a);
      } else {
        fromA[i] = cur[i];
        toA[i] = a;
        t0[i] = millis();
        dur[i] = ms;
        moving[i] = true;
      }
    }
    out.println("OK");
  } else if (c == 'L') {
    int d = constrain(atoi(p), 0, 255);
    ledcWrite(LIGHT_PIN, d);
    out.println("OK");
  } else if (c == 'C') {
    int a = 0, b = 0;
    if (sscanf(p, "%d %d", &a, &b) == 2 && a >= 300 && b <= 2800 && a < b) { pulseMin = a; pulseMax = b; out.println("OK"); }
    else out.println("ERR C");
  } else if (c == 'X') {
    for (int i = 0; i < NCH; i++) { pwm.setPWM(i, 0, 4096); moving[i] = false; active[i] = false; }
    out.println("OK");
  } else if (c == 'R') {
    report(out);
  } else if (c == '?') {
    hello(out);
  } else if (c == 'W') {                          // W 192.168.4.2 {"method":"setPilot",...}
    String rest = s.substring(1);
    rest.trim();
    int sp = rest.indexOf(' ');
    IPAddress ip;
    if (sp < 0 || !ip.fromString(rest.substring(0, sp))) { out.println("ERR W"); return; }
    String msg = rest.substring(sp + 1);
    for (int k = 0; k < 2; k++) {                // UDP can drop a packet, so send twice
      udp.beginPacket(ip, WIZ_PORT);
      udp.print(msg);
      udp.endPacket();
    }
    out.println("OK");
  } else if (c == 'F') {                          // find bulbs on our own Wi-Fi
    IPAddress bc = WiFi.softAPIP();
    bc[3] = 255;
    while (udp.parsePacket() > 0) { while (udp.available()) udp.read(); }   // drop old replies
    IPAddress seen[10];
    int nSeen = 0;
    unsigned long start = millis();
    unsigned long lastSend = 0;
    while (millis() - start < 1800) {
      if (millis() - lastSend > 500) {
        udp.beginPacket(bc, WIZ_PORT);
        udp.print("{\"method\":\"getPilot\",\"params\":{}}");
        udp.endPacket();
        lastSend = millis();
      }
      if (udp.parsePacket() > 0) {
        IPAddress from = udp.remoteIP();
        while (udp.available()) udp.read();
        bool dup = false;
        for (int k = 0; k < nSeen; k++) if (seen[k] == from) dup = true;
        if (!dup && nSeen < 10) { seen[nSeen++] = from; out.print("WIZ "); out.println(from); }
      }
      delay(5);
    }
    out.print("OK found ");
    out.println(nSeen);
  } else if (c == 'N') {                          // N name|password
    String rest = s.substring(1);
    rest.trim();
    int bar = rest.indexOf('|');
    String ns = bar < 0 ? rest : rest.substring(0, bar);
    String np = bar < 0 ? "" : rest.substring(bar + 1);
    if (ns.length() == 0 || ns.length() > 32 || (np.length() > 0 && np.length() < 8)) { out.println("ERR N (name 1-32 chars, password 8+ chars or empty)"); return; }
    apSsid = ns;
    apPass = np;
    prefs.putString("ssid", apSsid);
    prefs.putString("pass", apPass);
    out.println("OK Wi-Fi is now " + apSsid);
    WiFi.softAP(apSsid.c_str(), apPass.length() ? apPass.c_str() : NULL);
  } else {
    out.println("ERR ?");
  }
}

void say(const char* s) {
  Serial.println(s);
#ifdef UART_TOO
  Serial0.println(s);
#endif
}

void helloAll() {
  hello(Serial);
#ifdef UART_TOO
  hello(Serial0);
#endif
}

void setup() {
  Serial.begin(115200);
#ifdef UART_TOO
  Serial0.begin(115200);
#endif
#if ARDUINO_USB_MODE && ARDUINO_USB_CDC_ON_BOOT
  Serial.setTxTimeoutMs(0);           // ESP32-S3 USB port: never block when no one is listening
#endif
  unsigned long w = millis();
  while (!Serial && millis() - w < 2500) delay(10);   // S3 USB port: give the Mac time to reconnect
  delay(300);
  say("HALO booting...");
  say("  looking for the PCA9685...");
  pcaFound = findPCA();
  say(pcaFound ? "  PCA9685 found" : "  PCA9685 NOT found");
  pwm.begin();
  pwm.setOscillatorFrequency(27000000);
  pwm.setPWMFreq(50);
  goodPrescale = pcaFound ? pwm.readPrescale() : 0;
  ledcAttach(LIGHT_PIN, 5000, 8);   // ESP32 Arduino core 3.x / 4.x
  ledcWrite(LIGHT_PIN, 0);
  for (int i = 0; i < NCH; i++) { active[i] = false; moving[i] = false; }

  // Wi-Fi: own network always, home network too if set
  prefs.begin("halo", false);
  apSsid = prefs.getString("ssid", apSsid);
  apPass = prefs.getString("pass", apPass);
  if (!USE_WIFI) {
    WiFi.mode(WIFI_OFF);
    helloAll();
    return;
  }
  delay(200);                         // let the power settle before the radio starts
  say("  starting Wi-Fi...");
  WiFi.mode(strlen(HOME_SSID) ? WIFI_AP_STA : WIFI_AP);
  WiFi.setTxPower(WIFI_POWER_8_5dBm); // lower radio power = smaller current spike (plenty for one room)
  WiFi.softAP(apSsid.c_str(), apPass.length() ? apPass.c_str() : NULL);
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
  if (strlen(HOME_SSID)) {
    WiFi.begin(HOME_SSID, HOME_PASS);
    unsigned long t = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t < 8000) delay(200);
  }
  WiFi.setSleep(false);              // no power-save: servo commands arrive without lag
  server.begin();
  server.setNoDelay(true);
  udp.begin(38900);                  // WiZ bulbs answer to this port
  helloAll();
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') { handle(line, Serial); line = ""; }
    else if (ch != '\r' && line.length() < 240) line += ch;
  }
#ifdef UART_TOO
  while (Serial0.available()) {
    char ch = Serial0.read();
    if (ch == '\n') { handle(line0, Serial0); line0 = ""; }
    else if (ch != '\r' && line0.length() < 240) line0 += ch;
  }
#endif

  // Wi-Fi: one laptop at a time; a new connection replaces the old one
  if (USE_WIFI && server.hasClient()) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
    WiFiClient c = server.accept();
#else
    WiFiClient c = server.available();
#endif
    if (client && client.connected()) client.stop();
    client = c;
    client.setNoDelay(true);
    netLine = "";
  }
  while (client && client.connected() && client.available()) {
    char ch = client.read();
    if (ch == '\n') { handle(netLine, client); netLine = ""; }
    else if (ch != '\r' && netLine.length() < 240) netLine += ch;
  }
  unsigned long now = millis();

  // The PCA9685 forgets everything (and the servos go limp) if its power dips for a moment, while
  // the ESP32 keeps running. Check twice a second; if it reset, set it up again and put every servo back.
  if (pcaFound && now - lastCheck >= 500) {
    lastCheck = now;
    uint8_t pre = pwm.readPrescale();
    if (pre != goodPrescale) {
      pwm.begin();
      pwm.setOscillatorFrequency(27000000);
      pwm.setPWMFreq(50);
      for (int i = 0; i < NCH; i++) if (active[i]) writeAngle(i, cur[i]);
      pcaResets++;
      String msg = "! PCA9685 lost power and reset (" + String(pcaResets) + "x) - servos restored. "
                   "Check the servo supply: buck big enough, capacitor on V+, GNDs joined.";
      Serial.println(msg);
#ifdef UART_TOO
      Serial0.println(msg);
#endif
      if (client && client.connected()) client.println(msg);
    }
  }

  if (now - lastTick >= 10) {
    lastTick = now;
    for (int i = 0; i < NCH; i++) {
      if (!moving[i]) continue;
      float p = dur[i] ? (float)(now - t0[i]) / dur[i] : 1.0;
      if (p >= 1.0) { p = 1.0; moving[i] = false; }
      float k = 0.5 - 0.5 * cos(PI * p);
      cur[i] = fromA[i] + (toA[i] - fromA[i]) * k;
      writeAngle(i, cur[i]);
    }
  }
}
