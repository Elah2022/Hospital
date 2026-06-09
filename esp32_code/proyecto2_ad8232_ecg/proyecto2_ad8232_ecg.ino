/*
 * ═══════════════════════════════════════════════════════════════════
 *  PROYECTO 2: ESP32 + AD8232 - Monitor de ECG
 *  Sistema de Monitoreo de Signos Vitales para Hospital
 * ═══════════════════════════════════════════════════════════════════
 *
 *  CONEXIONES:
 *  AD8232      →   ESP32
 *  GND         →   GND
 *  3.3V        →   3.3V (3V3)
 *  OUTPUT      →   GPIO 34 (ADC)
 *  LO+         →   GPIO 25 (Lead Off +)
 *  LO-         →   GPIO 26 (Lead Off -)
 *  SDN         →   No conectar (o 3.3V para activar)
 *
 *  ELECTRODOS:
 *  - RA (Right Arm): Brazo derecho - Cable ROJO
 *  - LA (Left Arm): Brazo izquierdo - Cable AMARILLO
 *  - RL (Right Leg): Pierna derecha - Cable VERDE
 *
 *  BIBLIOTECAS REQUERIDAS:
 *  - WiFi (incluida con ESP32)
 *  - HTTPClient (incluida con ESP32)
 *  - ArduinoJson by Benoit Blanchon
 *
 * ═══════════════════════════════════════════════════════════════════
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// ═══════════════════════════════════════════════════════════════════
// CONFIGURACION - MODIFICAR ESTOS VALORES
// ═══════════════════════════════════════════════════════════════════

// WiFi
const char* WIFI_SSID = "FAMILIA_HURTADO";
const char* WIFI_PASSWORD = "Bellamaca2003";

// Servidor Django
const char* SERVER_URL = "http://192.168.20.20:8000/api/records/iot/reading/";

// ID del dispositivo - IMPORTANTE: debe existir en Django
const char* DEVICE_ID = "ESP32_AD8232_001";

// Intervalo de envio de datos (en milisegundos)
const unsigned long SEND_INTERVAL = 1000;  // 1 segundo para tiempo real

// ═══════════════════════════════════════════════════════════════════
// PINES
// ═══════════════════════════════════════════════════════════════════

const int ECG_PIN = 34;    // Pin analogico para la senal ECG
const int LO_PLUS = 25;    // Lead Off Detection +
const int LO_MINUS = 26;   // Lead Off Detection -
const int LED_STATUS = 2;  // LED integrado del ESP32

// ═══════════════════════════════════════════════════════════════════
// VARIABLES GLOBALES
// ═══════════════════════════════════════════════════════════════════

// Buffer para datos ECG
const int ECG_BUFFER_SIZE = 200;
int ecgBuffer[ECG_BUFFER_SIZE];
int bufferIndex = 0;

// Variables de estado
bool leadsConnected = false;
unsigned long lastSendTime = 0;

// Deteccion de picos para BPM
int lastECGValue = 0;
unsigned long lastPeakTime = 0;
int peakCount = 0;
int calculatedBPM = 0;
const int PEAK_THRESHOLD = 3000;  // Ajustar segun tu sensor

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

// ═══════════════════════════════════════════════════════════════════
// FUNCION DE LECTURA DEL ECG
// ═══════════════════════════════════════════════════════════════════

void readECG() {
  // Verificar si los electrodos estan conectados
  leadsConnected = (digitalRead(LO_PLUS) == LOW && digitalRead(LO_MINUS) == LOW);

  if (leadsConnected) {
    // Leer valor del ADC
    int ecgValue = analogRead(ECG_PIN);

    // Guardar en buffer circular
    ecgBuffer[bufferIndex] = ecgValue;
    bufferIndex = (bufferIndex + 1) % ECG_BUFFER_SIZE;

    // Deteccion simple de picos R para calcular BPM
    if (ecgValue > PEAK_THRESHOLD && lastECGValue <= PEAK_THRESHOLD) {
      unsigned long currentTime = millis();
      if (lastPeakTime > 0) {
        unsigned long interval = currentTime - lastPeakTime;
        if (interval > 300 && interval < 2000) {  // Filtrar ruido
          calculatedBPM = 60000 / interval;
        }
      }
      lastPeakTime = currentTime;
      peakCount++;
    }
    lastECGValue = ecgValue;

    // Mostrar en serial plotter
    Serial.println(ecgValue);
  } else {
    // Sin electrodos conectados
    Serial.println("0");  // Linea plana
  }
}

// ═══════════════════════════════════════════════════════════════════
// FUNCION DE ENVIO DE DATOS
// ═══════════════════════════════════════════════════════════════════

void sendData() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    return;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");

  // Crear JSON
  StaticJsonDocument<1024> doc;
  doc["device_id"] = DEVICE_ID;

  if (leadsConnected) {
    // Copiar datos del buffer ECG - 100 muestras para grafica fluida
    JsonArray ecgArray = doc.createNestedArray("ecg_data");
    for (int i = 0; i < 100; i++) {
      int idx = (bufferIndex - 100 + i + ECG_BUFFER_SIZE) % ECG_BUFFER_SIZE;
      ecgArray.add(ecgBuffer[idx]);
    }

    if (calculatedBPM > 40 && calculatedBPM < 200) {
      doc["heart_rate"] = calculatedBPM;
    }

    doc["ecg_status"] = "CONNECTED";
    doc["signal_quality"] = "GOOD";
  } else {
    doc["ecg_status"] = "LEADS_OFF";
    doc["signal_quality"] = "NO_SIGNAL";
  }

  String jsonString;
  serializeJson(doc, jsonString);

  // NO imprimir mensajes - interfiere con Serial Plotter
  int httpResponseCode = http.POST(jsonString);

  if (httpResponseCode > 0) {
    // Parpadeo de exito (LED indica que envio bien)
    digitalWrite(LED_STATUS, LOW);
    delay(50);
    digitalWrite(LED_STATUS, HIGH);
  }

  http.end();
}

// ═══════════════════════════════════════════════════════════════════
// SETUP
// ═══════════════════════════════════════════════════════════════════

void setup() {
  Serial.begin(115200);

  // Configurar pines
  pinMode(LED_STATUS, OUTPUT);
  pinMode(LO_PLUS, INPUT);
  pinMode(LO_MINUS, INPUT);
  pinMode(ECG_PIN, INPUT);

  Serial.println("\n");
  Serial.println("╔═══════════════════════════════════════════════════════════╗");
  Serial.println("║   PROYECTO 2: ESP32 + AD8232 - Monitor ECG               ║");
  Serial.println("║   Sistema de Signos Vitales - Hospital                    ║");
  Serial.println("╚═══════════════════════════════════════════════════════════╝");

  connectWiFi();

  Serial.println("\n═══════════════════════════════════════");
  Serial.println("  Sistema listo!");
  Serial.println("  Conecta los electrodos al paciente:");
  Serial.println("  - ROJO: Brazo derecho");
  Serial.println("  - AMARILLO: Brazo izquierdo");
  Serial.println("  - VERDE: Pierna derecha");
  Serial.println("═══════════════════════════════════════\n");
  Serial.println("  Abre el Serial Plotter para ver el ECG");
  Serial.println("  (Tools → Serial Plotter)\n");
}

// ═══════════════════════════════════════════════════════════════════
// LOOP
// ═══════════════════════════════════════════════════════════════════

void loop() {
  // Leer ECG continuamente (para serial plotter)
  readECG();

  // Enviar datos cada SEND_INTERVAL milisegundos
  if (millis() - lastSendTime >= SEND_INTERVAL) {
    sendData();
    lastSendTime = millis();
  }

  delay(20);  // ~50 muestras por segundo - MAS LENTO para visualizar
}

/*
 * ═══════════════════════════════════════════════════════════════════
 * DIAGRAMA DE CONEXION AD8232
 * ═══════════════════════════════════════════════════════════════════
 *
 *        AD8232 Module
 *       ┌─────────────┐
 *       │  GND   3.3V │
 *       │   │     │   │
 *       │   │     │   │
 *       │ OUTPUT LO+ LO- │
 *       │   │     │   │   │
 *       └───┼─────┼───┼───┘
 *           │     │   │
 *           ▼     ▼   ▼
 *       ┌─────────────────┐
 *       │     ESP32       │
 *       │                 │
 *       │  GND  = GND     │
 *       │  3V3  = 3.3V    │
 *       │  34   = OUTPUT  │
 *       │  25   = LO+     │
 *       │  26   = LO-     │
 *       └─────────────────┘
 *
 *
 * POSICION DE ELECTRODOS:
 *
 *         ┌───────────────┐
 *         │      ●        │
 *    RA ● │   (Cabeza)    │ ● LA
 *  (Rojo) │               │ (Amarillo)
 *         │               │
 *         │               │
 *         │       ● RL    │
 *         │     (Verde)   │
 *         └───────────────┘
 *
 *  RA (Right Arm) - Debajo de la clavicula derecha
 *  LA (Left Arm) - Debajo de la clavicula izquierda
 *  RL (Right Leg) - En el abdomen inferior izquierdo
 *
 * ═══════════════════════════════════════════════════════════════════
 * INSTRUCCIONES DE INSTALACION
 * ═══════════════════════════════════════════════════════════════════
 *
 * En Arduino IDE:
 * 1. Ve a Sketch → Include Library → Manage Libraries
 * 2. Busca e instala: "ArduinoJson" by Benoit Blanchon
 *
 * Nota: El AD8232 no necesita biblioteca especial, solo lectura analogica
 *
 * ═══════════════════════════════════════════════════════════════════
 */
