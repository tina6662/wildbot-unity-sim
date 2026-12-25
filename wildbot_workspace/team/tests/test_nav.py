import math
import socket
import sys
import time
from pathlib import Path

import numpy as np

import field
import pytest

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]
from mock_unity import SEGMENTS, MockUnity
from nav import Robot, ScanMap, make_planner
from field import BRIDGE, HOME, in_home, keepouts
import build_map
import task2_bridge
from robot import Drive, wheel_command, wrap
from unity_link import UnityLink


def ideal_map():
    pts = [np.linspace(s[:2], s[2:], 1200) for s in np.array(SEGMENTS, float)]
    return ScanMap.build(np.vstack(pts), min_hits=1)


@pytest.fixture
def rig(request):
    opts = getattr(request, "param", {})
    socks = [socket.socket() for _ in range(4)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = dict(zip(("wheel", "camera", "lidar", "arm"), (s.getsockname()[1] for s in socks)))
    for s in socks:
        s.close()
    link = UnityLink(ports)
    sim = MockUnity(ports, **opts)
    link.wait(5)
    drive = Drive(link)
    m = ideal_map()
    yield Robot(link, drive, m, make_planner(m)), sim
    drive.close()
    sim.close()
    link.close()


@pytest.mark.parametrize("v,w", [(0, 1), (0, -1), (.2, .5), (-.2, .5), (-.2, -.5), (.3, 0)])
def test_wheel_command_roundtrip(v, w):
    """照 Unity 的還原公式，P 點應得到要求的速度。"""
    left, right = (x / 500 for x in wheel_command(v, w))
    f, t = (left + right) / 2, (left - right) / 2
    w_real = -t * (-1 if f < 0 else 1) * 1.5
    assert w_real == pytest.approx(w)
    assert f - w_real * 0.334 == pytest.approx(v)


def test_turn_in_place_keeps_p_still(rig):
    robot, sim = rig
    p0 = sim.true_p()
    assert robot.turn_to(math.pi / 2)
    time.sleep(0.2)
    assert np.linalg.norm(sim.true_p() - p0) < 0.03
    assert abs(wrap(sim.th - math.pi / 2)) < 0.05


@pytest.mark.parametrize("rig", [{}, {"odom_drift": 0.05, "noise": 0.01}], indirect=True, ids=["ideal", "drift5%"])
def test_round_trip(rig):
    robot, sim = rig
    home = tuple(sim.true_p())
    assert robot.go_to((0.0, -1.7), heading=-math.pi / 2)
    assert np.linalg.norm(sim.true_p() - (0.0, -1.7)) < 0.08
    assert robot.go_to(home)
    assert np.linalg.norm(sim.true_p() - home) < 0.08


def test_watchdog_stops_car(rig):
    robot, sim = rig
    robot.drive.set(0.2, 0)
    time.sleep(1.0)
    p = sim.true_p()
    time.sleep(0.5)
    assert np.linalg.norm(sim.true_p() - p) < 1e-6


@pytest.mark.parametrize("rig", [{"odom_drift": 0.02, "noise": 0.01}], indirect=True)
def test_build_map(rig):
    robot, sim = rig
    robot.loc.map, robot.planner = None, make_planner(None, keepouts())
    m, ok = build_map.build(robot)
    assert ok
    iy, ix = np.nonzero(m.occ)
    pts = np.column_stack((m.origin[0] + (ix + .5) * m.res, m.origin[1] + (iy + .5) * m.res))
    d, _, _ = ideal_map().lookup(pts)
    assert np.median(d) < 0.03 and np.quantile(d, 0.9) < 0.07


@pytest.mark.parametrize("rig", [{"odom_drift": 0.02, "noise": 0.01}], indirect=True)
def test_task2_crosses_bridge_and_returns(rig):
    robot, sim = rig
    robot.planner = make_planner(robot.loc.map, keepouts())
    track = []
    original = robot.sense
    robot.sense = lambda: (track.append(sim.true_p()), original())[1]
    assert task2_bridge.run(robot)
    t = np.array(track)
    on = t[(np.abs(t[:, 0]) < 0.95) & (t[:, 1] > BRIDGE[1]) & (t[:, 1] < BRIDGE[3])]
    assert on[:, 0].min() < -0.9 and on[:, 0].max() > 0.9
    assert np.abs(on[:, 1] - field.BRIDGE_Z).max() < 0.10
    assert in_home((*sim.true_p(), sim.th))
