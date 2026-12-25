# WildBot Unity 模擬：錄影步驟

1. Unity Hub 開啟 `PhysicalAI_final_project`（2023.1.22f1）。
2. 開始螢幕錄影，畫面同時包含 Unity 的 Game 視窗與終端機。
3. 在本資料夾啟動程式（先啟動，會等 Unity 連線）：
   - `pixi run task1`
   - `pixi run task2`
   - `pixi run task3`
4. 在 Unity 選單按 `Tools > Team > Play Task 1`（任務二、三用 `Play Task 2+3`）。
5. 終端機顯示完成後停止錄影，再按一次 Play 停止。每次執行都要重新 Play。

地圖在 `output/field_map.npz`；需要重建時，重新 Play 後執行 `pixi run map`（約 70 秒）。
報告草稿：`report/report.html`，圖由 `report/figures.py` 產生。
