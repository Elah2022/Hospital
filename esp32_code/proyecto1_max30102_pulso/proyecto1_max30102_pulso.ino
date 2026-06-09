/*
 * ═══════════════════════════════════════════════════════════════════
 *  PROYECTO 1: ESP32 + MAX30102 - Monitor de Pulso y SpO2
 *  Sistema de Monitoreo de Signos Vitales para Hospital
 * ═══════════════════════════════════════════════════════════════════
 *
 *  CONEXIONES:
 *  MAX30102    →   ESP32
 *  VIN        →   3.3V (3V3)
 *  GND        →   GND
 *  SDA        →   GPIO 21
 *  SCL        →   GPIO 22
 *  INT        →   GPIO 19 (opcional)
 *
 *  BIBLIOTECAS REQUERIDAS:
 *  - MAX30105 by SparkFun
 *  - WiFi (incluida con ESP32)
 *  - HTTPClient (incluida con ESP32)
 *  - ArduinoJson by Benoit Blanchon
 *
 * ═══════════════════════════════════════════════════════════════════
 */

#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "MAX30105.h"
#include "heartRate.h"

// ═══════════════════════════════════════════════════════════════════
// CONFIGURACION - MODIFICAR ESTOS VALORES
// ═══════════════════════════════════════════════════════════════════

// WiFi
const char* WIFI_SSID = "FAMILIA_HURTADO";
const char* WIFI_PASSWORD = "Bellamaca2003";

// Servidor Django
const char* SERVER_URL = "http://192.168.20.20:8000/api/records/iot/reading/";

// ID del dispositivo - IMPORTANTE: debe existir en Django
const char* DEVICE_ID = "ESP32_MAX30102_001";

// Intervalo de envio de datos (en milisegundos)
const unsigned long SEND_INTERVAL = 5000;  // 5 segundos

// ═══════════════════════════════════════════════════════════════════
// VARIABLES GLOBALES
// ═══════════════════════════════════════════════════════════════════

MAX30105 particleSensor;

// Variables para calculo de BPM
const byte RATE_SIZE = 4;
byte rates[RATE_SIZE];
byte rateSpot = 0;
long lastBeat = 0;

float beatsPerMinute = 0;
int beatAvg = 0;

// Variables para SpO2
long irValue = 0;
int spo2 = 0;

// Control de tiempo
unsigned long lastSendTime = 0;
bool fingerDetected = false;

// LED de estado
const int LED_STATUS = 2;  // LED integrado del ESP32

// ═══════════════════════════════════════════════════════════════════
// FUNCIONES DE CONEXION
// ═══════════════════════════════════════════════════════════════════

void connectWiFi() {
  Serial.println("\n═══════════════════════════════════════");
  Serial.println("  Conectando a WiFi...");
  Serial.println("═══════════════════════════════════════");

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    digitalWrite(LED_STATUS, !digitalRead(LED_STATUS));
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✓ WiFi conectado!");
    Serial.print("  IP: ");
    Serial.println(WiFi.localIP());
    digitalWrite(LED_STATUS, HIGH);
  } else {
    Serial.println("\n✗ Error: No se pudo conectar a WiFi");
    digitalWrite(LED_STATUS, LOW);
  }
}

void initSensor() {
  Serial.println("\n═══════════════════════════════════════");
  Serial.println("  Inicializando sensor MAX30102...");
  Serial.println("═══════════════════════════════════════");

  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    Serial.println("✗ ERROR: Sensor MAX30102 no encontrado!");
    Serial.println("  Verifica las conexiones:");
    Serial.println("  - VIN → 3.3V");
    Serial.println("  - GND → GND");
    Serial.println("  - SDA → GPIO 21");
    Serial.println("  - SCL → GPIO 22");
    while (1) {
      digitalWrite(LED_STATUS, !digitalRead(LED_STATUS));
      delay(200);
    }
  }

  Serial.println("✓ Sensor MAX30102 detectado!");

  // Configuracion del sensor
  particleSensor.setup();
  particleSensor.setPulseAmplitudeRed(0x0A);    // Luz roja para BPM
  particleSensor.setPulseAmplitudeGreen(0);     // Apagar luz verde
  particleSensor.setPulseAmplitudeIR(0x1F);     // Luz IR para SpO2

  Serial.println("✓ Sensor configurado correctamente");
}

// ═══════════════════════════════════════════════════════════════════
// FUNCION DE LECTURA DEL SENSOR
// ═══════════════════════════════════════════════════════════════════

void readSensor() {
  irValue = particleSensor.getIR();

  // Detectar si hay un dedo en el sensor
  if (irValue > 50000) {
    fingerDetected = true;

    // Detectar latido
    if (checkForBeat(irValue)) {
      long delta = millis() - lastBeat;
      lastBeat = millis();

      beatsPerMinute = 60 / (delta / 1000.0);

      // Filtrar valores invalidos
      if (beatsPerMinute > 20 && beatsPerMinute < 255) {
        rates[rateSpot++] = (byte)beatsPerMinute;
        rateSpot %= RATE_SIZE;

        // Calcular promedio
        beatAvg = 0;
        for (byte x = 0; x < RATE_SIZE; x++) {
          beatAvg += rates[x];
        }
        beatAvg /= RATE_SIZE;
      }
    }

    // Calcular SpO2 (aproximacion simplificada)
    // En un proyecto real, usa el algoritmo de SparkFun
    long redValue = particleSensor.getRed();
    if (redValue > 0 && irValue > 0) {
      float ratio = (float)redValue / (float)irValue;
      // Formula aproximada para SpO2
      spo2 = constrain(110 - 25 * ratio, 80, 100);
    }

  } else {
    fingerDetected = false;
    beatAvg = 0;
    spo2 = 0;
  }
}

// ═══════════════════════════════════════════════════════════════════
// FUNCION DE ENVIO DE DATOS
// ═══════════════════════════════════════════════════════════════════

void sendData() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("✗ WiFi desconectado. Reconectando...");
    connectWiFi();
    return;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");

  // Crear JSON
  StaticJsonDocument<256> doc;
  doc["device_id"] = DEVICE_ID;

  if (fingerDetected && beatAvg > 0) {
    doc["heart_rate"] = beatAvg;
    doc["spo2"] = spo2;
    doc["signal_quality"] = "GOOD";
  } else {
    doc["signal_quality"] = "NO_FINGER";
  }

  String jsonString;
  serializeJson(doc, jsonString);

  Serial.println("\n📤 Enviando datos al servidor...");
  Serial.print("   URL: ");
  Serial.println(SERVER_URL);
  Serial.print("   Data: ");
  Serial.println(jsonString);

  int httpResponseCode = http.POST(jsonString);

  if (httpResponseCode > 0) {
    String response = http.getString();
    Serial.print("   ✓ Respuesta (");
    Serial.print(httpResponseCode);
    Serial.print("): ");
    Serial.println(response);

    // Parpadeo de exito
    digitalWrite(LED_STATUS, LOW);
    delay(100);
    digitalWrite(LED_STATUS, HIGH);
  } else {
    Serial.print("   ✗ Error HTTP: ");
    Serial.println(httpResponseCode);
  }

  http.end();
}

// ═══════════════════════════════════════════════════════════════════
// SETUP
// ═══════════════════════════════════════════════════════════════════

void setup() {
  Serial.begin(115200);
  pinMode(LED_STATUS, OUTPUT);

  Serial.println("\n");
  Serial.println("╔═══════════════════════════════════════════════════════════╗");
  Serial.println("║   PROYECTO 1: ESP32 + MAX30102 - Monitor de Pulso        ║");
  Serial.println("║   Sistema de Signos Vitales - Hospital                    ║");
  Serial.println("╚═══════════════════════════════════════════════════════════╝");

  connectWiFi();
  initSensor();

  Serial.println("\n═══════════════════════════════════════");
  Serial.println("  Sistema listo! Coloca tu dedo en el sensor");
  Serial.println("═══════════════════════════════════════\n");
}

// ═══════════════════════════════════════════════════════════════════
// LOOP
// ═══════════════════════════════════════════════════════════════════

void loop() {
  // Leer sensor continuamente
  readSensor();

  // Mostrar datos en monitor serial
  Serial.print("IR=");
  Serial.print(irValue);

  if (fingerDetected) {
    Serial.print(" | BPM=");
    Serial.print(beatsPerMinute);
    Serial.print(" | Avg=");
    Serial.print(beatAvg);
    Serial.print(" | SpO2=");
    Serial.print(spo2);
    Serial.println("%");
  } else {
    Serial.println(" | Sin dedo detectado");
  }

  // Enviar datos cada SEND_INTERVAL milisegundos
  if (millis() - lastSendTime >= SEND_INTERVAL) {
    sendData();
    lastSendTime = millis();
  }

  delay(10);
}

/*
 * ═══════════════════════════════════════════════════════════════════
 * INSTRUCCIONES DE INSTALACION DE BIBLIOTECAS
 * ═══════════════════════════════════════════════════════════════════
 *
 * En Arduino IDE:
 * 1. Ve a Sketch → Include Library → Manage Libraries
 * 2. Busca e instala:
 *    - "MAX30105" by SparkFun Electronics
 *    - "ArduinoJson" by Benoit Blanchon
 *
 * Configurar ESP32 en Arduino IDE:
 * 1. Ve a File → Preferences
 * 2. En "Additional Boards Manager URLs" agrega:
 *    https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
 * 3. Ve a Tools → Board → Boards Manager
 * 4. Busca "esp32" e instala "ESP32 by Espressif Systems"
 * 5. Selecciona: Tools → Board → ESP32 Dev Module
 *
 * ═══════════════════════════════════════════════════════════════════
 */
