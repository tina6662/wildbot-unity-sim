"""開發工具：依序開到指定位姿 (x,z,航向度) 並存相機畫面。用法: snap.py 前綴 "a1,a2,g" x,z,deg ..."""
import math
import sys

from nav import default_data_dir
from session import session

prefix, arm, *stops = sys.argv[1:]
with session("snap", wait=60) as robot:
    robot.link.arm(*map(float, arm.split(",")))
    for i, s in enumerate(stops):
        x, z, deg = map(float, s.split(","))
        ok = robot.go_to((x, z), heading=math.radians(deg), tol=0.03)
        robot.sense()
        name = f"{prefix}_{i}.jpg"
        (default_data_dir() / name).write_bytes(robot.link.jpeg())
        robot.say(f"{name} ok={ok} pose={[round(v, 3) for v in robot.pose]}")
