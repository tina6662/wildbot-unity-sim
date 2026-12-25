"""Unity <-> Python 通訊層。

Unity 端四個元件會主動連到本機的四個埠；這裡同時開四個 WebSocket 伺服器：
    9090 輪速    9091 相機    9092 LiDAR    9093 手臂
連線中斷（例如重新按 Play）時會自動等待重連。
"""
import base64
import hashlib
import json
import socket
import struct
import threading
import time

PORTS = {"wheel": 9090, "camera": 9091, "lidar": 9092, "arm": 9093}


def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        part = sock.recv(n - len(buf))
        if not part:
            raise ConnectionError("Unity 已斷線")
        buf += part
    return bytes(buf)


def _handshake(sock):
    req = bytearray()
    while b"\r\n\r\n" not in req:
        req += _recv_exact(sock, 1)
        if len(req) > 16384:
            raise ValueError("WebSocket 握手過長")
    key = next(line.split(":", 1)[1].strip() for line in req.decode("latin1").split("\r\n")
               if line.lower().startswith("sec-websocket-key:"))
    digest = hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
    sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  "Connection: Upgrade\r\nSec-WebSocket-Accept: "
                  + base64.b64encode(digest).decode() + "\r\n\r\n").encode())


def _frame(body, opcode=1):
    n = len(body)
    if n < 126:
        head = bytes((0x80 | opcode, n))
    elif n < 65536:
        head = bytes((0x80 | opcode, 126)) + struct.pack("!H", n)
    else:
        head = bytes((0x80 | opcode, 127)) + struct.pack("!Q", n)
    return head + body


class Channel:
    """一個埠：背景執行緒負責接受連線與收訊息，最新訊息以遞增編號保存。"""

    def __init__(self, name, port):
        self.name = name
        self._cond = threading.Condition()
        self._send_lock = threading.Lock()
        self._conn = None
        self._seq = 0
        self._last = None
        self._closed = False
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Windows 的 SO_REUSEADDR 會讓兩個程式同時占用同一埠，要改用獨占模式才會報錯
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        self._server.setsockopt(socket.SOL_SOCKET, exclusive or socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", port))
        self._server.listen(1)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self._closed:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            try:
                conn.settimeout(10)
                _handshake(conn)
                conn.settimeout(None)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with self._cond:
                    self._conn = conn
                    self._cond.notify_all()
                self._read(conn)
            except (OSError, ValueError, StopIteration):
                pass
            finally:
                with self._cond:
                    self._conn = None
                    self._cond.notify_all()
                conn.close()

    def _read(self, conn):
        message = bytearray()
        while True:
            first, second = _recv_exact(conn, 2)
            n = second & 0x7F
            if n == 126:
                n = struct.unpack("!H", _recv_exact(conn, 2))[0]
            elif n == 127:
                n = struct.unpack("!Q", _recv_exact(conn, 8))[0]
            mask = _recv_exact(conn, 4) if second & 0x80 else None
            data = _recv_exact(conn, n)
            if mask:
                key = (mask * (n // 4 + 1))[:n]
                data = (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(n, "big")
            opcode = first & 0x0F
            if opcode == 8:
                return
            if opcode == 9:
                with self._send_lock:
                    conn.sendall(_frame(data, 10))
                continue
            if opcode not in (0, 1):
                continue
            message += data
            if first & 0x80:
                parsed = json.loads(message.decode())
                message = bytearray()
                with self._cond:
                    self._seq += 1
                    self._last = parsed
                    self._cond.notify_all()

    @property
    def connected(self):
        return self._conn is not None

    def wait_connected(self, timeout):
        end = time.monotonic() + timeout
        while True:                   # 分段等待，Windows 上按 Ctrl+C 才停得下來
            with self._cond:
                if self._cond.wait_for(lambda: self._conn is not None, 0.3):
                    return True
            if time.monotonic() >= end:
                return False

    def send(self, payload):
        conn = self._conn
        if conn is None:
            raise ConnectionError(f"{self.name} 尚未連線")
        with self._send_lock:
            conn.sendall(_frame(json.dumps(payload, separators=(",", ":")).encode()))

    def request(self, payload, timeout):
        with self._cond:
            seq = self._seq
        self.send(payload)
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq > seq or self._conn is None, timeout):
                raise TimeoutError(f"{self.name} 逾時未回應")
            if self._seq == seq:
                raise ConnectionError(f"{self.name} 斷線")
            return self._last["msg"]

    def close(self):
        self._closed = True
        self._server.close()
        if self._conn is not None:
            self._conn.close()


class UnityLink:
    def __init__(self, ports=None):
        self.ch = {name: Channel(name, port) for name, port in (ports or PORTS).items()}

    def wait(self, timeout=300):
        print("等待 Unity 連線，請按 Play ...", flush=True)
        end = time.monotonic() + timeout
        for name, ch in self.ch.items():
            if not ch.wait_connected(max(0.1, end - time.monotonic())):
                raise TimeoutError(f"{name} 沒有連上（場景缺少對應元件？）")
        print("Unity 四個通道都已連線", flush=True)

    def wheels(self, left, right):
        self.ch["wheel"].send({"op": "publish", "topic": "/wheel_speed",
                               "msg": {"data": [left, right, left, right]}})

    def scan(self, timeout=5):
        return self.ch["lidar"].request({"op": "request", "topic": "/student/lidar/scan"}, timeout)

    def jpeg(self, timeout=5):
        msg = self.ch["camera"].request({"op": "request", "topic": "/student/camera/image"}, timeout)
        return base64.b64decode(msg["data"])

    def arm_send(self, axis1, axis2, gripper):
        """只送目標、不等結果。Unity 端每筆命令要 5 秒才會處理下一筆。"""
        self.ch["arm"].send({"op": "request", "topic": "/student/arm/control",
                             "msg": {"axis1": axis1, "axis2": axis2, "gripper": gripper}})

    def arm(self, axis1, axis2, gripper, timeout=15):
        """送出目標並等 Unity 回報（約 5 秒），回傳四個關節的實際角度。"""
        return self.ch["arm"].request({"op": "request", "topic": "/student/arm/control",
                                       "msg": {"axis1": axis1, "axis2": axis2, "gripper": gripper}},
                                      timeout)["afterDegrees"]

    def close(self):
        for ch in self.ch.values():
            ch.close()
