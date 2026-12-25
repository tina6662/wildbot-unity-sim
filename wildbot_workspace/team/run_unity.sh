#!/bin/zsh
# 開發用：背景啟動 Unity 並直接進入 Play。用法: run_unity.sh task1|task23
ROOT=${0:A:h}/../..
case $1 in task1) M=PlayTask1;; task23) M=PlayTask23;; *) echo "task1|task23"; exit 2;; esac
mkdir -p ${0:A:h}/output
export WILDBOT_TRUTH_LOG=${0:A:h}/output/truth.jsonl
exec /Applications/Unity/Hub/Editor/2023.1.22f1/Unity.app/Contents/MacOS/Unity -batchmode \
  -projectPath "$ROOT" -executeMethod TeamTools.$M -logFile ${0:A:h}/output/unity.log
