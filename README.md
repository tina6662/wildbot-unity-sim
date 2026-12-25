# WildBot 期末專案：Unity 模擬

三個任務的自主控制程式已完成，都在 Unity 裡跑成功過。**剩下錄影、上傳影片、填完報告並繳交。**

## 還沒做的事

請在負責的項目後面寫上名字，做完打勾。

- [ ] 在 Unity 編輯器視窗試跑三個任務（目前只在 Mac 的背景模式跑過）　負責人：
- [ ] 錄任務一：夾熊貓並帶回起始區　負責人：
- [ ] 錄任務二：過橋並返回起始區　負責人：
- [ ] 錄任務三：壓門把並推開門　負責人：
- [ ] 上傳三段影片，權限設成「知道連結的人都能看」，用無痕視窗確認打得開　負責人：
- [ ] 在 `report/report.html` 填組別、組員和三個影片連結（黃底處），輸出 PDF　負責人：
- [ ] 全組看過報告後繳交　負責人：

每段影片都要**連續、不剪接，全程不能手動控制**；每個任務成功一次就有分，失敗重錄即可。

## 目前進度

| 任務 | 配分 | 結果 | 時間 | 目前程式成功次數 |
|---|---|---|---|---|
| 一、熊貓 | 10 | 夾起藍色平台的熊貓，帶回起始區 | 約 51 秒 | 1 次 |
| 二、過橋 | 10 | 上橋、下橋，回到起始區 | 約 38 秒 | 2 次 |
| 三、開門 | 10 | 壓下門把，門推開 53° | 約 40 秒 | 2 次 |

已完成的還有：場地地圖、12 項模擬測試、報告草稿（`report/report.pdf`）。

## 安裝（Windows，每台電腦做一次）

需要 64 位元 Windows 10/11，建議預留 20 GB 以上空間。以下指令都在 **PowerShell** 執行。這個 repo 只有我們寫的部分，要合併進課程專案才能執行。

1. 安裝 Git（含 Git LFS）和 pixi，**裝完關掉 PowerShell 再重新開啟**：
   ```powershell
   winget install --id Git.Git -e
   winget install --id prefix-dev.pixi -e
   ```
2. 安裝 [Unity Hub](https://unity.com/download)，登入並啟用免費的 Personal 授權，再安裝 [**Unity 2023.1.22f1**](https://unity.com/releases/editor/whats-new/2023.1.22f1)。版本要完全一樣。
3. 下載課程專案和這個 repo。請放在 `C:\WildBot`：路徑太長或放在 OneDrive（包含桌面、文件）容易出錯。
   ```powershell
   mkdir C:\WildBot
   cd C:\WildBot
   git lfs install
   git config --global core.longpaths true
   git clone https://github.com/LEO5166888/PhysicalAI_final_project.git
   git clone https://github.com/tina6662/wildbot-unity-sim.git
   ```
   課程專案約 1.9 GB，會下載很久。如果中途斷線，刪掉下載到一半的 `PhysicalAI_final_project` 再重新 clone。
4. 把我們的檔案合併進課程專案：
   ```powershell
   Copy-Item -Recurse -Force wildbot-unity-sim\Assets, wildbot-unity-sim\wildbot_workspace PhysicalAI_final_project\
   ```
5. 安裝 Python 套件並測試（不需要另外裝 Python，也不需要開 Unity）：
   ```powershell
   cd C:\WildBot\PhysicalAI_final_project\wildbot_workspace\team
   pixi run test
   ```
   最後看到 `12 passed` 就是正常。
6. 用 Unity Hub 的 `Add project from disk` 開啟 `C:\WildBot\PhysicalAI_final_project`，等第一次匯入完成（可能要十幾分鐘以上）。上方選單出現 `Tools > Team` 就代表合併成功。

## 錄影步驟

筆電請先接上電源，關掉其他吃效能的程式。

1. 開始錄整個螢幕，畫面同時拍到 Unity 的 Game 視窗和 PowerShell。可用 Windows 11 的剪取工具（`Win + Shift + R`）或 OBS；**不要用 `Win + G`**，它只會錄單一視窗。
2. 在 PowerShell 啟動程式，它會等 Unity 連線（最多 5 分鐘）：
   ```powershell
   cd C:\WildBot\PhysicalAI_final_project\wildbot_workspace\team
   pixi run task1
   ```
3. 在 Unity 選單開始模擬，之後不要碰鍵盤控制車子：

   | 任務 | PowerShell 指令 | Unity 選單 |
   |---|---|---|
   | 一 | `pixi run task1` | `Tools > Team > Play Task 1` |
   | 二 | `pixi run task2` | `Tools > Team > Play Task 2+3` |
   | 三 | `pixi run task3` | `Tools > Team > Play Task 2+3` |

4. PowerShell 顯示成功訊息後，停止錄影，再停止 Play。

每次重跑都要先停止 Play 再重新開始，讓車回到起點。要中斷程式按 `Ctrl + C`。

> Mac（Apple 晶片）也能用：指令相同，第 4 步改成 `cp -R wildbot-unity-sim/Assets wildbot-unity-sim/wildbot_workspace PhysicalAI_final_project/`，不要用 Finder 取代資料夾。

## 輸出報告

用 Chrome 開啟 `report/report.html`，列印並另存為 PDF（關閉頁首頁尾、開啟背景圖形）。報告裡的時間和誤差來自已完成的測試，影片的時間可能略有不同。

## 可能遇到的問題

| 狀況 | 處理 |
|---|---|
| 顯示「啟動定位失敗」 | 停止 Play，重新執行程式再按 Play |
| 過橋時車卡在上橋接縫 | 程式會退回重試，但這段還沒在 Unity 實際觸發過；沒過就重錄 |
| 一直停在「等待 Unity 連線」 | 確認 Unity 已按 Play，而且開的是對應的場景 |
| 啟動時出現 `WinError 10048` 或 `10013` | 連接埠 9090–9093 被占用：關掉其他還在跑的任務程式；不行就重新開機 |
| 找不到 `pixi` 或 `git` 指令 | 關掉 PowerShell 再重新開啟 |
| 模型是粉紅色或缺少物件 | 在 `PhysicalAI_final_project` 執行 `git lfs pull`，再重開 Unity |
| 車子走得不穩或常失敗 | 多半是電腦太慢：接電源、關掉其他程式、把 Game 視窗縮小後再試 |
| 修改程式後想檢查 | 執行 `pixi run test`，約 1–2 分鐘，不需要 Unity |

## 程式位置（`wildbot_workspace/team`）

| 檔案 | 內容 |
|---|---|
| `task1_panda.py`、`task2_bridge.py`、`task3_door.py` | 三個任務的流程 |
| `nav.py`、`nav_map.py`、`robot.py` | 定位、路徑規劃、車輪控制 |
| `vision.py` | 熊貓與門把的顏色辨識（沒有使用 YOLO） |
| `field.py` | 場地尺寸與起始區位置 |
| `unity_link.py`、`session.py` | 與 Unity 連線 |
| `build_map.py`、`output/field_map.npz` | 建圖程式與已建好的地圖 |

LiDAR 訊息裡附有模擬器的真實位置，我們只用來事後評估誤差。**修改程式時請不要拿它來控制車子。**
