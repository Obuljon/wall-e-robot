from glob import glob
from pathlib import Path

from setuptools import find_packages, setup


package_name = "camera_mapper"
package_root = Path(__file__).resolve().parent
project_root = package_root.parents[3]
bridge_root = project_root / "bridge"


setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        (
            "share/ament_index/resource_index/packages",
            [f"resource/{package_name}"],
        ),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
        (
            f"share/{package_name}/bridge",
            [
                str(bridge_root / "main.py"),
                str(bridge_root / "requirements.txt"),
            ],
        ),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="OpenAI Codex",
    maintainer_email="dev@example.com",
    description="ROS 2 stereo camera mapper that publishes a local occupancy grid.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "stereo_to_map = camera_mapper.stereo_to_map:main",
        ],
    },
)
