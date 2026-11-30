"""Frontera de hardware virtual: WebSocket V2 hacia tópicos crudos de ROS 2."""
from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
from queue import Empty, Queue
import threading
import time

from ament_index_python.packages import get_package_share_directory
from builtin_interfaces.msg import Time
from rclpy.clock import Clock as RclClock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
import rclpy
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState, LaserScan
from std_msgs.msg import String
from virtual_robot_interfaces.msg import EncoderRaw
from websockets import connect
import yaml


VISUAL_KEYS = {"name", "color_rgba", "chassis_shape", "chassis_diameter_m",
               "chassis_length_m", "chassis_width_m", "chassis_height_m", "lidar_xyz_m"}
PHYSICAL_BASELINE = {"wheel_radius_m": 0.0325, "wheel_separation_m": 0.15,
                     "encoder_ticks_per_rev": 4096}


def ros_stamp(seconds: float) -> Time:
    nanoseconds = round(seconds * 1_000_000_000)
    return Time(sec=nanoseconds // 1_000_000_000,
                nanosec=nanoseconds % 1_000_000_000)


def visual_from_yaml(path: str) -> dict:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("robot_config_path debe contener un mapa YAML")
    for name, baseline in PHYSICAL_BASELINE.items():
        if name in config and config[name] != baseline:
            raise ValueError(f"{name} difiere del modelo físico V0.1 ({baseline})")
    return {key: config[key] for key in VISUAL_KEYS if key in config}


class Connection(Node):
    def __init__(self):
        super().__init__("virtual_robot_connection")
        default_yaml = str(Path(get_package_share_directory("virtual_robot_connection"))
                           / "config/robot.yaml")
        for name, value in (("server_host", "127.0.0.1"), ("server_port", 8765),
                            ("participant_name", "docente01"),
                            ("robot_config_path", default_yaml),
                            ("command_hz", 20.0), ("wheel_command_timeout_s", 0.4)):
            self.declare_parameter(name, value)
        self.visual = visual_from_yaml(self.get_parameter("robot_config_path").value)
        self.incoming = Queue(maxsize=5)
        self.shutdown_event = threading.Event()
        self.command_lock = threading.Lock()
        self.latest_wheel = (0.0, 0.0)
        self.last_wheel = 0.0
        self.last_sim_time = None
        self.clock_pub = self.create_publisher(
            Clock, "/clock", QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE))
        self.status_pub = self.create_publisher(String, "/robot/status", 10)
        self.lidar_pub = self.create_publisher(LaserScan, "/hw/lidar_raw", qos_profile_sensor_data)
        self.encoder_pub = self.create_publisher(EncoderRaw, "/hw/encoder_raw", 10)
        self.create_subscription(JointState, "/hw/wheel_cmd", self.on_wheel, 10)
        self.create_timer(0.02, self.publish_pending,
                          clock=RclClock(clock_type=ClockType.STEADY_TIME))
        self.worker = threading.Thread(target=lambda: asyncio.run(self.network()), daemon=True)
        self.worker.start()

    def param(self, name):
        return self.get_parameter(name).value

    def on_wheel(self, message: JointState):
        if message.name != ["left_wheel_joint", "right_wheel_joint"] or len(message.velocity) != 2:
            self.get_logger().warning("/hw/wheel_cmd requiere nombres izquierdo, derecho y dos velocidades")
            return
        values = tuple(float(value) for value in message.velocity)
        if not all(math.isfinite(value) for value in values):
            self.get_logger().warning("Velocidad de rueda no finita")
            return
        with self.command_lock:
            self.latest_wheel, self.last_wheel = values, time.monotonic()

    def enqueue(self, item):
        if self.incoming.full():
            try:
                self.incoming.get_nowait()
            except Empty:
                pass
        self.incoming.put_nowait(item)

    async def network(self):
        uri = f"ws://{self.param('server_host')}:{self.param('server_port')}"
        token = None
        while not self.shutdown_event.is_set():
            try:
                async with connect(uri, max_size=2_000_000, ping_interval=10) as ws:
                    join = {"type": "join", "protocol_version": 2,
                            "participant_name": self.param("participant_name"),
                            "robot_config": self.visual}
                    if token:
                        join["session_token"] = token
                    await ws.send(json.dumps(join))
                    welcome = json.loads(await ws.recv())
                    if welcome.get("type") != "welcome" or welcome.get("protocol_version") != 2:
                        raise RuntimeError(f"Ingreso rechazado: {welcome}")
                    token = welcome["session_token"]
                    self.enqueue(("status", f"conectado:{welcome['robot_id']}"))
                    sender = asyncio.create_task(self.send_wheels(ws))
                    try:
                        async for raw in ws:
                            message = json.loads(raw)
                            if message.get("type") == "telemetry":
                                self.enqueue(("telemetry", message))
                            elif message.get("type") == "error":
                                self.enqueue(("status", f"error:{message.get('code')}"))
                            if self.shutdown_event.is_set():
                                await ws.send(json.dumps({"type": "leave"}))
                                break
                    finally:
                        sender.cancel()
                        await asyncio.gather(sender, return_exceptions=True)
            except Exception as exc:
                self.enqueue(("status", f"desconectado:{exc}"))
            if not self.shutdown_event.is_set():
                await asyncio.sleep(2)

    async def send_wheels(self, ws):
        period = 1 / float(self.param("command_hz"))
        timeout = float(self.param("wheel_command_timeout_s"))
        active = False
        while not self.shutdown_event.is_set():
            with self.command_lock:
                fresh = time.monotonic() - self.last_wheel < timeout
                wheel = self.latest_wheel if fresh else (0.0, 0.0)
            if fresh or active:
                await ws.send(json.dumps({"type": "wheel_cmd", "left_rad_s": wheel[0],
                                          "right_rad_s": wheel[1]}))
            active = fresh
            await asyncio.sleep(period)

    def publish_pending(self):
        while True:
            try:
                kind, value = self.incoming.get_nowait()
            except Empty:
                return
            if kind == "status":
                self.status_pub.publish(String(data=value))
                continue
            seconds = float(value["sim_time"])
            if self.last_sim_time is not None and seconds < self.last_sim_time:
                self.status_pub.publish(String(data="simulation_reset"))
            self.last_sim_time = seconds
            stamp = ros_stamp(seconds)
            self.clock_pub.publish(Clock(clock=stamp))
            encoder = EncoderRaw()
            encoder.header.stamp, encoder.header.frame_id = stamp, "base_link"
            encoder.position_rad = [float(x) for x in value["wheel_position_rad"]]
            encoder.velocity_rad_s = [float(x) for x in value["wheel_velocity_rad_s"]]
            encoder.ticks = [int(x) for x in value["encoder_ticks"]]
            self.encoder_pub.publish(encoder)
            ranges = value.get("lidar_ranges_m")
            if ranges is not None:
                meta = value["lidar"]
                scan = LaserScan()
                scan.header.stamp, scan.header.frame_id = stamp, "laser_link"
                scan.angle_min = float(meta["angle_min_rad"])
                scan.angle_increment = float(meta["angle_increment_rad"])
                scan.angle_max = scan.angle_min + (len(ranges) - 1) * scan.angle_increment
                scan.scan_time = float(meta["scan_time_s"])
                scan.range_min = float(meta["range_min_m"])
                scan.range_max = float(meta["range_max_m"])
                scan.ranges = [math.inf if x is None else float(x) for x in ranges]
                self.lidar_pub.publish(scan)

    def destroy_node(self):
        self.shutdown_event.set()
        self.worker.join(timeout=3)
        return super().destroy_node()


def main():
    rclpy.init()
    node = Connection()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
