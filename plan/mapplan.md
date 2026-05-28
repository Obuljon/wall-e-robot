# Ground Drone — 3D Mapping Loyihasi Rejasi

> **Maqsad:** Yerda harakatlanuvchi robot (ground drone) yordamida ROS 2 asosida
> front + back stereo kamera bilan kamida **5 m radius**da atrof-muhitni 3D map qilish.

---

## Texnologiyalar Stack

### OS va Runtime
| Komponent | Versiya | Izoh |
|---|---|---|
| Ubuntu | 24.04 LTS | ROS 2 Humble uchun rasmiy OS |
| ROS 2 | Humble Hawksbill | LTS, 2027 gacha support |
| Python | 3.10 | Launch fayllar va yordamchi skriptlar |
| CMake | 3.22+ | ROS 2 paket build |

### ROS 2 Paketlari
| Paket | Maqsad |
|---|---|
| `stereo_image_proc` | Disparity map + rektifikatsiya |
| `depth_image_proc` | Disparity → PointCloud2 |
| `image_proc` | Kamera undistortion |
| `camera_calibration` | Stereo kalibratsiya (offline) |
| `rtabmap_ros` | SLAM (loop closure, visual odom) |
| `octomap_server` | 3D occupancy grid (OctoMap) |
| `robot_localization` | EKF: IMU + wheel enc fusion |
| `tf2_ros` | Transform tree boshqaruvi |
| `pcl_ros` | Point cloud filtering va merge |
| `nav2_map_server` | 2D costmap eksport |
| `rviz2` | Vizualizatsiya |
| `rosbag2` | Ma'lumotlarni yozib olish |

### Asosiy C++/Python Kutubxonalar
| Kutubxona | Maqsad |
|---|---|
| OpenCV 4.x | Stereo matching, image qayta ishlash |
| PCL (Point Cloud Library) | 3D point cloud filter, voxelize |
| Eigen3 | Matritsa va transform hisoblash |
| OctoMap 1.9 | Octree asosida 3D map |
| OpenCV contrib (stereo) | SGBM disparity algoritmi |

---

## Hardware Konfiguratsiya

```
Robot chassis
│
├── Front stereo pair
│   ├── Left camera   → /front/left/image_raw
│   └── Right camera  → /front/right/image_raw
│   └── baseline: 120 mm (5 m uchun optimal)
│
├── Back stereo pair
│   ├── Left camera   → /back/left/image_raw
│   └── Right camera  → /back/right/image_raw
│   └── baseline: 120 mm
│
├── IMU (MPU-6050 yoki ichki)
│   └── /imu/data
│
├── Wheel encoders (ikkala g'ildirak)
│   └── /odom (raw)
│
└── Bortovoy kompyuter
    └── Orange Pi 5 yoki Raspberry Pi 4 (4GB+)
```

### TF Frame daraxti
```
map
 └── odom
      └── base_link
           ├── front_left_cam_optical   [x=+0.20, y=+0.06, z=0.10]
           ├── front_right_cam_optical  [x=+0.20, y=-0.06, z=0.10]
           ├── back_left_cam_optical    [x=-0.20, y=+0.06, z=0.10, yaw=π]
           ├── back_right_cam_optical   [x=-0.20, y=-0.06, z=0.10, yaw=π]
           └── imu_link                 [x=0, y=0, z=0.05]
```

---

## Loyiha Papka Strukturasi

```
ground_drone_mapping/
│
├── src/
│   ├── drone_bringup/               # Launch fayllar
│   │   ├── launch/
│   │   │   ├── stereo_cameras.launch.py     # Kamera drayverlar
│   │   │   ├── stereo_proc.launch.py        # Disparity + PointCloud
│   │   │   ├── odometry.launch.py           # EKF fusion
│   │   │   ├── slam.launch.py               # RTAB-Map
│   │   │   ├── octomap.launch.py            # 3D map server
│   │   │   └── full_mapping.launch.py       # Barchasi birgalikda
│   │   ├── config/
│   │   │   ├── ekf_config.yaml              # EKF parametrlari
│   │   │   ├── rtabmap_config.yaml          # SLAM parametrlari
│   │   │   ├── octomap_config.yaml          # OctoMap parametrlari
│   │   │   └── rviz_mapping.rviz            # RViz2 konfiguratsiya
│   │   ├── urdf/
│   │   │   └── drone.urdf.xacro             # Robot modeli
│   │   └── CMakeLists.txt
│   │
│   ├── drone_stereo/                # Stereo qayta ishlash nodi
│   │   ├── src/
│   │   │   ├── stereo_sync_node.cpp         # Front+Back sync
│   │   │   └── pointcloud_merge_node.cpp    # PC merge
│   │   ├── include/drone_stereo/
│   │   ├── CMakeLists.txt
│   │   └── package.xml
│   │
│   ├── drone_mapping/               # Map yaratish mantiq
│   │   ├── src/
│   │   │   ├── map_saver_node.cpp           # .bt / .pcd saqlash
│   │   │   └── coverage_checker_node.cpp    # 5m radius monitoring
│   │   ├── scripts/
│   │   │   ├── calibration_check.py         # Kalibratsiya tekshirish
│   │   │   └── map_stats.py                 # Map statistika
│   │   ├── CMakeLists.txt
│   │   └── package.xml
│   │
│   └── drone_description/           # URDF, mesh fayllar
│       ├── urdf/
│       ├── meshes/
│       └── CMakeLists.txt
│
├── maps/                            # Saqlangan xaritalar
│   ├── *.bt                         # OctoMap binary
│   └── *.pcd                        # Point cloud
│
├── calibration/                     # Kalibratsiya natijalari
│   ├── front_left.yaml
│   ├── front_right.yaml
│   ├── back_left.yaml
│   └── back_right.yaml
│
├── docker/
│   └── Dockerfile                   # Reproducible environment
│
├── docs/
│   └── wiring_diagram.md
│
└── README.md
```

---

## Bosqichli Amalga Oshirish Rejasi

### Bosqich 1 — Muhit tayyorlash (1-2 kun)
```bash
# ROS 2 Humble o'rnatish
sudo apt install ros-humble-desktop

# Kerakli paketlar
sudo apt install \
  ros-humble-stereo-image-proc \
  ros-humble-depth-image-proc \
  ros-humble-rtabmap-ros \
  ros-humble-octomap-server \
  ros-humble-robot-localization \
  ros-humble-pcl-ros \
  ros-humble-image-pipeline \
  ros-humble-camera-calibration

# Workspace yaratish
mkdir -p ~/drone_ws/src
cd ~/drone_ws/src
# Paketlarni yaratish
```

**Muvaffaqiyat mezoni:** `ros2 topic list` ishlaydi, barcha paketlar topiladi.

---

### Bosqich 2 — Kamera drayverlari (2-3 kun)
**Fayl:** `drone_bringup/launch/stereo_cameras.launch.py`

```python
# Har bir kamera uchun v4l2_camera nodi
# /front/left, /front/right, /back/left, /back/right namespacelar
# camera_info_url → calibration/*.yaml
```

**Asosiy topiclar tekshirish:**
```bash
ros2 topic echo /front/left/image_raw
ros2 topic hz /front/left/image_raw  # 30 Hz bo'lishi kerak
```

**Muvaffaqiyat mezoni:** 4 ta kamera 30 FPS da ishlaydi.

---

### Bosqich 3 — Stereo Kalibratsiya (1 kun)
```bash
# 8x6 checkerboard, har 25mm kvadrat
# Har juft uchun 40-50 ta yaxshi rasm

ros2 run camera_calibration cameracalibrator \
  --size 8x6 --square 0.025 \
  --ros-args \
  -r left:=/front/left/image_raw \
  -r right:=/front/right/image_raw
```

**Saqlanadigan fayllar:** `calibration/front_stereo.yaml`

**Muvaffaqiyat mezoni:** Reprojection error < 0.5 px.

---

### Bosqich 4 — Stereo Qayta Ishlash (2-3 kun)
**Fayl:** `drone_bringup/launch/stereo_proc.launch.py`

```
stereo_image_proc nodi:
  /front/left/image_raw  ──┐
  /front/right/image_raw ──┤→ /front/disparity → /front/points2
  camera_info            ──┘

  /back/left/image_raw   ──┐
  /back/right/image_raw  ──┤→ /back/disparity  → /back/points2
  camera_info            ──┘
```

**SGBM parametrlari (`rtabmap_config.yaml`):**
```yaml
Stereo/MinDisparity: 1
Stereo/MaxDisparity: 128
Stereo/BlockSize: 15
Stereo/UniquenessRatio: 10
```

**Muvaffaqiyat mezoni:** RViz2 da disparity image ko'rinadi, point cloud chiqadi.

---

### Bosqich 5 — Odometriya (2 kun)
**Fayl:** `drone_bringup/config/ekf_config.yaml`

```yaml
# EKF Fusion: wheel encoders + IMU
ekf_filter_node:
  frequency: 50
  sensor_timeout: 0.1
  two_d_mode: false          # 3D mode (robot tepalikda ham)
  odom0: /odom/wheels        # wheel encoder
  imu0: /imu/data            # IMU
  odom0_config: [true, true, false,
                 false, false, true,
                 true, true, false,
                 false, false, true,
                 false, false, false]
```

**Muvaffaqiyat mezoni:** `/odom` topic 50 Hz, drift minimal.

---

### Bosqich 6 — Point Cloud Merge (1-2 kun)
**Fayl:** `drone_stereo/src/pointcloud_merge_node.cpp`

```cpp
// message_filters::Synchronizer bilan
// /front/points2 + /back/points2 → /combined/points2
// PCL voxel filtr: leaf_size = 0.05m
// Pass-through filtr: z = [-0.3, 2.5]
// Statistical outlier removal: k=50, stddev=1.0
```

**Muvaffaqiyat mezoni:** `/combined/points2` front+back nuqtalarni birlashtiradi.

---

### Bosqich 7 — RTAB-Map SLAM (3-4 kun)
**Fayl:** `drone_bringup/config/rtabmap_config.yaml`

```yaml
Rtabmap/DetectionRate: 1
Rtabmap/TimeThr: 0
Mem/STMSize: 30
Grid/RangeMax: 6.0          # 6 m (5 m radius uchun)
Grid/CellSize: 0.05
Grid/MaxGroundAngle: 45
Grid/NormalsSegmentation: true
Vis/MinInliers: 15
Optimizer/Strategy: 1       # g2o
```

**Chiqadigan topiclar:**
```
/rtabmap/cloud_map           # Dense 3D point cloud
/rtabmap/grid_map            # 2D occupancy map
/rtabmap/odom                # Visual odometry
/tf (map → odom)             # Loop closure dan keyin
```

**Muvaffaqiyat mezoni:** Loop closure ishlaydi, drift kompensatsiya qilinadi.

---

### Bosqich 8 — OctoMap (1-2 kun)
**Fayl:** `drone_bringup/config/octomap_config.yaml`

```yaml
octomap_server_node:
  resolution: 0.05              # 5 cm voxel
  frame_id: map
  sensor_model/max_range: 6.0   # 6 m max
  sensor_model/hit:  0.7
  sensor_model/miss: 0.4
  sensor_model/min:  0.12
  sensor_model/max:  0.97
  occupancy_min_z: -0.5         # Chuqurlar uchun
  occupancy_max_z:  2.5
  filter_ground: true
  ground_filter/distance: 0.04
  ground_filter/angle: 0.15
  compress_map: true
```

**Chiqadigan topiclar:**
```
/octomap_binary     # Compressed .bt format
/octomap_full       # To'liq probabilistic
/occupied_cells_vis # RViz uchun marker
/free_cells_vis     # Bo'sh maydon
```

**Muvaffaqiyat mezoni:** RViz2 da 5 m radius to'liq colored 3D map ko'rinadi.

---

### Bosqich 9 — Map Saqlash (1 kun)
**Fayl:** `drone_mapping/src/map_saver_node.cpp`

```bash
# OctoMap saqlash
ros2 run octomap_server octomap_saver_node \
  --ros-args -p filename:=maps/my_map.bt

# Point cloud saqlash
ros2 run pcl_ros pcd_io_node \
  --ros-args -p filename:=maps/my_map.pcd

# Rosbag yozib olish (keyingi tahlil uchun)
ros2 bag record \
  /combined/points2 \
  /rtabmap/cloud_map \
  /octomap_binary \
  /tf /tf_static \
  -o maps/session_$(date +%Y%m%d_%H%M)
```

---

## ROS 2 Topic Xaritasi (To'liq)

```
KAMERALAR
/front/left/image_raw        sensor_msgs/Image
/front/right/image_raw       sensor_msgs/Image
/front/left/camera_info      sensor_msgs/CameraInfo
/front/right/camera_info     sensor_msgs/CameraInfo
/back/left/image_raw         sensor_msgs/Image
/back/right/image_raw        sensor_msgs/Image

DISPARITY
/front/disparity             stereo_msgs/DisparityImage
/back/disparity              stereo_msgs/DisparityImage

POINT CLOUD
/front/points2               sensor_msgs/PointCloud2
/back/points2                sensor_msgs/PointCloud2
/combined/points2            sensor_msgs/PointCloud2   ← merge

ODOMETRIYA
/imu/data                    sensor_msgs/Imu
/odom/wheels                 nav_msgs/Odometry
/odom                        nav_msgs/Odometry         ← EKF

SLAM
/rtabmap/cloud_map           sensor_msgs/PointCloud2
/rtabmap/grid_map            nav_msgs/OccupancyGrid
/rtabmap/odom                nav_msgs/Odometry

3D MAP
/octomap_binary              octomap_msgs/Octomap
/octomap_full                octomap_msgs/Octomap
/occupied_cells_vis          visualization_msgs/MarkerArray
```

---

## Muhim Konfiguratsiya Parametrlari

### Stereo — 5 m uchun optimal
```yaml
baseline:          0.12       # 12 cm (ko'zlar orasidagi masofa)
focal_length:      600        # piksel (kamerangga qarab o'zgaradi)
image_width:       1280
image_height:      720
fps:               30
max_depth:         6.0        # metr
min_depth:         0.3        # metr
```

### PCL Filtr
```yaml
voxel_leaf_size:   0.05       # 5 cm — map aniqligi
z_min:            -0.50       # Chuqurlar
z_max:             2.50       # Balandlik
sor_k_neighbors:   50
sor_std_dev:       1.0
```

### OctoMap
```yaml
resolution:        0.05       # 5 cm voxel
max_range:         6.0        # 6 m (5 m radius uchun)
min_z:            -0.50
max_z:             2.50
```

---

## Kalibratsiya Checklist

Coding boshlashdan oldin bajarish kerak:

- [ ] Checkerboard chop etish (8×6, har kvadrat 25mm)
- [ ] `/front` stereo juft kalibratsiya — reprojection < 0.5 px
- [ ] `/back` stereo juft kalibratsiya — reprojection < 0.5 px
- [ ] Front-Back kameralar orasidagi transform o'lchash (ruler bilan)
- [ ] IMU gravity alignment tekshirish
- [ ] Wheel encoder tick/meter kalibrlash

---

## Build va Run

```bash
# Build
cd ~/drone_ws
colcon build --symlink-install --packages-select \
  drone_bringup drone_stereo drone_mapping drone_description
source install/setup.bash

# Faqat mapping ishga tushirish
ros2 launch drone_bringup full_mapping.launch.py

# Alohida komponentlar debug uchun
ros2 launch drone_bringup stereo_cameras.launch.py
ros2 launch drone_bringup stereo_proc.launch.py
ros2 launch drone_bringup slam.launch.py

# Map saqlash
ros2 run drone_mapping map_saver_node
```

---

## Test Senariylari

| Ssenariy | Maqsad | Muvaffaqiyat mezoni |
|---|---|---|
| Statik test | Kamera va disparity tekshirish | Point cloud RViz2 da ko'rinadi |
| 1 m × 1 m kvadrat | Odometriya aniqligi | Drift < 5 cm |
| 5 m × 5 m maydon | To'liq mapping | OctoMap to'liq to'ladi |
| Loop closure | RTAB-Map | Xarita drift qilmaydi |
| To'siq oldida | Occupied voxel | Qizil voxel ko'rinadi |

---

## Muammolar va Yechimlar

| Muammo | Sabab | Yechim |
|---|---|---|
| Disparity bo'sh | Kalibratsiya yomon | Recalibrate, reprojection < 0.5 px |
| Point cloud siyrak | Texture yo'q (tekis devor) | Yoritish yoki texture qo'shish |
| Map drift | IMU yo'q yoki EKF noto'g'ri | `ekf_config.yaml` covariance sozlash |
| CPU 100% | Barcha node bir vaqtda | Kompyuter almashtirish yoki fps pasaytirish |
| Sync xatosi | Kameralar bir vaqtda chiqmayapti | Hardware trigger yoki `message_filters::ApproximateTime` |

---

## Keyingi Bosqich (Map tayyor bo'lgach)

```
3D Map (OctoMap)
      │
      ├── Nav2 integration    → autonomous navigation
      ├── Obstacle detection  → occupied voxel analysis
      ├── Hole detection      → z < ground_level voxels
      └── Safe zone map       → free voxels → drivable area
```

---

*Loyiha: Ground Drone 3D Mapping | ROS 2 Humble | Stereo Camera*
*Yaratilgan: 2026*
