"""開發工具：列出門把與門板關節隨時間的真實角度。"""
import json
last = None
for line in open("output/truth.jsonl"):
    if not line.endswith("}\n"):
        continue
    r = json.loads(line); b = r["bodies"]
    row = (round(b["latch_V4_Row_forupdown_v7_1"][0], 0), round(b["door_slab_v14_1"][0], 0))
    if last is None or max(abs(row[0] - last[0]), abs(row[1] - last[1])) >= 3:
        print(f"t={r['t']:.1f} 門把 {row[0]} 度 門板 {row[1]} 度 車身 {b['upper_blue_v1_1'][1]}"); last = row
