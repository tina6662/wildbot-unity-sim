"""WildBot 模擬車的運動模型。

座標：Unity 世界的 (x, z) 俯視平面；theta 為數學角（逆時針為正，0 = +x）。

參考點 P：Unity 收到 /wheel_speed 時，車是繞 base_link 原點旋轉，而該點在車身
「右側 0.334 m」。若直接下「原地轉」指令，車身會甩出一個大圓弧。這裡以車身中線
上、與 base_link 同一前後位置的點 P 當參考點，並補上 v += w * BASE_RIGHT，
P 的運動就等同標準的差速車。
另外 Unity 在前進量為負時會把轉向反號，下指令時需先抵銷。
"""
import math
import threading
import time

import numpy as np

BASE_RIGHT = 0.334      # base_link 在車身中線右方的距離 (m)
LIDAR_FORWARD = -0.030  # LiDAR 相對 P 的前後位置 (m)，負值表示在後
LINEAR_SPEED = 1.0      # 指令 1.0 對應的速度 (m/s)
ANGULAR_SPEED = 1.5     # 指令 1.0 對應的角速度 (rad/s)
FULL_SCALE = 500.0      # Unity 端 fullScaleWheelSpeed


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def wheel_command(v, w):
    """P 點速度 (m/s, 逆時針 rad/s) -> 左右輪指令。"""
    forward = clamp((v + w * BASE_RIGHT) / LINEAR_SPEED, -1.0, 1.0)
    turn = clamp(-w / ANGULAR_SPEED, -1.0, 1.0)
    if forward < 0.0:
        turn = -turn
    # Unity: forward=(L+R)/2、turn=(L-R)/2；兩者之和可能超過 1，但 Unity 是先還原再限幅
    return (forward + turn) * FULL_SCALE, (forward - turn) * FULL_SCALE


def scan_to_points(scan):
    """LiDAR 掃描 -> P 座標系中的點 (前, 左)。Unity 的角度是順時針為正。"""
    r = np.asarray(scan["ranges"], float)
    ok = np.asarray(scan["hits"], bool) & np.isfinite(r)
    a = -np.deg2rad(scan["angleStartDegrees"] + np.arange(len(r)) * scan["angleStepDegrees"])
    pts = np.column_stack((r * np.cos(a) + LIDAR_FORWARD, r * np.sin(a)))
    return pts[ok]


def scan_to_surface(scan, spacing=0.008, max_gap=0.35, flat=0.012):
    """把落在同一平面上的相鄰光束連成線段再取樣，避免遠牆點太稀疏造成比對滑動。"""
    r = np.asarray(scan["ranges"], float)
    hit = np.asarray(scan["hits"], bool)
    a = -np.deg2rad(scan["angleStartDegrees"] + np.arange(len(r)) * scan["angleStepDegrees"])
    p = np.column_stack((r * np.cos(a) + LIDAR_FORWARD, r * np.sin(a)))
    out, n = [p[hit]], len(p)

    def off_line(i, j, k):
        d = p[j] - p[i]
        length = np.hypot(*d)
        return abs(d[0] * (p[k] - p[i])[1] - d[1] * (p[k] - p[i])[0]) / max(length, 1e-6)

    for i in range(n):
        j, h, k = (i + 1) % n, i - 1, (i + 2) % n
        if not (hit[i] and hit[j]):
            continue
        gap = np.hypot(*(p[j] - p[i]))
        if gap < spacing or gap > max_gap:
            continue
        if (hit[h] and off_line(i, j, h) < flat) or (hit[k] and off_line(i, j, k) < flat):
            t = np.arange(spacing, gap, spacing)[:, None] / gap
            out.append(p[i] + t * (p[j] - p[i]))
    return np.vstack(out)


def odom_pose(scan):
    """輪速里程計給的 P 位姿。刻意不讀 scannerX/Z，那是模擬真值，只供診斷。"""
    if not scan.get("odomAvailable"):
        raise RuntimeError("Unity 沒有提供里程計")
    th = math.atan2(scan["odomForwardZ"], scan["odomForwardX"])
    return (scan["odomX"] - LIDAR_FORWARD * math.cos(th),
            scan["odomZ"] - LIDAR_FORWARD * math.sin(th), th)


def truth_pose(scan):
    """模擬真值，只能用在誤差評估與紀錄，不可拿來控制。"""
    th = math.atan2(scan["scannerForwardZ"], scan["scannerForwardX"])
    return (scan["scannerX"] - LIDAR_FORWARD * math.cos(th),
            scan["scannerZ"] - LIDAR_FORWARD * math.sin(th), th)


class Drive:
    """以固定頻率重送最近一次速度指令（Unity 超過 0.5 秒沒收到就停車）。

    看門狗：控制迴圈超過 hold 秒沒有更新指令時自動歸零，避免程式卡住車還在跑。
    """

    def __init__(self, link, hold=0.4, rate=30):
        self.link, self.hold, self.period = link, hold, 1.0 / rate
        self._cmd = (0.0, 0.0)
        self._t = 0.0
        self._alive = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._alive:
            v, w = self._cmd if time.monotonic() - self._t < self.hold else (0.0, 0.0)
            try:
                self.link.wheels(*wheel_command(v, w))
            except OSError:
                pass
            time.sleep(self.period)

    def set(self, v, w):
        self._cmd, self._t = (v, w), time.monotonic()

    def stop(self):
        self.set(0.0, 0.0)

    def close(self):
        self.stop()
        time.sleep(0.15)
        self._alive = False
        self._thread.join(1)
