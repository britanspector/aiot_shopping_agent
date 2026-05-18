#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <HTTPClient.h>

#define SS_PIN 5
// Must match diagram.json wiring: rfid1:RST -> esp:27
#define RST_PIN 27
#define UNDO_BTN 13
#define CHECKOUT_BTN 12

const char* ssid = "Wokwi-GUEST";
const char* password = "";

MFRC522 rfid(SS_PIN, RST_PIN);
// Two LCDs on the same I2C bus:
// - Summary screen at default 0x27
// - Reply screen at 0x26 (set in diagram.json via i2cAddress)
LiquidCrystal_I2C lcdSummary(0x27, 20, 4);
LiquidCrystal_I2C lcdReply(0x26, 20, 4);

// Backend settings (FastAPI runs on your PC)
// In Wokwi, use host.wokwi.internal to access your local machine.
static const char* API_BASE = "http://host.wokwi.internal:8000";
//static const char* API_BASE = "http://frame-reformer-dizzy.ngrok-free.dev";
static const char* CUSTOMER_ID = "customer_001";
//WiFiClient normalClient;

// 按钮防抖
unsigned long lastUndoPress = 0;
unsigned long lastCheckoutPress = 0;

// Demo hooks (no typing): double-click buttons trigger agent features
unsigned long lastUndoClickTime = 0;
unsigned long lastCheckoutClickTime = 0;
String currentZone = "A";      // demo: assume user starts at zone A
String lastAddedItemName = ""; // best-effort from last RFID response

// Web-triggered agent reply polling
int lastReplyId = 0;
unsigned long lastReplyPollMs = 0;
const unsigned long REPLY_POLL_INTERVAL_MS = 800;

// 最近一次刷卡时间，防止重复刷
unsigned long lastScanTime = 0;
String lastScannedUID = "";

// Serial chat input buffer (natural language -> /agent_chat)
String chatLineBuffer = "";

// ====== 获取UID ======
String getUID() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
    if (i != rfid.uid.size - 1) uid += " ";
  }
  uid.toUpperCase();
  return uid;
}

String httpGet(const String &path) {
  HTTPClient http;
  String url = String(API_BASE) + path;
  //http.begin(normalClient, url);
  http.begin(url);
  http.addHeader("ngrok-skip-browser-warning", "true");
  int code = http.GET();
  String body = http.getString();
  Serial.print("GET ");
  Serial.print(url);
  Serial.print(" -> ");
  Serial.println(code);
  http.end();
  return body;
}

String httpPostJson(const String &path, const String &jsonBody) {
  HTTPClient http;
  String url = String(API_BASE) + path;
  //http.begin(normalClient, url);
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("ngrok-skip-browser-warning", "true");
  int code = http.POST((uint8_t*)jsonBody.c_str(), jsonBody.length());
  String body = http.getString();
  Serial.print("POST ");
  Serial.print(url);
  Serial.print(" -> ");
  Serial.println(code);
  http.end();
  return body;
}

// Very small JSON helper (demo-grade): extract a string value by key.
String jsonGetString(const String &json, const String &key) {
  String pattern = "\"" + key + "\":";
  int idx = json.indexOf(pattern);
  if (idx < 0) return "";
  idx = json.indexOf("\"", idx + pattern.length());
  if (idx < 0) return "";
  int end = json.indexOf("\"", idx + 1);
  if (end < 0) return "";
  return json.substring(idx + 1, end);
}

String jsonEscapeString(const String &s) {
  // Minimal JSON string escape for demo input.
  String out = "";
  out.reserve(s.length() + 8);
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == '\\') out += "\\\\";
    else if (c == '\"') out += "\\\"";
    else if (c == '\n') out += "\\n";
    else if (c == '\r') out += "\\r";
    else if (c == '\t') out += "\\t";
    else out += c;
  }
  return out;
}

// Extract an integer value by key (works for simple JSON like: "cart_size": 2)
int jsonGetInt(const String &json, const String &key, int fallback = 0) {
  String pattern = "\"" + key + "\":";
  int idx = json.indexOf(pattern);
  if (idx < 0) return fallback;
  idx += pattern.length();
  while (idx < (int)json.length() && (json[idx] == ' ')) idx++;
  int end = idx;
  while (end < (int)json.length() && (isDigit(json[end]) || json[end] == '-')) end++;
  if (end <= idx) return fallback;
  return json.substring(idx, end).toInt();
}

void lcdStatusSummary(const String &line1, const String &line2) {
  lcdSummary.clear();
  lcdSummary.setCursor(0, 0);
  lcdSummary.print(line1);
  lcdSummary.setCursor(0, 1);
  lcdSummary.print(line2);
}

void lcdReplyWrapped(const String &text) {
  // Display up to 4 lines on a 20x4 LCD.
  lcdReply.clear();
  for (int row = 0; row < 4; row++) {
    int start = row * 20;
    if (start >= (int)text.length()) break;
    String line = text.substring(start, min(start + 20, (int)text.length()));
    lcdReply.setCursor(0, row);
    lcdReply.print(line);
  }
}

void showBackendCartSummary() {
  String body = httpGet(String("/cart/current?customer_id=") + CUSTOMER_ID);
  int totalItems = jsonGetInt(body, "total_items", 0);
  // total_price is float, so just display a substring around it (demo-grade)
  String totalPrice = "";
  int pidx = body.indexOf("\"total_price\":");
  if (pidx >= 0) {
    int start = pidx + String("\"total_price\":").length();
    while (start < (int)body.length() && (body[start] == ' ')) start++;
    int end = start;
    while (end < (int)body.length() && (isDigit(body[end]) || body[end] == '.')) end++;
    totalPrice = body.substring(start, end);
  }
  lcdStatusSummary("Items:" + String(totalItems), "Total:$" + totalPrice);
}

void pollLatestReply() {
  unsigned long now = millis();
  if (now - lastReplyPollMs < REPLY_POLL_INTERVAL_MS) return;
  lastReplyPollMs = now;

  String path = String("/agent/latest_reply?customer_id=") + CUSTOMER_ID + "&since_id=" +
                String(lastReplyId);
  String body = httpGet(path);
  // If has_new:true, show reply
  if (body.indexOf("\"has_new\": true") < 0 && body.indexOf("\"has_new\":true") < 0) {
    return;
  }
  int rid = jsonGetInt(body, "reply_id", lastReplyId);
  String reply = jsonGetString(body, "reply");
  if (rid <= lastReplyId || reply.length() == 0) return;
  lastReplyId = rid;

  // Reply screen is separate now; keep it visible until next reply arrives.
  lcdReplyWrapped(reply);
}

void handleChatLine(const String &line) {
  String msg = line;
  msg.trim();
  if (msg.length() == 0) return;

  Serial.print("Chat> ");
  Serial.println(msg);

  lcdReplyWrapped("Agent thinking...");
  String body = httpPostJson(
      "/agent_chat",
      String("{\"customer_id\":\"") + CUSTOMER_ID + String("\",\"message\":\"") +
          jsonEscapeString(msg) + "\"}");

  Serial.println("Agent response JSON:");
  Serial.println(body);

  String reply = jsonGetString(body, "reply");
  if (reply.length() == 0) {
    // Fallback display if parsing fails
    lcdReplyWrapped("No reply. Check serial.");
    delay(1200);
    return;
  }

  lcdReplyWrapped(reply);
}

void runAgentMessage(const String &msg) {
  if (msg.length() == 0) return;
  lcdReplyWrapped("Agent thinking...");
  String body = httpPostJson(
      "/agent_chat",
      String("{\"customer_id\":\"") + CUSTOMER_ID + String("\",\"message\":\"") +
          jsonEscapeString(msg) + "\"}");
  String reply = jsonGetString(body, "reply");
  if (reply.length() == 0) reply = "No reply. Check serial.";
  lcdReplyWrapped(reply);
}

// ====== 撤销 ======
void undoItem() {
  String body = httpPostJson("/cart/remove_last",
                             String("{\"customer_id\":\"") + CUSTOMER_ID + "\"}");
  String removedName = jsonGetString(body, "name");
  if (removedName.length() == 0 && body.indexOf("\"error\"") >= 0) {
    lcdStatusSummary("Undo failed", "Cart is empty");
    delay(1000);
    showBackendCartSummary();
    return;
  }
  lcdStatusSummary("Removed:", removedName);
  delay(900);
  showBackendCartSummary();
}

// ====== 结算 ======
void checkout() {
  lcdStatusSummary("Checkout...", "Please wait");
  String body = httpPostJson("/cart/checkout",
                             String("{\"customer_id\":\"") + CUSTOMER_ID + "\"}");
  // Try to extract total_price from record
  String paid = "";
  int pidx = body.indexOf("\"total_price\":");
  if (pidx >= 0) {
    int start = pidx + String("\"total_price\":").length();
    while (start < (int)body.length() && (body[start] == ' ')) start++;
    int end = start;
    while (end < (int)body.length() && (isDigit(body[end]) || body[end] == '.')) end++;
    paid = body.substring(start, end);
  }
  lcdStatusSummary("Paid:$" + paid, "Thank you!");
  delay(1500);
  showBackendCartSummary();
}

void setup() {
  Serial.begin(115200);

  pinMode(UNDO_BTN, INPUT_PULLUP);
  pinMode(CHECKOUT_BTN, INPUT_PULLUP);

  // Use channel 6 to skip WiFi scan (faster in Wokwi)
  WiFi.begin(ssid, password, 6);
  Serial.print("Connecting WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected");

  SPI.begin(18, 19, 23, 5);
  rfid.PCD_Init();

  lcdSummary.init();
  lcdSummary.backlight();
  lcdReply.init();
  lcdReply.backlight();

  lcdReplyWrapped("Welcome! Smart Cart");
  delay(900);
  lcdReplyWrapped("Reply screen ready.");

  // Quick backend connectivity test
  String products = httpGet("/products");
  if (products.length() > 0) {
    Serial.println("Backend /products OK");
    lcdReplyWrapped("Backend OK");
  } else {
    Serial.println("Backend /products FAILED");
    lcdReplyWrapped("Backend FAILED");
  }
  delay(600);
  showBackendCartSummary();
}

void loop() {
  unsigned long now = millis();

  // Web-triggered reply pop-up (polling)
  pollLatestReply();

  // Serial natural language input (press Enter to send)
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      String line = chatLineBuffer;
      chatLineBuffer = "";
      handleChatLine(line);
    } else {
      // Avoid unbounded growth
      if (chatLineBuffer.length() < 200) chatLineBuffer += c;
    }
  }

  if (digitalRead(UNDO_BTN) == LOW && now - lastUndoPress > 300) {
    lastUndoPress = now;
    // Double-click within 600ms triggers recommendation demo
    if (now - lastUndoClickTime < 600) {
      lastUndoClickTime = 0;
      runAgentMessage("Can you recommend a snack under $5?");
    } else {
      lastUndoClickTime = now;
      undoItem();
    }
  }

  if (digitalRead(CHECKOUT_BTN) == LOW && now - lastCheckoutPress > 300) {
    lastCheckoutPress = now;
    // Double-click within 600ms triggers path planning demo
    if (now - lastCheckoutClickTime < 600) {
      lastCheckoutClickTime = 0;
      if (lastAddedItemName.length() == 0) {
        runAgentMessage("I am in zone A. How do I get to shampoo?");
      } else {
        runAgentMessage(String("I am in zone ") + currentZone + ". How do I get to " +
                        lastAddedItemName + "?");
      }
    } else {
      lastCheckoutClickTime = now;
      checkout();
    }
  }

  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = getUID();

  if (uid == lastScannedUID && now - lastScanTime < 1500) {
    rfid.PICC_HaltA();
    return;
  }

  lastScannedUID = uid;
  lastScanTime = now;

  Serial.print("UID: ");
  Serial.println(uid);

  lcdStatusSummary("Scanning UID", uid);
  String body = httpPostJson("/cart/scan_rfid",
                             String("{\"customer_id\":\"") + CUSTOMER_ID +
                                 String("\",\"uid\":\"") + uid + "\"}");
  // Phase2 response has picked_item_name and nested add_result/cart_snapshot
  String pickedName = jsonGetString(body, "picked_item_name");
  if (pickedName.length() > 0) {
    lastAddedItemName = pickedName;
  }
  int totalItems = jsonGetInt(body, "total_items", -1);
  // total_price is float; reuse substring extraction
  String totalPrice = "";
  int pidx = body.indexOf("\"total_price\":");
  if (pidx >= 0) {
    int start = pidx + String("\"total_price\":").length();
    while (start < (int)body.length() && (body[start] == ' ')) start++;
    int end = start;
    while (end < (int)body.length() && (isDigit(body[end]) || body[end] == '.')) end++;
    totalPrice = body.substring(start, end);
  }
  if (body.indexOf("\"error\"") >= 0) {
    lcdStatusSummary("Add failed", "Check backend");
    delay(1000);
    showBackendCartSummary();
  } else if (body.indexOf("\"detail\"") >= 0 && pickedName.length() == 0) {
    // HTTPException from backend includes "detail"
    lcdStatusSummary("Unknown UID", "Not mapped");
    delay(1000);
    showBackendCartSummary();
  } else {
    if (pickedName.length() == 0) pickedName = "OK";
    lcdStatusSummary("Picked:" + pickedName, "Items:" + String(totalItems));
    delay(900);
    lcdStatusSummary("Total:$" + totalPrice, "");
    delay(900);
    showBackendCartSummary();
  }

  rfid.PICC_HaltA();
}