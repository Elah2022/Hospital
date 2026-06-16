# 🏥 Sistema de Gestión Hospitalaria

Plataforma integral para la gestión de un hospital: **paneles web** para el personal (médicos, enfermería, técnicos, farmacia y administración), una **app móvil** para pacientes y personal, e integración con **dispositivos IoT reales** (ESP32 + sensores) que envían signos vitales en tiempo real.

Proyecto full-stack desarrollado de principio a fin: backend, web, app móvil y hardware.

> ✅ **Todo el sistema es 100% funcional** — no son maquetas: puedes entrar a la demo y usarlo.

---

## 🔗 Demo en vivo

| | |
|---|---|
| 🌐 **Web (paneles)** | **https://hospital-lsuu.onrender.com** |
| 👤 **Acceso de prueba** | Usuario: `mateo` · Contraseña: `12345678` |
| 📱 **App móvil (APK)** | [Descargar para Android](https://expo.dev/accounts/manuela2026/projects/hospital-pacientes/builds/425063f6-f0b7-4167-9565-059b081499f5) |

---

## ✨ Características principales

### 🖥️ Paneles web (personal)
- **Dashboard** con métricas, citas del día y actividad reciente.
- Gestión de **pacientes**, **doctores**, **empleados** y **cargos**.
- **Citas** (agenda, calendario, solicitudes), **exámenes** de laboratorio e imágenes.
- **Farmacia** e **inventario** con alertas de stock.
- **Facturación** (facturas, cobros, aseguradoras, servicios).
- **Habitaciones**, **cirugías** y quirófanos.
- **Reportes**, **reseñas**, **encuestas** y **chat interno**.
- Sistema de **roles y permisos** por módulo.

### 📱 App móvil (pacientes y personal)
- Citas, **historia clínica**, recetas y resultados.
- **Turnos en tiempo real** y notificaciones push.
- **Chat** con el personal.
- **Botón de pánico**: avisa al personal cuando un paciente entra en crisis.

### 📡 IoT — Monitoreo de signos vitales
- **Oxímetro de pulso** (ESP32 + MAX30102): pulso y SpO₂.
- **Electrocardiograma** (ESP32 + AD8232): señal de ECG.
- Los dispositivos envían los datos **en vivo** al sistema.

---

## 📸 Capturas

### Paneles web
| Administración | Médico |
|---|---|
| ![Panel de administración](docs/screenshots/web-admin.png) | ![Panel del médico](docs/screenshots/web-doctor.png) |
| **Enfermería** | **Farmacia** |
| ![Panel de enfermería](docs/screenshots/web-nurse.png) | ![Panel de farmacia](docs/screenshots/web-pharmacy.png) |

### 📺 Turnos en tiempo real
La recepción llama al paciente y la **pantalla de turnos lo muestra al instante**, en vivo.

| Recepción (llamando al paciente) | Pantalla de turnos (en vivo) |
|---|---|
| ![Recepción](docs/screenshots/web-reception.png) | ![Pantalla de turnos](docs/screenshots/web-queue.png) |

### App móvil
| | |
|---|---|
| ![App móvil 1](docs/screenshots/app-1.jpeg) | ![App móvil 2](docs/screenshots/app-2.jpeg) |

### Dispositivos IoT
| Oxímetro (MAX30102) | Electrocardiograma (AD8232) |
|---|---|
| ![Oxímetro](docs/screenshots/iot-oximeter.gif) | ![ECG](docs/screenshots/iot-ecg.gif) |
| ![Oxímetro 2](docs/screenshots/iot-oximeter-2.gif) | ![ECG 2](docs/screenshots/iot-ecg-2.gif) |

---

## 🛠️ Tecnologías

**Backend**
- Python · Django · Django REST Framework
- PostgreSQL · WhiteNoise · Gunicorn

**App móvil**
- React Native · Expo · JavaScript
- Notificaciones push · API REST

**IoT / Hardware**
- ESP32 · C / C++ · Arduino
- Sensores MAX30102 y AD8232

**Infraestructura**
- **Render** (backend) · **Neon** (PostgreSQL) · **Cloudflare R2** (archivos) · **EAS Build** (APK)

---

## 🏗️ Arquitectura

```
┌──────────────┐     REST API     ┌────────────────────┐
│  App móvil   │ ───────────────► │   Backend Django    │
│ (React Native)│                 │  + DRF + PostgreSQL │
└──────────────┘                  └─────────┬──────────┘
                                            │
┌──────────────┐     paneles web            │      ┌──────────────┐
│  Navegador   │ ◄──────────────────────────┤      │ Cloudflare R2│
│  (personal)  │                            │ ◄───►│  (archivos)  │
└──────────────┘                            │      └──────────────┘
                                            │
┌──────────────┐   signos vitales (HTTP)    │
│  IoT ESP32   │ ───────────────────────────┘
│ MAX30102/AD8232│
└──────────────┘
```

---

## 🚀 Ejecutar en local

**Backend**
```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Abre `http://127.0.0.1:8000/`

**App móvil**
```bash
cd mobile_app
npm install
npx expo start
```
Escanea el QR con **Expo Go** (mismo WiFi).

---

## 👩‍💻 Autora

**Manuela Riascos Hurtado** — Desarrolladora Full-Stack
[GitHub](https://github.com/Elah2022) · [LinkedIn](https://www.linkedin.com/in/manuela-riascos-890a5a255/)
