# Drone System ROS2 Refactor

This package refactors the existing single-process drone workflow into three independent ROS2 nodes that communicate only through topics:

- `bottle_detector_node.py`
- `map_builder_node.py`
- `mission_controller_node.py`

The architecture follows a strict pub/sub split:

- Bottle detection publishes JSON detection events to `/detections/plastic_bottle`
- Map building publishes `nav_msgs/OccupancyGrid` to `/local_map/occupancy_grid`
- Mission control subscribes to both and is the only node that publishes `/drone/cmd_vel`

## Package Layout

- `drone_system/drone_system/bottle_detector_node.py`
- `drone_system/drone_system/map_builder_node.py`
- `drone_system/drone_system/mission_controller_node.py`
- `drone_system/launch/drone_system.launch.py`
- `drone_system/config/config.yaml`

## Topics

- Camera input: `/camera/image_raw`
- Detection output: `/detections/plastic_bottle`
- Scan input: `/scan`
- Point cloud input: `/pointcloud`
- Map output: `/local_map/occupancy_grid`
- Drone command output: `/drone/cmd_vel`

## Detection Message Format

The bottle detector publishes `std_msgs/String` with a JSON payload:

```json
{
  "detected": true,
  "confidence": 0.92,
  "bbox": [120, 80, 64, 144],
  "timestamp": 1714672031.514
}
```

This keeps the transport ROS2-native while preserving the exact shared data shape requested for detections.

## Prerequisites

1. Source your ROS2 installation:

```bash
source /opt/ros/$ROS_DISTRO/setup.bash
```

2. Install Python/OpenCV dependencies if they are not already available in your ROS2 environment.

3. The package installs the existing MobileNet-SSD model files from `robot-client/models/` into the ROS2 package share directory during build.

## Build

From the repository root:

```bash
colcon build --packages-select drone_system --symlink-install
source install/setup.bash
```

## Run All Nodes Together

```bash
ros2 launch drone_system drone_system.launch.py
```

## Run Each Node Separately

Bottle detector:

```bash
ros2 run drone_system bottle_detector_node --ros-args --params-file $(ros2 pkg prefix drone_system)/share/drone_system/config/config.yaml
```

Map builder:

```bash
ros2 run drone_system map_builder_node --ros-args --params-file $(ros2 pkg prefix drone_system)/share/drone_system/config/config.yaml
```

Mission controller:

```bash
ros2 run drone_system mission_controller_node --ros-args --params-file $(ros2 pkg prefix drone_system)/share/drone_system/config/config.yaml
```

## Behavior Summary

### 1. Bottle Detection Node

- Subscribes to `/camera/image_raw`
- Runs the existing AI detector against each frame
- Publishes a bottle-only detection message
- Contains no navigation or mapping logic

### 2. Map Builder Node

- Subscribes to `LaserScan` or `PointCloud2` input
- Builds a local 2D occupancy grid covering a 5-meter radius
- Publishes `nav_msgs/OccupancyGrid`
- Contains no detection or flight logic

### 3. Mission Controller Node

- Subscribes to bottle detections and occupancy grid updates
- Runs the mission state machine:
  - `IDLE`
  - `SEARCHING`
  - `APPROACHING_BOTTLE`
  - `AVOIDING_OBSTACLE`
- Publishes `geometry_msgs/Twist` to `/drone/cmd_vel`

Decision policy:

- If a fresh bottle detection exists, the controller steers toward the bottle using bbox center/size
- If an obstacle blocks the forward path, the controller switches to avoidance behavior
- If no bottle is detected, the controller enters search/patrol mode using occupancy-grid clearance

## Configuration

All tunable parameters live in `config/config.yaml`.

Common parameters you will likely tune first:

- `camera_topic`
- `sensor_source`
- `scan_topic`
- `pointcloud_topic`
- `map_radius_m`
- `resolution_m`
- `search_forward_speed_m_s`
- `approach_forward_speed_m_s`
- `obstacle_stop_distance_m`
- `avoid_turn_speed_rad_s`

## Notes

- The detector uses the repo's existing MobileNet-SSD bottle model, which satisfies the "YOLO or existing AI model" requirement.
- The map builder is intentionally stateless: each incoming scan/point cloud generates a fresh local occupancy map.
- No node directly imports or calls another node's logic; all coordination is done via ROS2 topics.
