#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <PubSubClient.h>

#define SS_PIN 5
#define RST_PIN 4
#define UNDO_BTN 13
#define CHECKOUT_BTN 12

const char* ssid = "Wokwi-GUEST";
const char* password = "";
const char* mqtt_server = "thingsboard.cloud";
const char* accessToken = "Rdt5zZakxWx8WICZxC8S";

WiFiClient espClient;
PubSubClient client(espClient);

MFRC522 rfid(SS_PIN, RST_PIN);
LiquidCrystal_I2C lcd(0x27, 20, 4);

// 购物车统计
int totalPrice = 0;
int itemCount = 0;
int vegCount = 0;
int bevCount = 0;
int snackCount = 0;
int dailyCount = 0;

// 最近3个商品
String recentItems[3] = {"", "", ""};
int recentSize = 0;

// 上一次操作
String lastItem = "";
String lastCategory = "";
int lastPrice = 0;

// 客户ID
int customerID = 1;

// 按钮防抖
unsigned long lastUndoPress = 0;
unsigned long lastCheckoutPress = 0;

// 最近一次刷卡时间，防止重复刷
unsigned long lastScanTime = 0;
String lastScannedUID = "";

// ====== MQTT回调：预留推荐接口 ======
void callback(char* topic, byte* payload, unsigned int length) {
  String msg = "";
  for (unsigned int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }

  Serial.print("Received recommendation: ");
  Serial.println(msg);

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Recommend:");
  lcd.setCursor(0, 1);
  lcd.print(msg);
  delay(1500);
}

// ====== MQTT重连 ======
void reconnect() {
  while (!client.connected()) {
    Serial.print("Connecting MQTT...");
    if (client.connect("ESP32", accessToken, NULL)) {
      Serial.println("connected");
      client.subscribe("v1/devices/me/rpc/request/+");
    } else {
      Serial.print("failed, rc=");
      Serial.println(client.state());
      delay(2000);
    }
  }
}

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

// ====== 固定价格 + 随机商品 ======
String getRandomItem(String category, int &price) {
  if (category == "Vegetables") {
    String items[] = {"Tomato", "Potato", "Carrot"};
    int prices[] = {5, 4, 6};
    int i = random(0, 3);
    price = prices[i];
    return items[i];
  }

  if (category == "Beverage") {
    String items[] = {"Cola", "Juice", "Water"};
    int prices[] = {6, 7, 3};
    int i = random(0, 3);
    price = prices[i];
    return items[i];
  }

  if (category == "Snacks") {
    String items[] = {"Chips", "Cookies", "Candy"};
    int prices[] = {8, 9, 5};
    int i = random(0, 3);
    price = prices[i];
    return items[i];
  }

  if (category == "Daily") {
    String items[] = {"Soap", "Tissue", "Shampoo"};
    int prices[] = {10, 6, 12};
    int i = random(0, 3);
    price = prices[i];
    return items[i];
  }

  price = 0;
  return "Unknown";
}

// ====== 最近3个商品队列 ======
void updateRecent(String item) {
  if (recentSize < 3) {
    recentItems[recentSize] = item;
    recentSize++;
  } else {
    recentItems[0] = recentItems[1];
    recentItems[1] = recentItems[2];
    recentItems[2] = item;
  }
}

void removeRecent() {
  if (recentSize <= 0) return;

  recentItems[recentSize - 1] = "";
  recentSize--;
}

// ====== 显示购物车摘要 ======
void showCartSummary() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Items:");
  lcd.print(itemCount);

  lcd.setCursor(0, 1);
  lcd.print("Total:$");
  lcd.print(totalPrice);
}

// ====== 实时上传 ======
void sendRealtimeData(String item, String category) {
  String payload = "{";
  payload += "\"customer\":" + String(customerID) + ",";
  payload += "\"item\":\"" + item + "\",";
  payload += "\"category\":\"" + category + "\",";
  payload += "\"total\":" + String(totalPrice) + ",";
  payload += "\"count\":" + String(itemCount) + ",";
  payload += "\"veg\":" + String(vegCount) + ",";
  payload += "\"bev\":" + String(bevCount) + ",";
  payload += "\"snacks\":" + String(snackCount) + ",";
  payload += "\"daily\":" + String(dailyCount) + ",";
  payload += "\"r1\":\"" + recentItems[0] + "\",";
  payload += "\"r2\":\"" + recentItems[1] + "\",";
  payload += "\"r3\":\"" + recentItems[2] + "\"";
  payload += "}";

  client.publish("v1/devices/me/telemetry", payload.c_str());
  Serial.println(payload);
}

// ====== 结算上传 ======
void sendCheckoutData() {
  String payload = "{";
  payload += "\"customer\":" + String(customerID) + ",";
  payload += "\"checkout_total\":" + String(totalPrice) + ",";
  payload += "\"checkout_count\":" + String(itemCount) + ",";
  payload += "\"checkout_veg\":" + String(vegCount) + ",";
  payload += "\"checkout_bev\":" + String(bevCount) + ",";
  payload += "\"checkout_snacks\":" + String(snackCount) + ",";
  payload += "\"checkout_daily\":" + String(dailyCount);
  payload += "}";

  client.publish("v1/devices/me/telemetry", payload.c_str());
  Serial.print("Checkout sent: ");
  Serial.println(payload);
}

// ====== 添加商品 ======
void addItem(String category) {
  int price = 0;
  String item = getRandomItem(category, price);

  totalPrice += price;
  itemCount++;

  lastItem = item;
  lastCategory = category;
  lastPrice = price;

  if (category == "Vegetables") vegCount++;
  else if (category == "Beverage") bevCount++;
  else if (category == "Snacks") snackCount++;
  else if (category == "Daily") dailyCount++;

  updateRecent(item);
  sendRealtimeData(item, category);

  Serial.print("Added: ");
  Serial.print(item);
  Serial.print("  Price: ");
  Serial.println(price);

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(item);
  lcd.setCursor(0, 1);
  lcd.print("$");
  lcd.print(price);

  delay(1000);
  showCartSummary();
}

// ====== 撤销 ======
void undoItem() {
  if (lastPrice == 0 || itemCount <= 0) {
    lcd.clear();
    lcd.print("Nothing to undo");
    delay(800);
    showCartSummary();
    return;
  }

  totalPrice -= lastPrice;
  itemCount--;

  if (lastCategory == "Vegetables" && vegCount > 0) vegCount--;
  else if (lastCategory == "Beverage" && bevCount > 0) bevCount--;
  else if (lastCategory == "Snacks" && snackCount > 0) snackCount--;
  else if (lastCategory == "Daily" && dailyCount > 0) dailyCount--;

  removeRecent();

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Removed:");
  lcd.setCursor(0, 1);
  lcd.print(lastItem);

  Serial.print("Undo: ");
  Serial.println(lastItem);

  lastItem = "";
  lastCategory = "";
  lastPrice = 0;

  sendRealtimeData("UNDO", "none");

  delay(1000);
  showCartSummary();
}

// ====== 结算 ======
void checkout() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Checkout...");
  lcd.setCursor(0, 1);
  lcd.print("Paid:$");
  lcd.print(totalPrice);

  sendCheckoutData();

  delay(1500);

  totalPrice = 0;
  itemCount = 0;
  vegCount = 0;
  bevCount = 0;
  snackCount = 0;
  dailyCount = 0;

  recentItems[0] = "";
  recentItems[1] = "";
  recentItems[2] = "";
  recentSize = 0;

  lastItem = "";
  lastCategory = "";
  lastPrice = 0;

  customerID++;

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("New Customer");
  lcd.setCursor(0, 1);
  lcd.print("Scan Card...");
  delay(1000);
}

void setup() {
  Serial.begin(115200);

  pinMode(UNDO_BTN, INPUT_PULLUP);
  pinMode(CHECKOUT_BTN, INPUT_PULLUP);

  WiFi.begin(ssid, password);
  Serial.print("Connecting WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected");

  client.setServer(mqtt_server, 1883);
  client.setCallback(callback);

  SPI.begin(18, 19, 23, 5);
  rfid.PCD_Init();

  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Smart Cart Ready");
  lcd.setCursor(0, 1);
  lcd.print("Scan Card...");

  randomSeed(millis());
}

void loop() {
  if (!client.connected()) reconnect();
  client.loop();

  unsigned long now = millis();

  if (digitalRead(UNDO_BTN) == LOW && now - lastUndoPress > 300) {
    lastUndoPress = now;
    undoItem();
  }

  if (digitalRead(CHECKOUT_BTN) == LOW && now - lastCheckoutPress > 300) {
    lastCheckoutPress = now;
    checkout();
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

  if (uid == "11 22 33 44") {
    addItem("Vegetables");
  } else if (uid == "55 66 77 88") {
    addItem("Beverage");
  } else if (uid == "C0 FF EE 99") {
    addItem("Snacks");
  } else if (uid == "AA BB CC DD") {
    addItem("Daily");
  } else {
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Unknown Item");
    lcd.setCursor(0, 1);
    lcd.print(uid);
    delay(1000);
    showCartSummary();
  }

  rfid.PICC_HaltA();
}