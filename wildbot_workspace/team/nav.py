"""建圖、定位與路徑追蹤。A* 與安全距離沿用實體車的 nav_map.py。"""
import json
import math
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates

from nav_map import FREE, OCC, GridMap, MapPlanner
from robot import clamp, odom_pose, scan_to_points, truth_pose, wrap


def transform(points, pose):
    x, y, th = pose
    c, s = math.cos(th), math.sin(th)
    return points @ np.array([[c, s], [-s, c]]) + (x, y)


def compose(a, b):
    """a 座標系下的相對位姿 b -> 世界位姿。"""
    c, s = math.cos(a[2]), math.sin(a[2])
    return a[0] + c * b[0] - s * b[1], a[1] + s * b[0] + c * b[1], wrap(a[2] + b[2])


def relative(a, b):
    """從位姿 a 看位姿 b。"""
    c, s = math.cos(a[2]), math.sin(a[2])
    dx, dy = b[0] - a[0], b[1] - a[1]
    return c * dx + s * dy, -s * dx + c * dy, wrap(b[2] - a[2])


class ScanMap:
    """LiDAR 高度的佔據圖，附距離場供掃描比對。"""

    def __init__(self, occupied, res, origin):
        self.occ, self.res, self.origin = occupied.astype(bool), float(res), tuple(origin)
        self.dist = distance_transform_edt(~self.occ) * self.res
        gy, gx = np.gradient(self.dist, self.res)
        self.grad = gx, gy

    @classmethod
    def build(cls, points, res=0.01, half=2.6, center=(0.0, -0.15), min_hits=2):
        n = int(round(2 * half / res))
        origin = center[0] - half, center[1] - half
        ij = np.floor((points - origin) / res).astype(int)
        ij = ij[((ij >= 0) & (ij < n)).all(axis=1)]
        hits = np.zeros((n, n), int)
        np.add.at(hits, (ij[:, 1], ij[:, 0]), 1)
        return cls(hits >= min_hits, res, origin)

    def save(self, path):
        np.savez_compressed(path, occ=self.occ, res=self.res, origin=self.origin)

    @classmethod
    def load(cls, path):
        d = np.load(path)
        return cls(d["occ"], float(d["res"]), d["origin"])

    def lookup(self, pts):
        q = np.array([(pts[:, 1] - self.origin[1]) / self.res - 0.5,
                      (pts[:, 0] - self.origin[0]) / self.res - 0.5])
        d = map_coordinates(self.dist, q, order=1, mode="nearest")
        gx = map_coordinates(self.grad[0], q, order=1, mode="nearest")
        gy = map_coordinates(self.grad[1], q, order=1, mode="nearest")
        return d, gx, gy

    def match(self, pts, guess, iterations=12, trunc=0.25):
        """高斯牛頓法把掃描貼到地圖；回傳 (位姿, 內點比例, 內點 RMS)。"""
        x, y, th = guess
        for _ in range(iterations):
            w = transform(pts, (x, y, th))
            d, gx, gy = self.lookup(w)
            k = d < trunc
            if k.sum() < 20:
                return guess, 0.0, float("inf")
            rx, ry = w[k, 0] - x, w[k, 1] - y
            J = np.column_stack((gx[k], gy[k], -gx[k] * ry + gy[k] * rx))
            weight = 1.0 / (1.0 + (d[k] / 0.05) ** 2)
            H = (J * weight[:, None]).T @ J + np.diag([1e-3, 1e-3, 1e-3])
            step = -np.linalg.solve(H, (J * weight[:, None]).T @ d[k])
            step = np.clip(step, -0.08, 0.08)
            x, y, th = x + step[0], y + step[1], wrap(th + step[2])
            if np.abs(step).max() < 1e-4:
                break
        d, _, _ = self.lookup(transform(pts, (x, y, th)))
        k = d < 0.06
        return (x, y, th), float(k.mean()), float(np.sqrt(np.mean(d[k] ** 2))) if k.any() else float("inf")


class Localizer:
    """里程計預測 + 掃描比對修正。map_pose = correction ∘ odom。"""

    def __init__(self, scan_map=None, blend=0.3, min_inlier=0.6):
        self.map, self.blend, self.min_inlier = scan_map, blend, min_inlier
        self.pose = None
        self.inlier = 0.0
        self.use_map = True       # 在橋上時關閉：LiDAR 高度與傾角都和地圖不同
        self._odom = None

    def relocate(self, scan):
        """啟動時在里程計附近多點搜尋，消除同一次 Play 內先前累積的誤差。"""
        pts, x0 = scan_to_points(scan), self.pose
        best = None
        for dth in np.deg2rad((-10, 0, 10)):
            for dx in (-0.25, 0.0, 0.25):
                for dy in (-0.25, 0.0, 0.25):
                    fit, inlier, rms = self.map.match(pts, (x0[0] + dx, x0[1] + dy, x0[2] + dth), 30)
                    if math.hypot(fit[0] - x0[0], fit[1] - x0[1]) < 0.4 and (best is None or (inlier, -rms) > best[1]):
                        best = fit, (inlier, -rms)
        if best is None or best[1][0] < 0.7:
            raise RuntimeError("啟動定位失敗：掃描和地圖對不起來，請重新按 Play")
        self.pose, self.inlier = best[0], best[1][0]

    def update(self, scan):
        odom = odom_pose(scan)
        # 起點就是藍色起始區，Unity 的里程計由該已知起點開始累積
        self.pose = odom if self._odom is None else compose(self.pose, relative(self._odom, odom))
        self._odom = odom
        if self.map is not None and self.use_map:
            pts = scan_to_points(scan)
            if len(pts) >= 30:
                fit, self.inlier, _ = self.map.match(pts, self.pose)
                dx, dy, dth = (fit[0] - self.pose[0], fit[1] - self.pose[1], wrap(fit[2] - self.pose[2]))
                if self.inlier >= self.min_inlier and math.hypot(dx, dy) < 0.30 and abs(dth) < 0.30:
                    b = self.blend
                    self.pose = self.pose[0] + b * dx, self.pose[1] + b * dy, wrap(self.pose[2] + b * dth)
        return self.pose


class FastGrid(GridMap):
    """同一套介面，安全距離改用 EDT 計算，細網格也能即時更新。"""

    def update(self):
        self.clr = (distance_transform_edt(np.array(self.cells) != OCC) * self.res).tolist()


def make_planner(scan_map, keepouts=(), margin=0.20, res=0.025, bounds=(-2.0, -2.14, 2.0, 1.86)):
    """把 LiDAR 地圖降到 2.5 cm 格並加上 LiDAR 看不到的矮障礙禁區。"""
    x1, y1, x2, y2 = bounds
    w, h = int(round((x2 - x1) / res)) + 2, int(round((y2 - y1) / res)) + 2
    ox, oy = x1 - res, y1 - res
    cells = [[OCC if r in (0, h - 1) or c in (0, w - 1) else FREE for c in range(w)] for r in range(h)]
    if scan_map is not None:
        iy, ix = np.nonzero(scan_map.occ)
        for x, y in zip(scan_map.origin[0] + (ix + .5) * scan_map.res, scan_map.origin[1] + (iy + .5) * scan_map.res):
            c, r = int((x - ox) // res), int((y - oy) // res)
            if 0 <= c < w and 0 <= r < h:
                cells[r][c] = OCC
    grid = FastGrid(cells, res, ox, oy)
    grid.add_keepout_flat([v for box in keepouts for v in box])
    return MapPlanner(grid, margin)


class Robot:
    """任務程式共用的介面：感測、定位、移動與紀錄。"""

    def __init__(self, link, drive, scan_map=None, planner=None, log_path=None):
        self.link, self.drive, self.planner = link, drive, planner
        self.loc = Localizer(scan_map)
        self.scan = None
        self.start = time.monotonic()
        self.log = open(log_path, "w") if log_path else None
        self.state = "init"
        self.period, self._next = 1.0 / 15, 0.0   # 感測上限 15 Hz，避免迴圈空轉
        self.wait_settled()
        self.sense()
        if scan_map is not None:
            self.loc.relocate(self.scan)

    def wait_settled(self, timeout=20):
        """按下 Play 時車是從空中落下的；等掃描連續 1 秒不變才開始。"""
        end, last, since = time.monotonic() + timeout, None, time.monotonic()
        while time.monotonic() < end:
            scan = self.link.scan()
            r = np.array(scan["ranges"])
            if sum(scan["hits"]) < 90 or last is None or np.median(np.abs(r - last)) > 0.02:
                since = time.monotonic()
            elif time.monotonic() - since > 1.0:
                return
            last = r
            time.sleep(0.1)
        raise RuntimeError("車子沒有穩定停在場地上")

    def say(self, text):
        print(f"[{time.monotonic() - self.start:6.1f}s] {self.state}: {text}", flush=True)

    def sense(self):
        time.sleep(max(0.0, self._next - time.monotonic()))
        self._next = time.monotonic() + self.period
        self.scan = self.link.scan()
        pose = self.loc.update(self.scan)
        if self.log:
            truth = truth_pose(self.scan)  # 只寫進紀錄檔做事後評估
            self.log.write(json.dumps({"t": time.monotonic() - self.start, "state": self.state,
                                       "pose": pose, "truth": truth, "inlier": self.loc.inlier}) + "\n")
        return pose

    @property
    def pose(self):
        return self.loc.pose

    def front_range(self, half_width=0.16, ahead=1.0):
        """車頭正前方走廊內最近的 LiDAR 距離（相對 P）。"""
        p = scan_to_points(self.scan)
        k = (p[:, 0] > 0.02) & (p[:, 0] < ahead) & (np.abs(p[:, 1]) < half_width)
        return float(p[k, 0].min()) if k.any() else float("inf")

    def turn_to(self, theta, tol=math.radians(1.5), timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            err = wrap(theta - self.sense()[2])
            if abs(err) < tol:
                self.drive.stop()
                return True
            self.drive.set(0.0, math.copysign(clamp(2.0 * abs(err), 0.10, 0.9), err))
        self.drive.stop()
        return False

    def straight(self, distance, speed=0.15, heading=None, stop=None, timeout=30, stall=None):
        """沿固定航向直行（負值為倒車），stop() 回傳 True 時提早停止；
        stall 秒內沒有前進就放棄，並設定 self.stalled。"""
        p0 = self.pose
        heading = p0[2] if heading is None else heading
        ux, uy = math.cos(heading), math.sin(heading)
        sign = math.copysign(1.0, distance)
        end = time.monotonic() + timeout
        self.stalled = False
        best, moved = float("inf"), time.monotonic()
        while time.monotonic() < end:
            x, y, th = self.sense()
            dx, dy = x - p0[0], y - p0[1]
            left = abs(distance) - sign * (dx * ux + dy * uy)
            if left <= 0.004 or (stop is not None and stop()):
                self.drive.stop()
                return left <= 0.004
            if left < best - 0.02:
                best, moved = left, time.monotonic()
            elif stall is not None and time.monotonic() - moved > stall:
                self.stalled = True
                self.drive.stop()
                return False
            lateral = -dx * uy + dy * ux
            v = sign * clamp(2.0 * left, 0.03, speed)
            self.drive.set(v, clamp(2.5 * wrap(heading - th) - sign * 3.0 * lateral, -0.5, 0.5))
        self.drive.stop()
        return False

    def follow(self, path, speed=0.35, tol=0.05, timeout=90, lookahead=0.25, min_front=0.12):
        """純追蹤：沿折線走，航向偏差大時先原地轉。"""
        pts = np.array([self.pose[:2]] + [p[:2] for p in path], float)
        seg = np.diff(pts, axis=0)
        length = np.linalg.norm(seg, axis=1)
        keep = length > 1e-6
        pts = np.vstack((pts[:1], pts[1:][keep]))
        seg, length = np.diff(pts, axis=0), length[keep]
        cum = np.r_[0.0, np.cumsum(length)]
        s = 0.0
        end = time.monotonic() + timeout
        blocked = None
        while time.monotonic() < end:
            x, y, th = self.sense()
            for i in range(len(seg)):          # 只往前找最近點，避免在交叉處跳回去
                t = clamp(((x - pts[i, 0]) * seg[i, 0] + (y - pts[i, 1]) * seg[i, 1]) / length[i] ** 2, 0, 1)
                si = cum[i] + t * length[i]
                if s <= si <= s + 0.4 and math.hypot(*(pts[i] + t * seg[i] - (x, y))) < 0.4:
                    s = max(s, si)
            goal = math.hypot(x - pts[-1, 0], y - pts[-1, 1])
            if goal < tol:
                self.drive.stop()
                return True
            target = np.array([np.interp(s + lookahead, cum, pts[:, k]) for k in (0, 1)])
            err = wrap(math.atan2(target[1] - y, target[0] - x) - th)
            if abs(err) > 0.6:
                self.drive.set(0.0, math.copysign(clamp(2.0 * abs(err), 0.2, 0.9), err))
                continue
            if self.front_range() < min_front:
                self.drive.stop()
                blocked = blocked or time.monotonic()
                if time.monotonic() - blocked > 2.0:
                    self.say("前方受阻，停止追蹤")
                    return False
                continue
            blocked = None
            v = clamp(1.2 * goal, 0.06, speed) * max(0.25, math.cos(err) ** 3)
            self.drive.set(v, clamp(2.2 * err, -0.9, 0.9))
        self.drive.stop()
        return False

    def go_to(self, goal, heading=None, speed=0.35, tol=0.05, margin=None):
        for _ in range(3):
            path = self.planner.plan(self.pose[:2], goal[:2], margin=margin, max_expand=60000)
            if path is None:
                self.say(f"A* 找不到到 {goal[:2]} 的路")
                return False
            self.say("路徑 " + " → ".join(f"({p[0]:.2f},{p[1]:.2f})" for p in path))
            if self.follow(path, speed=speed, tol=tol):
                return True if heading is None else self.turn_to(heading)
            self.straight(-0.12, 0.12)
        return False


def default_data_dir():
    d = Path(__file__).parent / "output"
    d.mkdir(exist_ok=True)
    return d
