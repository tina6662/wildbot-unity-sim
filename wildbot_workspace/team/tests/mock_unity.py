"""假 Unity：以 WebSocket 客戶端連進來，照 StandaloneCarKeyboardControl.cs 的規則移動。"""
import base64
import json
import math
import os
import socket
import struct
import threading
import time

import numpy as np


class Client:
    def __init__(self, port, on_message):
        for _ in range(100):
            try:
                self.s = socket.create_connection(("127.0.0.1", port), 2)
                break
            except OSError:
                time.sleep(0.05)
        self.s.settimeout(None)
        self.s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       b"Sec-WebSocket-Key: " + base64.b64encode(os.urandom(16)) + b"\r\n\r\n")
        while b"\r\n\r\n" not in self.s.recv(4096):
            pass
        self.cb = on_message
        threading.Thread(target=self.run, daemon=True).start()

    def exact(self, n):
        b = b""
        while len(b) < n:
            p = self.s.recv(n - len(b))
            if not p:
                raise ConnectionError
            b += p
        return b

    def run(self):
        try:
            while True:
                n = self.exact(2)[1] & 127
                if n == 126:
                    n = struct.unpack("!H", self.exact(2))[0]
                self.cb(json.loads(self.exact(n)))
        except (OSError, ConnectionError):
            pass

    def send(self, obj):
        body, mask = json.dumps(obj).encode(), os.urandom(4)
        head = bytes((0x81, 0x80 | 126)) + struct.pack("!H", len(body)) if len(body) >= 126 else bytes((0x81, 0x80 | len(body)))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(body)))


WALLS = [(-2, -2.14, 2, -2.14), (2, -2.14, 2, 1.86), (2, 1.86, -2, 1.86), (-2, 1.86, -2, -2.14)]


def triangle(cx, cy, r, deg):
    p = [(cx + r * math.cos(math.radians(deg + 120 * i)), cy + r * math.sin(math.radians(deg + 120 * i))) for i in range(3)]
    return [(*p[i], *p[(i + 1) % 3]) for i in range(3)]


SEGMENTS = WALLS + triangle(1.09, -0.79 - .3, .3, 20) + triangle(-1.11, -1.19, .3, 50)


class MockUnity:
    # 起點取自場景檔：base_link (-1.984, 1.386)，朝 -z
    def __init__(self, ports, segments=SEGMENTS, odom_drift=0.0, noise=0.0):
        self.root = np.array([-1.98435, 1.385935])
        self.th = -math.pi / 2
        self.odom_root, self.odom_th = self.root.copy(), self.th
        self.seg = np.array(segments, float)
        self.drift, self.noise = odom_drift, noise
        self.cmd, self.t_cmd, self.alive = (0., 0.), -9., True
        self.rng = np.random.default_rng(0)
        self.wheel = Client(ports["wheel"], self.on_wheel)
        self.lidar = Client(ports["lidar"], self.on_lidar)
        self.camera = Client(ports["camera"], lambda m: None)
        self.arm = Client(ports["arm"], lambda m: None)
        threading.Thread(target=self.physics, daemon=True).start()

    def on_wheel(self, m):
        d = m["msg"]["data"]
        left, right = (d[0] + d[2]) / 1000, (d[1] + d[3]) / 1000
        self.cmd = np.clip((left + right) / 2, -1, 1), np.clip((left - right) / 2, -1, 1)
        self.t_cmd = time.monotonic()

    def physics(self):
        last = time.monotonic()
        while self.alive:
            time.sleep(0.01)
            now = time.monotonic()
            dt, last = now - last, now
            f, t = self.cmd if now - self.t_cmd < 0.5 else (0., 0.)
            dth = -t * (-1 if f < 0 else 1) * 1.5 * dt
            self.th += dth
            self.odom_th += dth * (1 + self.drift)
            self.root = self.root + f * dt * np.array([math.cos(self.th), math.sin(self.th)])
            self.odom_root = self.odom_root + f * dt * (1 + self.drift) * np.array([math.cos(self.odom_th), math.sin(self.odom_th)])

    @staticmethod
    def lidar_xy(root, th):
        # LiDAR 在 base_link 左方 0.335、後方 0.030
        c, s = math.cos(th), math.sin(th)
        return root + np.array([-0.030 * c - 0.334 * s, -0.030 * s + 0.334 * c])

    def on_lidar(self, m):
        o, th = self.lidar_xy(self.root, self.th), self.th
        a = th - np.deg2rad(-180 + 2 * np.arange(180))
        d = np.column_stack((np.cos(a), np.sin(a)))
        p, e = self.seg[:, :2], self.seg[:, 2:] - self.seg[:, :2]
        den = d[:, None, 0] * e[None, :, 1] - d[:, None, 1] * e[None, :, 0]
        q = p - o
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (q[None, :, 0] * e[None, :, 1] - q[None, :, 1] * e[None, :, 0]) / den
            u = (q[None, :, 0] * d[:, None, 1] - q[None, :, 1] * d[:, None, 0]) / den
        t = np.where((t > 0) & (u >= 0) & (u <= 1), t, 10.0).min(1)
        hit = t < 10
        r = np.where(hit, t + self.rng.normal(0, self.noise, 180), 10.0)
        od, oth = self.lidar_xy(self.odom_root, self.odom_th), self.odom_th
        self.lidar.send({"op": "publish", "topic": "/student/lidar/scan", "msg": {
            "angleStartDegrees": -180., "angleStepDegrees": 2., "minRange": .05, "maxRange": 10.,
            "ranges": r.tolist(), "hits": hit.tolist(),
            "scannerX": o[0], "scannerZ": o[1], "scannerForwardX": math.cos(th), "scannerForwardZ": math.sin(th),
            "odomX": od[0], "odomZ": od[1], "odomForwardX": math.cos(oth), "odomForwardZ": math.sin(oth),
            "odomAvailable": True}})

    def true_p(self):
        return self.root + 0.334 * np.array([-math.sin(self.th), math.cos(self.th)])

    def close(self):
        self.alive = False
        for c in (self.wheel, self.lidar, self.camera, self.arm):
            c.s.close()
