"""開發工具：掃描手臂姿勢，記錄爪尖範圍與相機畫面，用來決定各任務的手臂角度。"""
import json
import sys
import time

from nav import default_data_dir
from unity_link import UnityLink

poses = [tuple(float(v) for v in a.split(",")) for a in sys.argv[1:]]
out = default_data_dir()
link = UnityLink()
link.wait(60)
time.sleep(4)
for a1, a2, g in poses:
    got = link.arm(a1, a2, g)
    row = json.loads(open(out / "truth.jsonl").read().splitlines()[-2])
    lo = [min(c[0][k] for c in row["claws"]) for k in range(3)]
    hi = [max(c[1][k] for c in row["claws"]) for k in range(3)]
    # 起始朝向 -z、P 在 (-1.649, 1.386)：前方距離 = 1.386 - z；離地高 = y + 0.15
    print(f"cmd ({a1:.0f},{a2:.0f},{g:.0f}) 實際 {[round(v) for v in got]} 前方 {1.386 - hi[2]:.3f}~{1.386 - lo[2]:.3f} "
          f"離地 {lo[1] + .15:.3f}~{hi[1] + .15:.3f} 左右 {lo[0] + 1.649:.3f}~{hi[0] + 1.649:.3f}", flush=True)
    (out / f"arm_{a1:.0f}_{a2:.0f}_{g:.0f}.jpg").write_bytes(link.jpeg())
link.close()
