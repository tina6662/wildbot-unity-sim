"""用模擬真值評估某次紀錄的定位誤差（只供事後分析）。"""
import json
import sys

import numpy as np

rows = [json.loads(line) for line in open(sys.argv[1])]
pose, truth = (np.array([r[k] for r in rows]) for k in ("pose", "truth"))
err = np.linalg.norm(pose[:, :2] - truth[:, :2], axis=1)
yaw = np.degrees(np.abs((pose[:, 2] - truth[:, 2] + np.pi) % (2 * np.pi) - np.pi))
print(f"位置誤差 中位 {np.median(err):.3f}  P90 {np.quantile(err, .9):.3f}  最大 {err.max():.3f} m；"
      f"航向 中位 {np.median(yaw):.2f}  最大 {yaw.max():.2f} 度")
for i in range(0, len(rows), max(1, len(rows) // 25)):
    print(f"{rows[i]['t']:6.1f} {rows[i]['state']} 估計 {np.round(pose[i], 3)} 真值 {np.round(truth[i], 3)} 內點 {rows[i]['inlier']:.2f}")
