#!/bin/zsh
# 開發用：開一個全新的 Unity Play，跑完指定程式後關閉。用法: run_sim.sh task1|task23 程式.py [參數]
cd ${0:A:h}; scene=$1; shift
./run_unity.sh $scene >/dev/null 2>&1 & U=$!
trap "kill $U 2>/dev/null; wait $U 2>/dev/null" EXIT
PYTHONUNBUFFERED=1 .pixi/envs/default/bin/python "$@"
