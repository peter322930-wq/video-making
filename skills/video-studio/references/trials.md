# 把新參考片變成可驗證的風格選項

在技能目錄操作。先完成[參考研究](study.md)，挑一個希望改善的問題。固定工作專案和素材，輸出都指向新的本機資料夾。

## 產生兩版樣式

```sh
python scripts/studio.py experiment work/new --study work/study/study.json --out work/trial
```

`A.json` 保存原樣式，`B.json` 只改一個值。`lock.json` 記錄提案依據和檔案校驗值。若參考片有切點，先試候選鏡頭中位時長的 12% 作為文字進場時間。若無切點或換算後與原值相同，試第一組候選 BPM 的半拍。以專案幀率取整，限制在 1 至 120 幀。閃白和倍速辨識都會影響估計。這只是待驗證的初值，不能當成參考片實測的進場時間。

若沒有有效建議，或想測試色彩、字級、運鏡等其他項目，可指定一個 `style.json` 鍵。值採 JSON 語法，以下為兩個獨立的實驗。

```sh
python scripts/studio.py experiment work/new --study work/study/study.json --out work/faster --set entry_frames=8
python scripts/studio.py experiment work/new --study work/study/study.json --out work/color --set 'accent="#CB4054"'
```

## 做兩輪獨立比較

只編輯試驗目錄中的 `trial.json`。填入 `reviewer` 的匿名代號或自評標記，`hypothesis` 寫下觀察時間、適用條件與預期改善。先選定一個 `target`。可選 `clarity` 清晰度、`sync` 聲畫同步、`focus` 視線與動作，或 `pacing` 全段節奏。

`windows` 預設取開頭及末尾各最多八秒。調整成同一專案中兩段不同、確實用到該設定的內容，按先後排列且不可重疊。幀號從 0 開始，含 `start`、不含 `end`。用同一對起訖幀各渲染 A、B。以下示範第一段，請依評分卡修改幀號，第二段同樣輸出至不同目錄。

```sh
python scripts/studio.py render work/new --style work/trial/A.json --start-frame 0 --end-frame 120 --out work/one-a
python scripts/studio.py render work/new --style work/trial/B.json --start-frame 0 --end-frame 120 --out work/one-b
```

依[評分規則](iteration.md)看完每段兩版再填表。每個 `scores` 項目都要有 A、B 的 0 至 2 整數分數、原專案內對應的 `frame` 和比較兩版的 `note`。每段的 `checks` 也要逐項填入布林值。兩版都確認無缺幀、音訊異常、隱私外洩、令人不適的閃爍後，對應的 `frames_ok`、`audio_ok`、`privacy_ok`、`flashing_ok` 才能填 `true`。未觀看、未聽過或無法查證時留空，交給下一位評審，不要猜分。

## 決定與回退

評審明確選擇後，將 `decision` 填為 `accept` 或 `keep`。

```sh
python scripts/studio.py decide work/new --trial work/trial --out work/result
```

- 缺漏、時間越界、專案、樣式或素材變更會停止評估。重新建立實驗，避免混用不同版本的素材。
- 完整評估產生 `report.json`。當且僅當評審選擇 `accept`、兩段目標都進步、其他項目不退步、B 無任何 0 分且所有檢查都通過，才另存 `accepted.json`。程式核對的是評審填寫的證據，無法代替實際觀看。
- 採用時在下一次渲染指定 `--style work/result/accepted.json`。省略即可回到原專案樣式。若測試的是字型，其他專案也需具備該相對路徑下有權使用的字型。
- 不會自動更動專案、共享技能或 GitHub。報告包含評語，請勿寫入私人路徑或個資。跨專案只移交去識別化的設定、條件及驗證結果。
