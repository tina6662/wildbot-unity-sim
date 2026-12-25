"""任務一：相機找到熊貓 → 靠近 → 夾起 → 帶回藍色起始區放下。"""
import math

import numpy as np

import vision
from field import HOME_CENTER, in_home
from nav import compose, default_data_dir
from session import parse_wait, session

BODY_HEIGHT = 0.026           # 紫色身體中心的等效離地高 (由不同距離的影像校正)
ARM_LOOK = (0, 120, 60)       # 手臂收高，不擋相機
ARM_LOW = (90, 150, 60)       # 爪子張開、放低：爪尖在 P 前方 0.18~0.25 m、離地 0.05~0.09 m
ARM_GRIP = (90, 150, -40)     # 夾緊
ARM_CARRY = (30, 150, -40)    # 夾著抬高
STANDOFF = 0.42               # 放低手臂前與熊貓的距離
GRIP_DISTANCE = 0.225         # 夾取時熊貓中心在 P 前方的距離
FINAL_HEADING = math.pi / 2   # 回家後車頭朝北，熊貓落在藍色區內
FINAL_P = (HOME_CENTER[0], HOME_CENTER[1] - 0.05)


def see_panda(robot, near=None, tries=6):
    """多張影像取中位數，回傳最近一隻地面熊貓的世界座標；near 指定時只接受同一隻。"""
    seen, jpeg = [], None
    for _ in range(tries):
        pose = robot.sense()
        jpeg = robot.link.jpeg()
        options = []
        for u, v, _, _, area in vision.find_pandas(vision.decode(jpeg)):
            rel = vision.locate(u, v, BODY_HEIGHT)
            if rel is None:
                continue
            d = math.hypot(*rel)
            if d > 1.3 or not 80 < area * d * d < 600:      # 大小要和距離相符
                continue
            p = compose(pose, (*rel, 0.0))[:2]
            if near is None or math.hypot(p[0] - near[0], p[1] - near[1]) < 0.12:
                options.append((d, p))
        if options:
            seen.append(min(options, key=lambda o: o[0])[1])
    if len(seen) < tries // 2:
        return None
    (default_data_dir() / "task1_panda.jpg").write_bytes(jpeg)
    return np.median(seen, axis=0)


def face(robot, target):
    x, z, _ = robot.pose
    robot.turn_to(math.atan2(target[1] - z, target[0] - x), tol=math.radians(0.8))
    return math.hypot(target[0] - robot.pose[0], target[1] - robot.pose[1])


def grab(robot, panda):
    """靠近、夾緊、抬起並後退，回傳是否夾住。"""
    robot.straight(face(robot, panda) - STANDOFF, 0.15, stall=2.0)
    again = see_panda(robot, near=panda)
    if again is None:
        robot.say("靠近後看不到熊貓")
        return False
    distance = face(robot, again)
    robot.say(f"熊貓在 ({again[0]:.3f}, {again[1]:.3f})，距離 {distance:.3f} m")
    robot.link.arm(*ARM_LOW)
    robot.straight(distance - GRIP_DISTANCE, 0.08, stall=2.0)
    robot.state = "夾取"
    robot.link.arm(*ARM_GRIP)
    robot.link.arm(*ARM_CARRY)
    before = in_jaws(robot, "task1_lifted.jpg")
    robot.straight(-0.25, 0.15, stall=2.0)
    after = in_jaws(robot, "task1_backed.jpg")
    held = before is not None and after is not None and math.dist(before[:2], after[:2]) < 20
    robot.say(f"抬起 {before} → 後退 {after}，{'已夾住' if held else '沒有夾到'}")
    return held


def in_jaws(robot, name):
    """抬起後最大的紫色區塊 (u, v, 面積)。夾住的熊貓跟著車走，後退後位置不變；地上的會移動。"""
    robot.sense()
    jpeg = robot.link.jpeg()
    (default_data_dir() / name).write_bytes(jpeg)
    found = vision.find_pandas(vision.decode(jpeg))
    if not found or found[0][4] < 400:
        return None
    return round(found[0][0]), round(found[0][1]), found[0][4]


def run(robot):
    robot.state = "尋找熊貓"
    robot.link.arm(*ARM_LOOK)
    panda = None
    for deg in (-45, -15, 10):               # 從起始朝向 (-90 度) 往場地內側掃
        robot.turn_to(math.radians(deg))
        panda = see_panda(robot)
        if panda is not None:
            break
    if panda is None:
        robot.say("找不到熊貓")
        return False
    robot.say(f"看到熊貓在 ({panda[0]:.3f}, {panda[1]:.3f})")

    for attempt in range(3):
        robot.state = f"靠近熊貓 {attempt + 1}"
        if grab(robot, panda):
            break
        robot.link.arm(*ARM_LOOK)
        panda = see_panda(robot)
        if panda is None:
            return False
    else:
        return False

    robot.state = "帶回起點"
    if not robot.go_to(FINAL_P, heading=FINAL_HEADING, tol=0.03):
        return False
    robot.link.arm(*ARM_LOW[:2], ARM_GRIP[2])
    ok = in_home(robot.pose)
    robot.say("完成，熊貓已帶回藍色起始區" if ok else "沒有停在起始區內")
    return ok


def main():
    wait = parse_wait(__doc__)
    with session("task1", wait=wait) as robot:
        ok = run(robot)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
