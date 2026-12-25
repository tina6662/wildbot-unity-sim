"""任務三：導航到門前 → 相機找門把 → 由上往下壓 → 推門 → LiDAR 確認門已開。"""
import math

import numpy as np

import vision
from field import HANDLE
from nav import compose, default_data_dir
from robot import scan_to_points, wrap
from session import parse_wait, session

SOUTH = -math.pi / 2
KNOB_HEIGHT = 0.158
ARM_LOOK = (0, 120, 0)        # 手臂收高，不擋相機
ARM_ABOVE = (30, 150, 0)      # 爪尖在車前 0.15~0.23 m、離地 0.23 m，位於門把上方
ARM_PRESS = (80, 150, 0)      # 往下壓到離地約 0.08 m
PRESS_DISTANCE = 0.21         # 壓門把時旋鈕在 P 前方的距離
OPEN_GAIN = 0.12              # 門板位置的 LiDAR 距離增加這麼多才算推開


def see_knob(robot, tries=6):
    """多張影像取中位數，回傳旋鈕的世界座標。"""
    seen = []
    for _ in range(tries):
        pose = robot.sense()
        jpeg = robot.link.jpeg()
        hit = vision.find_knob(vision.decode(jpeg))
        rel = vision.locate(hit[0], hit[1], KNOB_HEIGHT) if hit else None
        if rel:
            seen.append(compose(pose, (*rel, 0.0))[:2])
    if len(seen) < tries // 2:
        return None
    (default_data_dir() / "task3_knob.jpg").write_bytes(jpeg)
    return np.median(seen, axis=0)


def door_plane(robot):
    """門洞範圍內最近的 LiDAR 點，換算成世界 z；門被推開後會往南移。"""
    x, z, th = robot.sense()
    c, s = math.cos(th), math.sin(th)
    p = scan_to_points(robot.scan)
    wx, wz = x + c * p[:, 0] - s * p[:, 1], z + s * p[:, 0] + c * p[:, 1]
    k = (wx > 0.05) & (wx < 0.25) & (wz < -1.95)     # 靠門把那一側（遠離鉸鏈）
    return float(np.median(wz[k])) if k.any() else None


def run(robot):
    robot.state = "前往門前"
    robot.link.arm_send(*ARM_LOOK)
    if not robot.go_to((HANDLE[0], -1.45), heading=SOUTH, tol=0.03):
        return False
    closed = door_plane(robot)

    robot.state = "辨識門把"
    knob = see_knob(robot)
    if knob is None:
        robot.say("看不到門把")
        return False
    robot.say(f"門把在 ({knob[0]:.3f}, {knob[1]:.3f})，門板 z={closed}")

    for attempt in range(3):
        robot.state = f"對準門把 {attempt + 1}"
        robot.link.arm(*ARM_LOOK)
        robot.go_to((knob[0], knob[1] + 0.50), heading=SOUTH, tol=0.015, speed=0.2)
        knob_now = see_knob(robot)
        knob = knob if knob_now is None else knob_now
        x, z, _ = robot.pose
        robot.turn_to(math.atan2(knob[1] - z, knob[0] - x), tol=math.radians(0.8))
        robot.link.arm(*ARM_ABOVE)
        robot.straight(math.hypot(knob[0] - x, knob[1] - z) - PRESS_DISTANCE, 0.10, stall=2.0)
        robot.say(f"旋鈕相對車頭 前 {math.hypot(knob[0] - robot.pose[0], knob[1] - robot.pose[1]):.3f} m")

        robot.state = "壓下門把"
        angles = robot.link.arm(*ARM_PRESS)
        robot.say(f"手臂實際角度 {[round(a) for a in angles]}")

        robot.state = "推門"
        robot.straight(0.40, 0.15, heading=SOUTH, stall=2.0)
        now = door_plane(robot)
        robot.say(f"門板位置 {closed} → {now}")
        if closed is not None and (now is None or now < closed - OPEN_GAIN):
            robot.say("門已推開")
            return True
        robot.straight(-0.45, 0.15, heading=SOUTH, stall=2.0)
    robot.say("三次都沒有推開")
    return False


def main():
    wait = parse_wait(__doc__)
    with session("task3", wait=wait) as robot:
        ok = run(robot)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
