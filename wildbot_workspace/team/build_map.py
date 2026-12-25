"""自動繞場一圈建立 LiDAR 地圖（開任一場景皆可）。

用「里程計 + 對目前地圖的掃描比對」估計位姿，全程不使用模擬真值。
"""
import numpy as np
from PIL import Image

from field import HOME, HOME_HEADING, keepouts
from nav import ScanMap, default_data_dir, make_planner, transform
from robot import scan_to_surface
from session import parse_wait, session

LAP = [(-1.45, 0.60), (-1.40, -0.35), (-0.30, -0.60), (0.0, -1.65), (0.45, -0.35), (1.45, 0.0), (1.45, 0.90), HOME]


def build(robot):
    x, z, th = robot.pose
    if np.hypot(x - HOME[0], z - HOME[1]) > 0.05 or abs(th - HOME_HEADING) > 0.05:
        raise SystemExit("建圖必須從全新的 Play 開始，否則里程計的累積誤差會寫進地圖。請重新按 Play。")
    points, last = [], None

    def record():
        nonlocal last
        pose = robot.pose
        if last is None or np.hypot(pose[0] - last[0], pose[1] - last[1]) > 0.08 or abs(pose[2] - last[2]) > 0.15:
            points.append(transform(scan_to_surface(robot.scan), pose))
            last = pose
            if len(points) in (1, 3) or len(points) % 5 == 0:
                # 規劃器跟著地圖更新，下一段路徑就會避開剛看到的障礙
                scan_map = ScanMap.build(np.vstack(points), min_hits=1 if len(points) < 10 else 2)
                robot.planner = make_planner(scan_map, keepouts())
                robot.loc.map = scan_map      # 從第一幀就修正，避免起步的轉向誤差留在地圖裡

    original = robot.sense

    def sense():
        pose = original()
        record()
        return pose

    robot.sense = sense
    robot.state = "mapping"
    record()
    skipped = [p for p in LAP[:-1] if not robot.go_to(p, speed=0.30, tol=0.10)]
    if skipped:
        robot.say(f"跳過到不了的點 {skipped}，這些區域的地圖可能不完整")
    # 至少要走到一半的點，並確實回到起點，地圖才算可用
    ok = len(skipped) <= len(LAP[:-1]) // 2 and robot.go_to(LAP[-1], tol=0.03) and robot.turn_to(HOME_HEADING)
    robot.sense = original
    return ScanMap.build(np.vstack(points), min_hits=3), ok


def main():
    wait = parse_wait(__doc__)
    with session("map", need_map=False, wait=wait) as robot:
        scan_map, ok = build(robot)
    out = default_data_dir()
    if not ok:
        Image.fromarray(np.where(np.flipud(scan_map.occ), 0, 255).astype(np.uint8)).save(out / "field_map_failed.png")
        raise SystemExit("繞場沒有完成，未覆寫地圖；請看 output/field_map_failed.png")
    scan_map.save(out / "field_map.npz")
    Image.fromarray(np.where(np.flipud(scan_map.occ), 0, 255).astype(np.uint8)).save(out / "field_map.png")
    print("地圖已存到", out / "field_map.npz")


if __name__ == "__main__":
    main()
