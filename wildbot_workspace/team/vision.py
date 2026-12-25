"""車載相機：顏色與形狀偵測，以及「已知高度」的單眼測距。"""
import math

import cv2
import numpy as np

W, H = 640, 480
F = (H / 2) / math.tan(math.radians(75 / 2))   # 垂直視角 75 度
PITCH = math.radians(16.0)                      # 向下傾角
CAM_HEIGHT = 0.271                              # 離地高 (m)
CAM_FORWARD = 0.009                             # 相對 P 的前後位置 (m)


def decode(jpeg):
    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)


def locate(u, v, height):
    """像素 (u, v) 上、離地 height 的點 -> P 座標 (前, 左)。視線不會碰到該高度時回傳 None。"""
    x, y = (u - W / 2) / F, (v - H / 2) / F
    down = y * math.cos(PITCH) + math.sin(PITCH)
    forward = math.cos(PITCH) - y * math.sin(PITCH)
    scale = (CAM_HEIGHT - height) / down if abs(down) > 1e-3 else -1
    if scale <= 0:
        return None
    return CAM_FORWARD + scale * forward, -scale * x


def project(forward, left, height):
    d, h = forward - CAM_FORWARD, height - CAM_HEIGHT
    z = d * math.cos(PITCH) - h * math.sin(PITCH)
    y = -h * math.cos(PITCH) - d * math.sin(PITCH)
    return W / 2 - F * left / z, H / 2 + F * y / z


def find_knob(bgr):
    """金色門把末端的圓球：金色遮罩內最大的內接圓。回傳 (u, v, 半徑) 或 None。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (12, 110, 60), (24, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < 60 or y + h >= H - 1:          # 貼到畫面底部的是車上的橘色馬達
            continue
        dist = cv2.distanceTransform(np.uint8(labels == i), cv2.DIST_L2, 5)
        _, r, _, c = cv2.minMaxLoc(dist)
        if best is None or r > best[2]:
            best = float(c[0]), float(c[1]), float(r)
    return best if best is not None and best[2] >= 4 else None


def find_pandas(bgr):
    """熊貓的紫色身體。回傳 [(u 中心, v 中心, v 頂, v 底, 面積)]，由大到小。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (122, 45, 40), (160, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    found = [(float(centers[i][0]), float(centers[i][1]), int(stats[i][1]),
              int(stats[i][1] + stats[i][3]), int(stats[i][4])) for i in range(1, n) if stats[i][4] >= 25]
    return sorted(found, key=lambda f: -f[4])
