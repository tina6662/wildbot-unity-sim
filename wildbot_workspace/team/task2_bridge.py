"""任務二：起點 → 橋西端 → 過橋 → 橋東端 → 繞北側回起點。"""
from field import BRIDGE_EAST, BRIDGE_WEST, HOME, HOME_HEADING, in_home
from session import parse_wait, session


def cross(robot):
    """上橋接縫可能卡住：沒有前進就退回、重新對準中線，再用更快的速度上坡。"""
    for speed in (0.30, 0.45, 0.60, 0.60):
        robot.loc.use_map = False     # 上坡後 LiDAR 高度改變，暫時只用里程計
        ok = robot.straight(BRIDGE_EAST[0] - robot.pose[0], speed=speed, heading=0.0, timeout=30, stall=2.0)
        robot.loc.use_map = True
        if ok:
            return True
        if not robot.stalled or robot.pose[0] > -0.85:   # 已經在橋面上就不倒車
            return False
        robot.say(f"在 x={robot.pose[0]:.2f} 上坡受阻，退回重試")
        robot.straight(-0.30, 0.15, heading=0.0, stall=1.5)
        robot.loc.relocate(robot.scan)
        robot.go_to(BRIDGE_WEST, heading=0.0, tol=0.02)
    return False


def run(robot):
    robot.state = "前往橋頭"
    if not robot.go_to(BRIDGE_WEST, heading=0.0, tol=0.02):
        return False
    robot.state = "過橋"
    if not cross(robot):
        robot.say("過橋沒有走完")
        return False
    for _ in range(10):               # 下橋後讓掃描比對收斂
        robot.sense()
    robot.say(f"已下橋，定位內點比例 {robot.loc.inlier:.2f}")
    robot.state = "返回起點"
    if not robot.go_to(HOME, heading=HOME_HEADING, tol=0.03):
        return False
    done = in_home(robot.pose)
    robot.say("完成，已回到藍色起始區" if done else "停車位置不在起始區內")
    return done


def main():
    wait = parse_wait(__doc__)
    with session("task2", wait=wait) as robot:
        ok = run(robot)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
