"""場地設定（Unity 世界座標，公尺）。數值由 TeamTools.DumpGeometry 從場景匯出。"""
import math

HOME = (-1.65, 1.39)            # 車停在藍色起始區正中央時的 P 點
HOME_HEADING = -math.pi / 2     # 起始朝向 -z
HOME_CENTER, HOME_SIZE = (-1.65, 1.50), 0.60

FLOOR_Y = -0.15
BRIDGE = (-0.995, 0.009, 1.001, 0.839)   # x1, z1, x2, z2；橋沿 x 方向
BRIDGE_Z = 0.504                         # 0.5 m 防滑橋面的中線（橋身不對稱，中心是 0.424）
BRIDGE_WEST, BRIDGE_EAST = (-1.45, BRIDGE_Z), (1.45, BRIDGE_Z)

# 兩座角柱底部比 LiDAR 高度處寬，用底部外框當禁區
PYRAMIDS = [(0.68, -1.195, 1.49, -0.38), (-1.52, -1.595, -0.71, -0.78)]
HANDLE = (0.043, -2.067)                 # 門把 (x, z)，離地 0.158 m

# LiDAR 掃不到的矮平台，導航時避開
_P = 0.075
PLATFORMS = {
    "orange": (0.80, 1.45), "blue": (-0.80, 1.45), "pink": (1.575, -1.368), "purple": (-1.65, -1.665), "gray": (0.0, -0.15),
}


def keepouts():
    boxes = [BRIDGE, *PYRAMIDS]
    boxes += [(x - _P, z - _P, x + _P, z + _P) for x, z in PLATFORMS.values()]
    return boxes


def in_home(p_pose):
    """車身中心（P 後方 0.114 m）是否在藍色起始區內。"""
    x, z, th = p_pose
    cx, cz = x - 0.114 * math.cos(th), z - 0.114 * math.sin(th)
    return max(abs(cx - HOME_CENTER[0]), abs(cz - HOME_CENTER[1])) <= HOME_SIZE / 2
