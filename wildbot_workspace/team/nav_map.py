"""場地地圖 + A* 避障路徑規劃（對齊 wildbot_tasks/nav_map.py 設計，直接在地圖座標系運作）。

功能：
  - load_map(yaml): 讀取 map_saver 的 .yaml + .pgm
  - GridMap: 佔據格 + 禁區 add_box() + 每格到最近障礙物的安全距離 clearance（公尺）
  - MapPlanner: 8-連通 A*（含靠牆懲罰 k_near，優先走走廊中央）+ 視線拉直 smooth()
                + 動態障礙物 extra [(x, y, radius), ...] 即時繞障重規劃
"""

import heapq
import math
import os

FREE, OCC = 0, 1


def _read_pgm(path):
    with open(path, 'rb') as f:
        data = f.read()
    tokens, i = [], 0
    while len(tokens) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b'#':
            while data[i:i + 1] not in (b'\n', b''):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tokens.append(data[i:j])
        i = j
    magic, w, h, maxval = tokens[0], int(tokens[1]), int(tokens[2]), int(tokens[3])
    i += 1
    if magic == b'P5':
        if maxval > 255:
            raise ValueError('只支援 8-bit PGM')
        px = list(data[i:i + w * h])
    elif magic == b'P2':
        px = [int(v) for v in data[i:].split()][:w * h]
    else:
        raise ValueError(f'不是 PGM 檔：{path}')
    if len(px) != w * h:
        raise ValueError(f'PGM 大小不符：{path}')
    return w, h, px


def _parse_yaml(path):
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.split('#')[0].strip()
            if ':' not in line:
                continue
            k, v = line.split(':', 1)
            v = v.strip()
            if v.startswith('['):
                out[k.strip()] = [float(x) for x in v.strip('[]').split(',')]
            else:
                try:
                    out[k.strip()] = float(v)
                except ValueError:
                    out[k.strip()] = v
    return out


def load_map(yaml_path):
    meta = _parse_yaml(yaml_path)
    img = meta['image']
    if not os.path.isabs(img):
        img = os.path.join(os.path.dirname(os.path.abspath(yaml_path)), img)
    w, h, px = _read_pgm(img)
    negate = int(meta.get('negate', 0))
    occ_th = float(meta.get('occupied_thresh', 0.65))
    free_th = float(meta.get('free_thresh', 0.196))
    cells = [[OCC] * w for _ in range(h)]
    for r in range(h):
        row = cells[h - 1 - r]
        for c in range(w):
            v = px[r * w + c]
            p = v / 255.0 if negate else (255 - v) / 255.0
            if p < free_th:
                row[c] = FREE
            elif p > occ_th:
                row[c] = OCC
    origin = meta.get('origin', [0.0, 0.0, 0.0])
    return GridMap(cells, float(meta['resolution']), origin[0], origin[1])


class GridMap:
    def __init__(self, cells, res, ox, oy):
        self.cells = cells
        self.h, self.w = len(cells), len(cells[0])
        self.res, self.ox, self.oy = res, ox, oy
        self.clr = None
        self.update()

    def cell(self, x, y):
        return int(math.floor((x - self.ox) / self.res)), int(math.floor((y - self.oy) / self.res))

    def center(self, c, r):
        return self.ox + (c + 0.5) * self.res, self.oy + (r + 0.5) * self.res

    def inside(self, c, r):
        return 0 <= c < self.w and 0 <= r < self.h

    def add_box(self, x1, y1, x2, y2):
        """把矩形禁區（地圖座標）標為障礙物。"""
        c1, r1 = self.cell(min(x1, x2), min(y1, y2))
        c2, r2 = self.cell(max(x1, x2), max(y1, y2))
        for r in range(max(r1, 0), min(r2, self.h - 1) + 1):
            for c in range(max(c1, 0), min(c2, self.w - 1) + 1):
                self.cells[r][c] = OCC

    def add_keepout_flat(self, boxes_flat):
        """解析 [x1, y1, x2, y2, ...] 並批次加入禁區。"""
        vals = list(boxes_flat or [])
        added = False
        for i in range(0, len(vals) - 3, 4):
            x1, y1, x2, y2 = vals[i:i + 4]
            if abs(x2 - x1) > 1e-3 and abs(y2 - y1) > 1e-3:
                self.add_box(x1, y1, x2, y2)
                added = True
        if added:
            self.update()

    def update(self):
        INF = float('inf')
        clr = [[INF] * self.w for _ in range(self.h)]
        seed = [[None] * self.w for _ in range(self.h)]
        pq = []
        for r in range(self.h):
            for c in range(self.w):
                if self.cells[r][c] == OCC:
                    clr[r][c] = 0.0
                    seed[r][c] = (c, r)
                    pq.append((0.0, c, r))
        heapq.heapify(pq)
        nbr = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        while pq:
            d, c, r = heapq.heappop(pq)
            if d > clr[r][c]:
                continue
            sc, sr = seed[r][c]
            for dc, dr in nbr:
                nc, nr = c + dc, r + dr
                if 0 <= nc < self.w and 0 <= nr < self.h:
                    nd = math.hypot(nc - sc, nr - sr) * self.res
                    if nd < clr[nr][nc]:
                        clr[nr][nc] = nd
                        seed[nr][nc] = (sc, sr)
                        heapq.heappush(pq, (nd, nc, nr))
        self.clr = clr

    def clearance(self, x, y):
        c, r = self.cell(x, y)
        if not self.inside(c, r):
            return 0.0
        return max(0.0, self.clr[r][c] - 0.5 * self.res)


class MapPlanner:
    """在地圖座標系中執行 A* 避障路徑規劃與動態障礙物繞避。"""

    def __init__(self, grid: GridMap, margin: float = 0.25):
        self.g = grid
        self.margin = float(margin)
        self.extra = []  # 動態障礙物列表：[(mx, my, radius), ...]

    def add_dynamic_obstacle(self, mx: float, my: float, radius: float = 0.24):
        """記錄一個臨時動態障礙物（例如擋路的對手車），避免重複加入太近的點。"""
        for ex, ey, _er in self.extra:
            if math.hypot(mx - ex, my - ey) < 0.18:
                return
        self.extra.append((float(mx), float(my), float(radius)))

    def clear_dynamic_obstacles(self):
        self.extra.clear()

    def clearance(self, pt):
        mx, my = pt
        d = self.g.clearance(mx, my)
        for ex, ey, er in self.extra:
            d = min(d, math.hypot(mx - ex, my - ey) - er)
        return d

    def segment_clear(self, a, b, margin=None, step=0.04):
        m = self.margin if margin is None else margin
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(dist / step)))
        for i in range(1, n):
            t = i / n
            px = a[0] + (b[0] - a[0]) * t
            py = a[1] + (b[1] - a[1]) * t
            if self.clearance((px, py)) < m:
                return False
        return True

    def plan(self, start, goal, margin=None, prefer=0.45, k_near=2.0, max_expand=12000):
        """A* 規劃從 start 到 goal 的安全平滑路徑，回傳 [(x1, y1), ..., goal]；找不到回傳 None。"""
        g = self.g
        m_req = self.margin if margin is None else float(margin)
        extra_m = list(self.extra)

        def clr_cell(c, r):
            d = max(0.0, g.clr[r][c] - 0.5 * g.res)
            if extra_m:
                mx, my = g.center(c, r)
                for ex, ey, er in extra_m:
                    d = min(d, math.hypot(mx - ex, my - ey) - er)
            return d

        smx, smy = float(start[0]), float(start[1])
        gmx, gmy = float(goal[0]), float(goal[1])
        sc, sr = g.cell(smx, smy)
        gc, gr = g.cell(gmx, gmy)
        if not (g.inside(sc, sr) and g.inside(gc, gr)):
            return None

        start_clr = self.clearance((smx, smy))
        goal_clr = self.clearance((gmx, gmy))
        relax = max(0.03, min(m_req, start_clr) - 0.02)
        goal_relax = min(m_req, goal_clr) - 0.02
        if goal_relax < 0.03:
            return None

        cache = {}

        def passable(c, r):
            k = (c, r)
            if k not in cache:
                if not g.inside(c, r):
                    cache[k] = (False, 0.0)
                else:
                    d = clr_cell(c, r)
                    mx, my = g.center(c, r)
                    need = m_req
                    if math.hypot(mx - smx, my - smy) < 0.42:
                        need = min(need, relax)
                    if math.hypot(mx - gmx, my - gmy) < 0.42:
                        need = min(need, goal_relax)
                    cache[k] = (d >= need, d)
            return cache[k]

        nbr = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
               (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        best = {(sc, sr): 0.0}
        parent = {(sc, sr): None}
        pq = [(math.hypot(sc - gc, sr - gr) * g.res, 0.0, sc, sr)]
        found, n = None, 0

        while pq and n < max_expand:
            _, cost, c, r = heapq.heappop(pq)
            if cost > best.get((c, r), float('inf')):
                continue
            n += 1
            if c == gc and r == gr:
                found = (c, r)
                break
            for dc, dr, mult in nbr:
                nc, nr = c + dc, r + dr
                ok, d = passable(nc, nr)
                if not ok:
                    continue
                if dc and dr:
                    if not passable(c + dc, r)[0] or not passable(c, r + dr)[0]:
                        continue
                step = mult * g.res * (1.0 + k_near * max(0.0, prefer - d) / prefer)
                nc_cost = cost + step
                if nc_cost < best.get((nc, nr), float('inf')):
                    best[(nc, nr)] = nc_cost
                    parent[(nc, nr)] = (c, r)
                    h = math.hypot(nc - gc, nr - gr) * g.res
                    heapq.heappush(pq, (nc_cost + h, nc_cost, nc, nr))

        if found is None:
            return None

        cells = []
        k = found
        while k is not None:
            cells.append(k)
            k = parent[k]
        cells.reverse()
        pts = [g.center(c, r) for c, r in cells]
        pts[0] = (smx, smy)
        pts[-1] = (gmx, gmy)
        return self._smooth(pts, m_req, relax, goal_relax)

    def _smooth(self, pts, margin, relax, goal_relax):
        out = [pts[0]]
        i = 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1:
                m = margin
                if i == 0:
                    m = min(m, relax)
                if j == len(pts) - 1:
                    m = min(m, goal_relax)
                if self.segment_clear(pts[i], pts[j], m):
                    break
                j -= 1
            out.append(pts[j])
            i = j
        return out[1:]
