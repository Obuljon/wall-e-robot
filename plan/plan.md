# Wall-E Robot Loyihasi — To'liq Reja

> **Stack:** Rust (Axum) · React.js · Python (RPi 4B)
> **Maqsad:** Markaziy backend orqali bir nechta Wall-E robotni real-time boshqarish

---

## Loyiha Arxitekturasi

```
[ Admin Browser (React) ]
         ↕ WebSocket + REST
[ Rust/Axum Backend ]
         ↕ PostgreSQL  (robot registry, sessiyalar, loglar)
         ↕ Redis       (robot holati — online/offline, battery)
         ↕ WebSocket
[ Python Client (RPi 4B) ]
         ↕ UART/Serial
[ MicroPython Firmware (Pico W) ]
         ↓
[ DC Motors × 6 · Servo × 4 · Camera × 6 ]
```

---

## Papka Strukturasi

```
wall-e/
├── backend/                    # Rust + Axum
│   ├── src/
│   │   ├── main.rs
│   │   ├── config.rs           # ENV sozlamalari
│   │   ├── db.rs               # PostgreSQL pool (sqlx)
│   │   ├── redis.rs            # Redis pool
│   │   ├── routes/
│   │   │   ├── mod.rs
│   │   │   ├── auth.rs         # Admin login/logout
│   │   │   ├── robots.rs       # Robot CRUD + holat
│   │   │   └── ws/
│   │   │       ├── mod.rs
│   │   │       ├── robot_ws.rs # Robot ↔ Backend WebSocket
│   │   │       └── admin_ws.rs # Admin ↔ Backend WebSocket
│   │   ├── models/
│   │   │   ├── robot.rs        # Robot struct
│   │   │   ├── admin.rs        # Admin struct
│   │   │   └── session.rs      # Sessiya struct
│   │   ├── handlers/
│   │   │   ├── auth.rs
│   │   │   ├── robot.rs
│   │   │   └── command.rs      # Buyruq relay logic
│   │   ├── middleware/
│   │   │   ├── auth.rs         # JWT tekshirish
│   │   │   └── cors.rs
│   │   └── state.rs            # AppState (DB, Redis, WS map)
│   ├── migrations/             # SQLx migratsiyalar
│   │   ├── 001_create_robots.sql
│   │   ├── 002_create_admins.sql
│   │   └── 003_create_sessions.sql
│   ├── Cargo.toml
│   └── .env
│
├── admin-client/               # React + Vite
│   ├── src/
│   │   ├── main.tsx
│   │   ├── App.tsx
│   │   ├── routes/
│   │   │   ├── index.tsx       # TanStack Router
│   │   │   ├── login.tsx
│   │   │   ├── dashboard.tsx   # Robot ro'yxati
│   │   │   └── robot/
│   │   │       ├── $robotId.tsx  # Robot boshqaruv sahifasi
│   │   │       └── cameras.tsx   # Kamera grid
│   │   ├── store/
│   │   │   ├── auth.ts         # Zustand — admin auth
│   │   │   ├── robots.ts       # Zustand — robot holatlari
│   │   │   └── ws.ts           # WebSocket singleton
│   │   ├── hooks/
│   │   │   ├── useWebSocket.ts
│   │   │   ├── useRobotControl.ts
│   │   │   └── useCameras.ts
│   │   ├── components/
│   │   │   ├── RobotCard.tsx
│   │   │   ├── CameraGrid.tsx
│   │   │   ├── Joystick.tsx
│   │   │   └── StatusBadge.tsx
│   │   └── lib/
│   │       ├── api.ts          # REST client
│   │       └── types.ts        # TypeScript tiplar
│   ├── package.json
│   └── vite.config.ts
│
├── robot-client/               # Python (RPi 4B)
│   ├── main.py                 # Entry point
│   ├── config.py               # ENV sozlamalari
│   ├── ws_client.py            # Backend WebSocket ulanish
│   ├── camera_manager.py       # OpenCV — 6 kamera
│   ├── serial_bridge.py        # PySerial — Pico W UART
│   ├── command_handler.py      # Buyruqlarni parse + yo'naltirish
│   ├── snapshot_scheduler.py   # Har N soniyada snapshot
│   └── requirements.txt
│
├── pico-firmware/              # MicroPython (Pico W)
│   ├── main.py                 # Entry point
│   ├── motor_controller.py     # DC motor PWM
│   ├── servo_controller.py     # Servo PWM (PCA9685)
│   ├── uart_handler.py         # RPi 4 dan buyruq qabul
│   └── arm_controller.py       # Changak servo (keyinroq)
│
└── docker-compose.yml          # Backend + PostgreSQL + Redis
```

---

## Ma'lumotlar Bazasi Sxemasi

### `robots` jadvali
```sql
CREATE TABLE robots (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        VARCHAR(50) UNIQUE NOT NULL,  -- "wall-e-1", "wall-e-2"
    secret_key  VARCHAR(255) NOT NULL,         -- Robot autentifikatsiya kaliti
    status      VARCHAR(20) DEFAULT 'offline', -- offline | online | busy
    battery     INTEGER DEFAULT 0,             -- 0-100%
    ip_address  VARCHAR(45),
    last_seen   TIMESTAMPTZ,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```

### `admins` jadvali
```sql
CREATE TABLE admins (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username      VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20) DEFAULT 'admin', -- superadmin | admin
    created_at    TIMESTAMPTZ DEFAULT NOW()
);
```

### `control_sessions` jadvali
```sql
CREATE TABLE control_sessions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    robot_id   UUID REFERENCES robots(id),
    admin_id   UUID REFERENCES admins(id),
    started_at TIMESTAMPTZ DEFAULT NOW(),
    ended_at   TIMESTAMPTZ,
    is_active  BOOLEAN DEFAULT TRUE
);
```

### `command_logs` jadvali
```sql
CREATE TABLE command_logs (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    robot_id   UUID REFERENCES robots(id),
    admin_id   UUID REFERENCES admins(id),
    command    JSONB NOT NULL,   -- { "cmd": "move", "dir": "forward", "speed": 80 }
    sent_at    TIMESTAMPTZ DEFAULT NOW()
);
```

---

## WebSocket Protokoli (JSON formatda)

### Robot → Backend (ulanish)
```json
{ "type": "robot_connect", "robot_name": "wall-e-1", "secret_key": "xxx" }
```

### Backend → Robot (buyruq)
```json
{ "type": "command", "cmd": "move",     "dir": "forward", "speed": 80 }
{ "type": "command", "cmd": "move",     "dir": "left",    "speed": 60 }
{ "type": "command", "cmd": "stop" }
{ "type": "command", "cmd": "camera",   "cam_index": 0 }
{ "type": "command", "cmd": "snapshot", "all": true }
```

### Robot → Backend (snapshot)
```json
{
  "type": "snapshot",
  "cam_index": 0,
  "data": "base64_jpeg_string...",
  "timestamp": "2025-01-01T12:00:00Z"
}
```

### Robot → Backend (holat)
```json
{ "type": "status", "battery": 85, "cpu_temp": 42.5 }
```

### Admin → Backend (ulanish va buyruq)
```json
{ "type": "admin_connect", "token": "jwt_token" }
{ "type": "claim_robot",   "robot_id": "uuid" }
{ "type": "command",       "robot_id": "uuid", "cmd": "move", "dir": "forward", "speed": 80 }
```

---

## REST API Endpointlar

### Autentifikatsiya
```
POST   /api/auth/login          — Admin login
POST   /api/auth/logout         — Admin logout
GET    /api/auth/me             — Joriy admin ma'lumoti
```

### Robot boshqaruvi
```
GET    /api/robots              — Barcha robotlar ro'yxati
GET    /api/robots/:id          — Bitta robot ma'lumoti
POST   /api/robots              — Yangi robot qo'shish (superadmin)
DELETE /api/robots/:id          — Robot o'chirish (superadmin)
GET    /api/robots/:id/sessions — Robot sessiya tarixi
```

### WebSocket ulanishlar
```
WS     /ws/robot                — Robot ulanish nuqtasi
WS     /ws/admin                — Admin ulanish nuqtasi
```

---

## Texnologiyalar Steki

### Backend — Rust
| Kutubxona | Maqsad |
|---|---|
| `axum` | HTTP + WebSocket server |
| `tokio` | Async runtime |
| `sqlx` | PostgreSQL async ORM |
| `redis` | Redis client (robot holati) |
| `jsonwebtoken` | Admin JWT auth |
| `bcrypt` | Parol hash |
| `serde` / `serde_json` | JSON serialization |
| `tower-http` | CORS, logging middleware |
| `uuid` | UUID generatsiya |
| `tracing` | Strukturali log |
| `dotenvy` | ENV o'zgaruvchilar |

### Admin Client — React
| Kutubxona | Maqsad |
|---|---|
| `react` + `vite` | UI framework |
| `@tanstack/router` | Type-safe routing |
| `shadcn/ui` | UI komponentlar |
| `zustand` | Global state (robot holatlari) |
| `tailwindcss` | Stil |
| `lucide-react` | Ikonkalar |
| `nipplejs` | Virtual joystick (mobil uchun) |

### Robot Client — Python (RPi 4B)
| Kutubxona | Maqsad |
|---|---|
| `websockets` | Backend bilan real-time ulanish |
| `opencv-python` | USB kameradan snapshot olish |
| `pyserial` | Pico W bilan UART aloqa |
| `asyncio` | Parallel vazifalar |
| `Pillow` | Rasmni JPEG compress |
| `python-dotenv` | ENV o'zgaruvchilar |

### Pico W Firmware — MicroPython
| Modul | Maqsad |
|---|---|
| `machine.UART` | RPi 4 dan buyruq qabul |
| `machine.PWM` | DC motor tezlik boshqaruvi |
| `machine.I2C` | PCA9685 servo driver |
| `uasyncio` | Parallel vazifalar |

---

## Infratuzilma

### Docker Compose
```yaml
services:
  backend:
    build: ./backend
    ports: ["8080:8080"]
    depends_on: [postgres, redis]

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: wallee
      POSTGRES_USER: admin
      POSTGRES_PASSWORD: secret

  redis:
    image: redis:7-alpine
    command: redis-server --appendonly yes

  admin-client:
    build: ./admin-client
    ports: ["3000:80"]
```

### Environment Variables (backend .env)
```env
DATABASE_URL=postgresql://admin:secret@localhost:5432/wallee
REDIS_URL=redis://localhost:6379
JWT_SECRET=your_super_secret_key_here
JWT_EXPIRES_IN=86400
SERVER_HOST=0.0.0.0
SERVER_PORT=8080
```

### Environment Variables (robot-client .env)
```env
BACKEND_WS_URL=ws://your-server:8080/ws/robot
ROBOT_NAME=wall-e-1
ROBOT_SECRET_KEY=robot_secret_here
PICO_SERIAL_PORT=/dev/ttyACM0
PICO_BAUD_RATE=115200
SNAPSHOT_INTERVAL=3
CAMERA_COUNT=6
```

---

## Rivojlantirish Bosqichlari

### Bosqich 1 — Foundation (1–2 hafta)
**Maqsad:** Tizim ishlashini tekshirish — robot backendga ulanib, ping/pong qiladi

**Backend:**
- [ ] Axum loyihasini sozlash (`cargo new backend`)
- [ ] PostgreSQL + SQLx ulanish va migratsiyalar
- [ ] Redis ulanish
- [ ] Admin login/logout (JWT)
- [ ] `/ws/robot` WebSocket endpointi — robot ulanish va autentifikatsiya
- [ ] `/ws/admin` WebSocket endpointi — admin ulanish
- [ ] Robot holati Redis ga saqlash (online/offline)

**Robot Client:**
- [ ] Python loyihasini sozlash
- [ ] WebSocket orqali backendga ulanish
- [ ] Autentifikatsiya (robot_name + secret_key)
- [ ] Ping/pong heart beat (har 30 soniyada)
- [ ] Qayta ulanish logikasi (internet uzilsa)

**Admin Client:**
- [ ] Vite + React + TanStack Router sozlash
- [ ] Login sahifasi
- [ ] Robot ro'yxati dashboard (online/offline holat)

---

### Bosqich 2 — Harakatlanish (2–3 hafta)
**Maqsad:** Admin robotni klaviatura/joystick bilan boshqaradi

**Pico W Firmware:**
- [ ] UART buyruq qabul qilish
- [ ] DC motor PWM boshqaruvi (6 ta)
- [ ] Servo boshqaruvi (4 ta) — PCA9685 orqali
- [ ] Mars rover burish algoritmi:
  ```
  forward → barcha servolar 0°, barcha motorlar oldinga
  left    → FL/RL -45°, FR/RR +45°, chap motor sekin
  right   → FL/RL +45°, FR/RR -45°, o'ng motor sekin
  stop    → motorlar to'xtaydi, servolar 0°
  ```

**Robot Client:**
- [ ] PySerial — Pico W bilan UART ulanish
- [ ] Backenddan kelgan buyruqni Pico W ga yuborish
- [ ] Buyruq formatini parse qilish

**Backend:**
- [ ] Admin buyrug'ini qabul qilish va robotga relay qilish
- [ ] `claim_robot` logikasi — bir vaqtda faqat bitta admin boshqaradi
- [ ] Buyruqlarni `command_logs` ga saqlash

**Admin Client:**
- [ ] Robot boshqaruv sahifasi (`/robot/:id`)
- [ ] WASD klaviatura boshqaruvi
- [ ] Virtual joystick (NippleJS)
- [ ] Robot holat paneli (battery, online, kim boshqarmoqda)

---

### Bosqich 3 — Kamera (1–2 hafta)
**Maqsad:** Admin ekranda 6 ta kamera tasvirini ko'radi

**Robot Client:**
- [ ] OpenCV — 6 ta USB kamerani ochish
- [ ] Har N soniyada snapshot olish (async scheduler)
- [ ] JPEG compress (sifat: 70%)
- [ ] Base64 encode
- [ ] WebSocket orqali backendga yuborish

**Backend:**
- [ ] Snapshot WebSocket xabarini qabul qilish
- [ ] Tegishli adminga relay qilish

**Admin Client:**
- [ ] 6 ta kamera uchun `CameraGrid` komponenti
- [ ] Har snapshot kelganda UI ni yangilash
- [ ] Kamera tanlab yirik ko'rsatish

---

### Bosqich 4 — Changak (1–2 hafta)
**Maqsad:** Admin changakli qo'lni boshqaradi

**Pico W Firmware:**
- [ ] Qo'l servo (MG996R) — old/orqa/yuqori/quyi harakat
- [ ] Changak servo — ochish/yopish

**Admin Client:**
- [ ] Changak boshqaruv UI paneli
- [ ] Tugmalar: Yuqori / Pastga / Oldinga / Changak Yop / Changak Och

---

### Bosqich 5 — Polishing (1 hafta)
- [ ] Error handling va qayta ulanish logikasi
- [ ] Sessiya tarixi sahifasi
- [ ] Robot loglarini ko'rish
- [ ] Docker production sozlamalar
- [ ] Nginx reverse proxy (SSL uchun)

---

## UART Protokoli (RPi 4 ↔ Pico W)

```
Format:  JSON + newline terminator
Baud:    115200

RPi 4 → Pico W:
  {"cmd":"move","dir":"forward","speed":80}\n
  {"cmd":"move","dir":"left","speed":60}\n
  {"cmd":"move","dir":"right","speed":60}\n
  {"cmd":"move","dir":"backward","speed":70}\n
  {"cmd":"stop"}\n
  {"cmd":"arm","action":"up"}\n
  {"cmd":"arm","action":"down"}\n
  {"cmd":"arm","action":"grab"}\n
  {"cmd":"arm","action":"release"}\n

Pico W → RPi 4:
  {"status":"ok","motor_temp":35}\n
```

---

## Xavfsizlik

- **Robot autentifikatsiyasi** — har bir robot o'ziga xos `secret_key` bilan ulanadi
- **Admin autentifikatsiyasi** — JWT token (24 soat muddatli)
- **Claim tizimi** — bitta robotni faqat bitta admin boshqarishi mumkin
- **Rate limiting** — buyruq chastotasi cheklash (max 30 buyruq/soniya)
- **CORS** — faqat ruxsat etilgan domainlarga

---

## Boshlash Tartibi

```bash
# 1. Repository klonlash
git clone https://github.com/username/wall-e.git
cd wall-e

# 2. Backend ishga tushirish
cd backend
cp .env.example .env
docker compose up -d postgres redis
sqlx migrate run
cargo run

# 3. Admin client ishga tushirish
cd ../admin-client
bun install
bun dev

# 4. Robot clientni RPi 4 ga o'rnatish
# RPi 4 da:
cd robot-client
pip install -r requirements.txt
cp .env.example .env
# .env ni to'ldiring
python main.py

# 5. Pico W firmware yuklash
# Thonny IDE yoki rshell orqali pico-firmware/ papkasini Pico W ga ko'chiring
```

---

## Birinchi Boshlash Uchun Minimal MVP

Agar tezda ishlaydigan tizim ko'rmoqchi bo'lsangiz:

1. **Backend** → faqat WebSocket + robot connect + admin connect
2. **Robot Client** → faqat WebSocket ulanish + UART bridge
3. **Pico W** → faqat UART qabul + bitta motor harakatlanish
4. **Admin Client** → faqat login + WASD → buyruq yuborish

Bu **2–3 kun** ichida test qilish imkonini beradi.

---

*Loyiha: Wall-E Remote Control System*
*Versiya: 1.0.0*
