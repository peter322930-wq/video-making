# 720p 交付與檢查

請從本技能的根目錄執行。需要 Python 3、含 libx264 的 FFmpeg 及 ffprobe。來源應為一軌 SDR 影片，另可有一軌聲音。若有字幕、封面或其他音軌，先確認要如何保留並選好交付用的影像和聲音。

```bash
python scripts/deliver.py master.mov --out delivery
python scripts/deliver.py master.mov --out preview --target-mb 30
python scripts/deliver.py final.mp4 --out audit --verify-only --fps 60000/1001 --split-mb 99
```

- 每次選新的輸出目錄。原檔保持不動。預設輸出 `video-720p.mp4` 和 `report.json`，如已有同名檔案便停止。畫面依顯示比例縮放並補黑邊至 1280 × 720，使用 H.264 CRF 20、yuv420p 和 faststart。
- 保留原有固定幀率。可變幀率來源需明示 `--fps`，例如 `60` 或 `30000/1001`。改幀率會重複或捨棄影格。AAC-LC 音軌直接複製並核對資料，其他音軌改為 48 kHz AAC-LC，最多雙聲道，目標 192 kbps。無音軌則維持無聲。
- `--target-mb` 改用兩次編碼，預留音訊與容器空間。1 MB 為 1,000,000 位元組。若音訊已耗盡預算或結果超標，請調整上限再執行。
- `--verify-only` 直接檢查既有 720p MP4，不另存影片。此時 `--fps` 和 `--target-mb` 僅核對幀率及大小上限。
- `--split-mb` 另將影片裝入 ZIP，按指定的 MB 上限分卷。每卷均有 SHA-256，也會核對按順序合併的 ZIP 與解出的影片。將全部分卷放在同一資料夾，保留檔名，以 7-Zip 開啟 `.zip.001` 解壓縮。

交付前確認結束碼為 0，且報告的 `ok` 為 true。`checks` 會列出封裝、畫幅、逐幀顯示時間戳、音畫長度、faststart 和全片解碼等檢查。音畫起點、終點與時長偏差的容許值取 80 毫秒和兩幀中較長者。`sha256` 為 MP4 的校驗值。仍應抽看開場、快切與片尾，確認構圖、文字可讀性和實際聽感。
