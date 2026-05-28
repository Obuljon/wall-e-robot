# Wall-E Robot

`plan.md` dagi arxitektura asosida monorepo skeleti tayyorlandi:

- `backend/` Rust + Axum + PostgreSQL + Redis bilan MVP foundation
- `admin-client/` React + Vite + TanStack Router bilan lokal boshqaruv paneli
- `robot-client/` Python websocket + UART bridge skeleti
- `pico-firmware/` MicroPython UART qabul qiluvchi stub

## Lokal ishga tushirish

1. PostgreSQL va Redis lokal ishlayotganini tekshiring.
2. Hozirgi lokal `.env` yozuvlari yozish huquqi bor bo'lgan `black_paper` bazasidagi alohida `wall_e` schema'ga ulangan. Agar keyin alohida DB ajratsangiz, `.env` dagi `POSTGRES_DB`, `POSTGRES_SCHEMA` va `DATABASE_URL` ni almashtirish kifoya.

3. Backend:

```bash
cd backend
cargo run
```

4. Admin client:

```bash
cd admin-client
npm install
npm run dev
```

5. Robot client:

```bash
cd robot-client
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

`PICO_SERIAL_PORT` bo'sh bo'lsa, robot client camera-only local mode'da ishlaydi va Pico UART ulanishini umuman ochmaydi. Real Pico ulangan bo'lsa, masalan `/dev/ttyACM0` ni yozing.

`CAMERA_MODE=mock` qo'yilsa, real webcam bo'lmasa ham test uchun sun'iy live frame yuboradi. Real kamera bilan ishlatganda `CAMERA_MODE=auto` qoldiring.

Ikki yoki undan ko'p kamera ishlatganda `CAMERA_COUNT` bilan slot sonini, `CAMERA_INDICES` bilan esa fizik kamera indekslarini belgilang. Masalan notebook ichki kamerasi va USB webcam uchun odatda `CAMERA_COUNT=2` va `CAMERA_INDICES=0,1` ishlaydi. Agar tizim USB kamerani boshqa indeks bilan ko'rsatsa, masalan `0,2`, shu qiymatni yozing.

Kamerani vaqtincha HTTP stream orqali ulash kerak bo'lsa, robot client endi `ffmpeg` bridge'ni o'zi ko'tara oladi. Bu oqim siz yozgan quyidagi buyruq bilan bir xil g'oyada ishlaydi:

```bash
ffmpeg -i http://10.46.188.189:4747/video \
  -vf scale=1280:720,format=yuv420p \
  -f v4l2 /dev/video11
```

Buning uchun Linux'da oldindan `/dev/video11` kabi virtual capture device mavjud bo'lishi kerak, odatda bu `v4l2loopback` orqali yaratiladi. So'ng robot client `.env` faylida masalan quyidagini yozing:

Masalan `video11` va `video12` kerak bo'lsa:

```bash
sudo modprobe v4l2loopback video_nr=11,12 card_label="wall-e-cam-11,wall-e-cam-12" exclusive_caps=1
ls -l /dev/video11 /dev/video12
```

Agar shu device'lar yo'q bo'lsa robot client logida `Camera index out of range`, `Cannot open video device /dev/video11`, yoki `Skipping ffmpeg camera bridge ... target device does not exist` degan xabarlar chiqadi. Bunday holatda:

- `v4l2loopback` device'larni yarating
- yoki `.env` ichida `CAMERA_INDICES` ni real mavjud device'larga, masalan `0,1` ga o'tkazing
- yoki `CAMERA_FFMPEG_BRIDGES` dagi target indekslarni tizimdagi haqiqiy `/dev/videoN` node'lariga moslang

```env
CAMERA_COUNT=1
CAMERA_INDICES=11
CAMERA_MODE=auto
CAMERA_FFMPEG_BRIDGES=http://10.46.188.189:4747/video->11
CAMERA_FFMPEG_WIDTH=1280
CAMERA_FFMPEG_HEIGHT=720
```

Bir nechta vaqtinchalik stream kerak bo'lsa `CAMERA_FFMPEG_BRIDGES` ni `;` bilan ajrating, masalan `http://cam-a/video->11;http://cam-b/video->12`. Kerak bo'lsa `CAMERA_FFMPEG_BIN` bilan boshqa `ffmpeg` binary yo'lini ham berish mumkin.
`CAMERA_INDICES` yozilmasa, robot client bridge ichidagi `video` indekslarni o'zi default qilib oladi.

Oldinga qaragan `2` ta yonma-yon kamera bilan `plastic bottle` masofasi va `5m` terrain map uchun tavsiya etilgan minimal sozlama:

```env
CAMERA_COUNT=2
CAMERA_INDICES=0,1
CAMERA_MODE=auto
OBJECT_DETECTION_ENABLED=true
STEREO_DISTANCE_ENABLED=true
STEREO_LEFT_CAMERA_SLOT=0
STEREO_RIGHT_CAMERA_SLOT=1
TERRAIN_MAPPING_ENABLED=true
TERRAIN_FRONT_LEFT_CAMERA_SLOT=0
TERRAIN_FRONT_RIGHT_CAMERA_SLOT=1
```

`STEREO_BASELINE_CM` ni ikki kamera markazi orasidagi haqiqiy masofaga mos yozing. Masofa aniqligi aynan shu qiymat va kamera `horizontal FOV` kalibrovkasiga bog'liq.

`DroidCam` ishlatilsa u ko'pincha `Loopback video device` sifatida, masalan `video2`, ko'rinadi. Robot client endi bunday virtual kamerani ham fallback yoki explicit `CAMERA_INDICES=0,2` orqali ishlata oladi.

Ba'zi Linux qurilmalarda `video1` kabi indekslar haqiqiy video stream emas, metadata node bo'lishi mumkin. Shu sabab `CAMERA_PROBE_MAX_INDEX` berilgan bo'lsa robot client ishlamagan indeks o'rniga `0..N` oralig'idan boshqa ochiladigan kamerani avtomatik topishga harakat qiladi.

Kechikishni kamaytirish uchun backend `.env` ichida `CAMERA_STREAM_FPS`, `CAMERA_STREAM_WIDTH` va `CAMERA_STREAM_HEIGHT` ni sozlash mumkin. Hozirgi default low-latency profil `6 FPS` va `480x270`. Agar tarmoq va CPU yetarli bo'lsa FPSni oshirish mumkin, agar kechikish ko'paysa resolutionni pasaytirish odatda ko'proq yordam beradi.

LAN orqali admin panel ochilganda CORS va API host mos kelishi uchun backend endi `CORS_ORIGINS` ni qo'llaydi. Lokal development uchun `CORS_ORIGINS=*` ishlaydi; agar keyin cheklamoqchi bo'lsangiz comma-separated ro'yxat bering, masalan `http://localhost:3000,http://192.168.1.39:3000`.

Robot client `OBJECT_DETECTION_ENABLED=true` bo'lsa MobileNet-SSD modeli yordamida `bottle` klassini qidiradi. Bottle topilganda frame ustiga yashil box chiziladi va admin panelning camera wall sahifasida `Special object detected: plastic bottle` xabari ko'rinadi. Threshold va model yo'llari `OBJECT_DETECTION_*` env o'zgaruvchilari bilan boshqariladi. Odamni bottle deb olishni kamaytirish uchun endi `OBJECT_DETECTION_TARGET_MIN_CONFIDENCE`, `OBJECT_DETECTION_TARGET_MAX_AREA_RATIO` va `OBJECT_DETECTION_PERSON_OVERLAP_IOU` parametrlari ham bor.

Ikki kamera parallel qarab turgan bo'lsa `STEREO_DISTANCE_ENABLED=true` bilan bottle uchun taxminiy masofa log qilinadi. Formula disparity asosida ishlaydi, shuning uchun `STEREO_BASELINE_CM` ni kameralar oralig'iga, `STEREO_HORIZONTAL_FOV_DEGREES` ni kamera ko'rish burchagiga moslash masofa aniqligini yaxshilaydi.

`TERRAIN_MAPPING_ENABLED=true` bo'lsa robot client stereo juftliklardan 5 metr radiusli lokal terrain map tuzadi va admin panelga yuboradi. Default slotlar `0,1` front juftlik va `2,3` back juftlik deb olinadi; kerak bo'lsa `TERRAIN_FRONT_*` va `TERRAIN_BACK_*` env qiymatlari bilan moslang. Agar faqat `2` ta old kamera bo'lsa, xarita `front` tomonni kuzatadi va admin panel kuzatilmagan yo'nalishlarni `unseen` deb ko'rsatadi. Xarita `safe / obstacle / hole / unknown` hujayralarga bo'linadi, `TERRAIN_BLOCKED_DISTANCE_M` esa qaysi yo'nalish "yaqin xavf" deb belgilanishini boshqaradi.

## ROS 2 Jazzy + Gazebo Harmonic LiDAR

Robot client endi ROS 2 `LaserScan` ni ham optional o'qiy oladi. Bu oqim hozir Gazebo Harmonic ichidagi virtual LiDAR bilan ishlaydi; keyin real 360-degree LiDAR ham xuddi shu `/scan` topic'ga publish qilsa shu integratsiya o'zgarishsiz ishlayveradi.

Muhim nuqta: Ubuntu 24.04 + ROS 2 Jazzy'da `rclpy` va `sensor_msgs` odatda `apt` orqali system Python'ga o'rnatiladi. Shuning uchun `ROS_ENABLED=true` bilan ishlatganda:

- yoki system Python ishlating va avval `source /opt/ros/jazzy/setup.bash` qiling
- yoki virtualenv'ni `--system-site-packages` bilan yarating

Misol:

```bash
cd robot-client
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
source /opt/ros/jazzy/setup.bash
pip install -r requirements.txt
python main.py
```

Gazebo va ROS topic tekshirish:

```bash
source /opt/ros/jazzy/setup.bash
ros2 topic list | grep scan
ros2 topic echo /scan --once
```

Robot client uchun LiDAR env sozlamalari:

```env
ROS_ENABLED=true
ROS_SCAN_TOPIC=/scan
LIDAR_MIN_DISTANCE_M=0.05
LIDAR_MAX_DISTANCE_M=2.0
```

`ROS_ENABLED=false` bo'lsa robot client avvalgidek normal ishlaydi: camera stream, GPS mission flow va boshqa websocket event'lar o'zgarishsiz qoladi.

LiDAR oqimi backend'ga periodik `lidar_scan` event yuboradi. Har bir reading soddalashtirilgan formatda ketadi:

```json
{
  "type": "lidar_scan",
  "scan_topic": "/scan",
  "timestamp": "2026-05-25T10:00:00+00:00",
  "min_distance_m": 0.05,
  "max_distance_m": 2.0,
  "reading_count": 720,
  "obstacle_count": 84,
  "nearest_obstacle_distance_m": 0.71,
  "nearest_obstacle_angle": -12.5,
  "readings": [
    { "angle": -180.0, "distance_m": 3.421, "is_obstacle": false },
    { "angle": -179.5, "distance_m": 1.248, "is_obstacle": true }
  ]
}
```

Bu yerda `angle` degree ko'rinishida yuboriladi. Hozircha faqat obstacle summary forward qilinadi; full SLAM yoki map fusion hali qo'shilmagan.

## Dev login

- `username`: `admin`
- `password`: `admin123`

Bootstrap admin backend start vaqtida avtomatik yaratiladi.

## GPS mission control MVP

Bu repo endi birinchi `GPS-based mission control` oqimini ham qo'llaydi:

1. Robot websocket orqali backend'ga live `location_update` yuboradi.
2. Admin robotni `Claim` qiladi va control sahifasida target area tanlaydi.
3. Backend area'dan grid quradi va oddiy `lawnmower` coverage path tayyorlaydi.
4. Robot `instruction_request` bilan navbatdagi waypoint'ni oladi.
5. Robot simulated harakat bilan waypoint/cell larni bajarib, progress yuboradi.
6. Admin panel live GPS, mission status, progress va grid'ni ko'radi.
7. Camera stream avvalgi websocket oqimida o'z holicha ishlashda davom etadi.

### Yangi backend API

Admin mission yaratish:

```bash
curl -X POST http://localhost:8080/api/missions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <ADMIN_JWT>" \
  -d '{
    "robot_id": "REPLACE_ROBOT_UUID",
    "target_area_geojson": {
      "type": "Polygon",
      "coordinates": [[
        [69.240500, 41.311020],
        [69.240700, 41.311020],
        [69.240700, 41.311180],
        [69.240500, 41.311180],
        [69.240500, 41.311020]
      ]]
    },
    "grid_cell_size_meters": 2.0
  }'
```

Mission map workflow:

- Admin `Mission map` sahifasini ochadi
- Robotning oxirgi GPS joylashuvi marker sifatida ko'rinadi
- Map ustida `2` marta bosib rectangle selection qilinadi
- Frontend selected area ni `GeoJSON Polygon` sifatida backend'ga yuboradi
- Backend polygonni grid cell larga bo'ladi va coverage path tayyorlaydi
- Mission grid map ustida overlay sifatida ko'rinadi

Aktiv mission'ni ko'rish:

```bash
curl http://localhost:8080/api/missions/robot/REPLACE_ROBOT_UUID \
  -H "Authorization: Bearer <ADMIN_JWT>"
```

### Robot websocket payload examples

Robot GPS update:

```json
{
  "type": "location_update",
  "latitude": 41.311081,
  "longitude": 69.240562,
  "heading": 90.0,
  "speed": 0.8,
  "battery": 98,
  "timestamp": "2026-05-25T10:00:00Z"
}
```

Robot next instruction so'rashi:

```json
{
  "type": "instruction_request"
}
```

Robot waypoint/cell progress yuborishi:

```json
{
  "type": "mission_progress",
  "mission_id": "REPLACE_MISSION_UUID",
  "event": "reached_waypoint",
  "waypoint_index": 3,
  "cell": { "row": 1, "col": 2 }
}
```

```json
{
  "type": "mission_progress",
  "mission_id": "REPLACE_MISSION_UUID",
  "event": "visited_cell",
  "cell": { "row": 1, "col": 2 }
}
```

Obstacle yoki fail report:

```json
{
  "type": "mission_progress",
  "mission_id": "REPLACE_MISSION_UUID",
  "event": "obstacle_detected",
  "cell": { "row": 1, "col": 3 },
  "reason": "temporary obstacle"
}
```

```json
{
  "type": "mission_progress",
  "mission_id": "REPLACE_MISSION_UUID",
  "event": "mission_failed",
  "reason": "motor controller unavailable"
}
```

### Robot simulation env vars

Mission MVP default holda simulated GPS bilan ishlaydi. Kerak bo'lsa `.env` ga quyidagilarni yozing:

```env
SIM_START_LATITUDE=41.311081
SIM_START_LONGITUDE=69.240562
SIM_START_HEADING=0
GPS_UPDATE_INTERVAL_SECONDS=2
MISSION_SIM_SPEED_MPS=1.2
MISSION_ARRIVAL_THRESHOLD_METERS=0.75
```

### End-to-end test flow

1. `backend/` ichida `cargo run`.
2. `admin-client/` ichida `npm run dev`.
3. `robot-client/` ichida `python main.py`.
4. Admin panelga kiring va robot kartasidan `Open controls` bosing.
5. `Claim` tugmasini bosing.
6. `Mission` sahifasiga o'ting, map ustida area tanlang va `Create mission` bosing.
7. Robot live waypoint olib simulated harakat qiladi, grid cell lar `visited` bo'lib boradi.
8. Admin sahifasida mission status, GeoJSON area, grid overlay, GPS va camera preview ni kuzating.

### Current MVP limits / TODO

- `TODO`: ROS 2 / Nav2 integratsiyasi
- `TODO`: LiDAR mapping va real obstacle classification
- `TODO`: real motor controller feedback
- `TODO`: PostGIS based grid generation
- `TODO`: MQTT transport support
