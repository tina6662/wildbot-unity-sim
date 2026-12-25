"""任務程式共用的啟動與收尾。"""
import argparse
import contextlib
import time

from field import keepouts
from nav import Robot, ScanMap, default_data_dir, make_planner
from robot import Drive
from unity_link import UnityLink


@contextlib.contextmanager
def session(name, ports=None, need_map=True, wait=300):
    out = default_data_dir()
    path = out / "field_map.npz"
    if need_map and not path.exists():
        raise SystemExit("找不到地圖，請先執行 build_map.py")
    scan_map = ScanMap.load(path) if need_map else None
    link = UnityLink(ports)
    drive = None
    try:
        link.wait(wait)
        drive = Drive(link)
        yield Robot(link, drive, scan_map, make_planner(scan_map, keepouts()),
                    out / f"{name}_{time.strftime('%m%d_%H%M%S')}.jsonl")
    finally:
        if drive is not None:
            drive.close()
        link.close()


def parse_wait(doc):
    p = argparse.ArgumentParser(description=doc)
    p.add_argument("--wait", type=float, default=300, help="等待 Unity 按下 Play 的秒數")
    return p.parse_args().wait
