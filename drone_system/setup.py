from glob import glob
from pathlib import Path

from setuptools import find_packages, setup


package_name = "drone_system"
package_root = Path(__file__).parent
repo_root = package_root.parent


setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (
            f"share/{package_name}/launch",
            glob(str(package_root / "launch" / "*.launch.py")),
        ),
        (
            f"share/{package_name}/config",
            glob(str(package_root / "config" / "*.yaml")),
        ),
        (
            f"share/{package_name}/models",
            [
                str(repo_root / "robot-client" / "models" / "deploy.prototxt"),
                str(repo_root / "robot-client" / "models" / "mobilenet_iter_73000.caffemodel"),
            ],
        ),
        (f"share/{package_name}", ["README.md"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="OpenAI Codex",
    maintainer_email="dev@example.com",
    description="Three-node ROS2 drone system for bottle detection, local mapping, and mission control.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "bottle_detector_node = drone_system.bottle_detector_node:main",
            "map_builder_node = drone_system.map_builder_node:main",
            "mission_controller_node = drone_system.mission_controller_node:main",
        ],
    },
)
