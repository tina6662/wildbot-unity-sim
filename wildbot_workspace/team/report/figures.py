"""由最近一次各任務紀錄產生報告圖。"""
import glob, json, os, sys
sys.path.insert(0, ".")
import cv2
import numpy as np
import field, vision
from nav import ScanMap

latest = lambda n: max(glob.glob(f"output/{n}_*.jsonl"), key=os.path.getmtime)
S, X0, Z1 = 220, -2.1, 1.95
px = lambda x, z: (int((x - X0) * S), int((Z1 - z) * S))
m = ScanMap.load("output/field_map.npz")
PTS = [((i + .5) * m.res + m.origin[0], (j + .5) * m.res + m.origin[1]) for j, i in np.argwhere(m.occ)]
panels = []
for name, title in (("task1", "Task 1"), ("task2", "Task 2"), ("task3", "Task 3")):
    img = np.full((int(4.3 * S), int(4.2 * S), 3), 255, np.uint8)
    hx, hz = field.HOME_CENTER
    cv2.rectangle(img, px(hx - .3, hz + .3), px(hx + .3, hz - .3), (240, 205, 160), -1)
    x1, z1, x2, z2 = field.BRIDGE
    cv2.rectangle(img, px(x1, z2), px(x2, z1), (225, 225, 225), -1)
    for x, z in field.PLATFORMS.values():
        cv2.rectangle(img, px(x - .075, z + .075), px(x + .075, z - .075), (190, 190, 190), 1)
    for x, z in PTS:
        cv2.circle(img, px(x, z), 1, (60, 60, 60), -1)
    rows = [json.loads(l) for l in open(latest(name))]
    p = np.array([r["pose"] for r in rows])
    cv2.polylines(img, [np.array([px(*q[:2]) for q in p])], False, (200, 90, 20), 4, cv2.LINE_AA)
    cv2.circle(img, px(*p[0][:2]), 10, (60, 160, 40), -1, cv2.LINE_AA)
    cv2.circle(img, px(*p[-1][:2]), 10, (40, 40, 210), -1, cv2.LINE_AA)
    cv2.putText(img, title, (20, 45), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2, cv2.LINE_AA)
    panels.append(img)
    e = np.array([r["truth"] for r in rows]); d = np.linalg.norm(p[:, :2] - e[:, :2], axis=1)
    print(name, f"{rows[-1]['t']:.1f}s 誤差中位 {np.median(d)*100:.1f} P90 {np.quantile(d,.9)*100:.1f} 最大 {d.max()*100:.1f} cm")
cv2.imwrite("report/paths.png", np.hstack(panels))
a = cv2.imread("output/task1_panda.jpg")
for u, v, t, b, area in vision.find_pandas(a)[:1]:
    cv2.rectangle(a, (int(u) - 35, t - 35), (int(u) + 35, b + 12), (0, 0, 255), 2)
k = cv2.imread("output/task3_knob.jpg"); u, v, r = vision.find_knob(k)
cv2.circle(k, (int(u), int(v)), int(r) + 5, (0, 0, 255), 2)
cv2.imwrite("report/vision.jpg", np.hstack([a, cv2.imread("output/task1_backed.jpg"), k]))
