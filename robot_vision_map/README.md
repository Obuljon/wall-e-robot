# Robot Vision Map

Real-hardware stereo vision mapping stack for Ubuntu 24.04 with:

- `ROS 2 Jazzy` stereo image to `nav_msgs/OccupancyGrid`
- `FastAPI` WebSocket bridge for `/map`
- `React + TypeScript + Tailwind + shadcn-style` admin dashboard

## Why This Approach

This workspace uses a custom `OpenCV stereo -> local occupancy grid` pipeline instead of `rtabmap_ros` or a `depthimage_to_laserscan + SLAM` chain.

Why this is the best fit here:

- Your cameras already publish left/right ROS image topics.
- You asked for Python-first ROS nodes and low-latency updates.
- A local egocentric occupancy grid is enough for "what the robot sees right now".
- The bridge and UI need full grid data immediately, not only a navigation stack output.

Tradeoff:

- This is a realtime local map, not a loop-closed global SLAM map.
- If later you need persistent world mapping, relocalization, or pose graph optimization, `rtabmap_ros` is the natural next upgrade.

## Ubuntu 24.04 Distro Choice

Use `ROS 2 Jazzy` on Ubuntu 24.04.

Reason:

- The official ROS 2 Jazzy installation docs list `Ubuntu Noble (24.04)` as a supported platform.
- The ROS 2 Humble docs target `Ubuntu 22.04 (Jammy)` as the Tier 1 Ubuntu platform.

Official references:

- Jazzy install overview: https://docs.ros.org/en/jazzy/Installation.html
- Jazzy Ubuntu 24.04 binary install: https://docs.ros.org/en/jazzy/Installation/Alternatives/Ubuntu-Install-Binary.html
- Humble feature/platform page: https://docs.ros.org/en/humble/The-ROS2-Project/Features.html

## Project Layout

```text
robot_vision_map/
├── ros2_ws/
│   └── src/
│       ├── camera_mapper/
│       │   ├── camera_mapper/
│       │   │   ├── __init__.py
│       │   │   ├── map_publisher.py
│       │   │   └── stereo_to_map.py
│       │   ├── launch/
│       │   │   └── full_system.launch.py
│       │   ├── package.xml
│       │   └── setup.py
│       └── launch/
│           └── full_system.launch.py
├── bridge/
│   ├── main.py
│   └── requirements.txt
└── admin-ui/
    ├── src/
    │   ├── components/
    │   │   ├── Dashboard.tsx
    │   │   ├── MapCanvas.tsx
    │   │   ├── StatsPanel.tsx
    │   │   └── ui/
    │   ├── hooks/
    │   │   └── useRosMap.ts
    │   └── lib/
    └── package.json
```

## ROS Topics

Input:

- Left camera: `/camera/left/image_raw`
- Right camera: `/camera/right/image_raw`

Output:

- Occupancy grid: `/map`

Bridge endpoint:

- WebSocket: `ws://<robot-ip>:8000/ws/map`
- HTTP latest snapshot: `http://<robot-ip>:8000/api/map/latest`
- Health: `http://<robot-ip>:8000/health`

## Prerequisites

### 1. Install ROS 2 Jazzy

Follow the official Ubuntu 24.04 Jazzy instructions first.

### 2. Install ROS build tools

```bash
sudo apt update
sudo apt install python3-colcon-common-extensions python3-rosdep
```

If `rosdep` is not initialized yet:

```bash
sudo rosdep init
rosdep update
```

### 3. Install bridge Python deps in a ROS-visible venv

The bridge imports `rclpy`, so the cleanest option is a virtualenv with system ROS packages visible:

```bash
cd robot_vision_map/bridge
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Frontend runtime

Install `bun` if it is not already present.

## Build The ROS Package

```bash
source /opt/ros/jazzy/setup.bash
cd robot_vision_map/ros2_ws
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
source install/setup.bash
```

## Run Everything

### Option A: Single ROS launch for mapper + bridge

Activate the bridge virtualenv first if you installed FastAPI there:

```bash
cd robot_vision_map/bridge
source .venv/bin/activate
cd ../ros2_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch camera_mapper full_system.launch.py \
  left_topic:=/camera/left/image_raw \
  right_topic:=/camera/right/image_raw \
  baseline_m:=0.10
```

### Option B: Run mapper and bridge separately

Mapper:

```bash
cd robot_vision_map/ros2_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run camera_mapper stereo_to_map --ros-args \
  -p left_topic:=/camera/left/image_raw \
  -p right_topic:=/camera/right/image_raw \
  -p baseline_m:=0.10
```

Bridge:

```bash
cd robot_vision_map/bridge
source .venv/bin/activate
export MAP_BRIDGE_TOPIC=/map
export MAP_BRIDGE_HOST=0.0.0.0
export MAP_BRIDGE_PORT=8000
python main.py
```

## Run The Admin UI

```bash
cd robot_vision_map/admin-ui
cp .env.example .env
```

Set the robot IP inside `.env` if needed:

```env
VITE_MAP_WS_URL=ws://192.168.1.50:8000/ws/map
```

Then run:

```bash
bun install
bun run dev
```

The dev server binds to `0.0.0.0`, so the UI can be opened from another device on the same LAN.

## Occupancy Grid Data Exposed To The UI

Each WebSocket message contains:

- `resolution_m`
- `width_cells`
- `height_cells`
- `origin.x`
- `origin.y`
- `origin.theta`
- `occupied_cell_count`
- `free_cell_count`
- `unknown_cell_count`
- `coverage_percentage`
- `timestamp`
- `grid` as a full 2D array

Notes:

- `grid` is sent top-down for browser rendering convenience.
- Original ROS origin metadata is preserved separately in the `origin` object.

## Important Mapping Assumptions

The stereo mapper assumes:

- Cameras are horizontally aligned like human eyes.
- Left and right frames are time-synchronized well enough for disparity.
- The robot mainly needs a forward local obstacle map.

For the best result:

- Prefer rectified topics if you already have them, for example `/camera/left/image_rect` and `/camera/right/image_rect`.
- Set `baseline_m` to the actual optical-center distance between the two cameras.
- Tune `horizontal_fov_degrees`, `vertical_fov_degrees`, `camera_height_m`, and `camera_pitch_degrees`.

## Key ROS Parameters

`stereo_to_map` supports these main parameters:

- `left_topic`
- `right_topic`
- `map_topic`
- `map_frame_id`
- `baseline_m`
- `horizontal_fov_degrees`
- `vertical_fov_degrees`
- `camera_height_m`
- `camera_pitch_degrees`
- `map_radius_m`
- `resolution_m`
- `min_depth_m`
- `max_depth_m`
- `processing_width_px`
- `sample_step_px`

Example using rectified topics:

```bash
ros2 run camera_mapper stereo_to_map --ros-args \
  -p left_topic:=/camera/left/image_rect \
  -p right_topic:=/camera/right/image_rect \
  -p baseline_m:=0.085 \
  -p horizontal_fov_degrees:=70.0 \
  -p camera_height_m:=0.28 \
  -p camera_pitch_degrees:=12.0
```

## UI Features Included

- Real-time 2D map visualization on HTML5 canvas
- Black occupied cells, white free cells, gray unknown cells
- Live stats panel
- WebSocket refresh loop every 500 ms
- Zoom controls
- Drag-to-pan
- PNG export
- Connection state badge

## Known Limits

- This is a local occupancy map centered on the robot, not a persistent SLAM world model.
- If stereo images are not rectified, obstacle quality will drop.
- Highly textureless floors and reflective surfaces can produce sparse disparity.

## Recommended Next Upgrades

If you want to extend this stack later:

1. Publish camera calibration and rectified image topics upstream.
2. Fuse IMU and wheel odometry with the map.
3. Replace the local mapper with `rtabmap_ros` when you need global map persistence.
4. Add map recording or PNG/PGM/YAML export on the bridge side.
