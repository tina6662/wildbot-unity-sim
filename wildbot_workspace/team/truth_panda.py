"""開發工具：列出哪隻熊貓何時被夾住，以及最後位置。"""
import json
rows = [json.loads(l) for l in open("output/truth.jsonl") if l.endswith("}\n")]
last = {}
for r in rows:
    for k, (g, p) in r["pandas"].items():
        if last.get(k, 0) != g:
            print(f"t={r['t']:.1f} {k} isGrabbed={g} {p}")
        last[k] = g
for k, (g, p) in rows[-1]["pandas"].items():
    moved = sum((a - b) ** 2 for a, b in zip(p, rows[0]["pandas"][k][1])) ** .5
    if moved > .02:
        print(f"最後 {k} isGrabbed={g} {p} 在藍色區內={abs(p[0] + 1.65) <= .3 and abs(p[2] - 1.5) <= .3}")
print("最後車身中心", rows[-1]["bodies"]["upper_blue_v1_1"][1])
