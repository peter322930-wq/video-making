# 情境動畫解說

適合想用生活問題講解原理、服務或操作的人。先讓觀眾看懂角色卡在哪裡，再給他一個能自己驗證的答案。例如朋友說「我寄兩箱，為什麼會分開到？」觀眾就有理由去看分揀與交接。涉及真實訂單時先核對紀錄，不能拿示意流程當成延誤原因。

## 先選敘事方式

| 說法 | 選項 | 使用時機 |
| --- | --- | --- |
| 標準介紹、直接示範、不要角色 | `--presentation standard`，也是預設 | 看完要立即照著操作、簡短企業簡報、重視連續畫面 |
| 情境動畫解說、故事版、維思維風格 | `--presentation story` | 角色有一個可以消除的誤解，想看對話反應、圖解和結果 |
| 先讓我選、列出風格 | `python scripts/studio.py styles` | 用使用者的題材各給一個開場，等對方選定再製片 |

「維思維」是辨識使用者意圖的參考名稱。用原創人物、口白、聲音與構圖。勿搬用頻道識別、片頭、錄音、人物形象或參考片畫面。若偏好混搭，例如「保留角色開場，中段完整示範，不要段子」，把需求記入製作單。這些選擇適用於本次介紹片，音樂 PV、轉檔及其他工程照各自流程。

## 情境版的分鏡做法

1. **先讓觀眾認出情境。** 用地點、時間和一個反覆出現的道具交代問題。故事可從兩人吃飯、等車或比較兩張訂單開始。長片可在人物近景之前加一鏡環境全景，短片直接問。
2. **一個人講，另一個人接。** 先在一側留臉與手勢，另一側留氣泡。第一句寫已知條件，第二句才拋疑問。反打時換側，讓朋友用反問點出遺漏的條件。保留聽者愣住或改口的一小段空白。
3. **用視覺證據解釋。** 產業片沿同一件物品追蹤流向，企業片呈現客戶準備、服務交接和可核對的結果。抽象概念可用大字提問，接一幅逐步補齊的圖解，再停一下揭曉。網站片以真實截圖、影片和操作前後變化為主，箭頭對準畫面原有的入口，人物退場。
4. **回到最初那個人。** 讓他做出一件不同的事，例如重算出發時間、準備一張單據。角色能具體說出改變，觀眾才知道答案有什麼用。時間充裕時加一個短反應或視覺笑點，避免複述旁白。
5. **配音後再鎖剪點。** 氣泡跟著角色的該句出現，底部字幕逐句替換。圖解只保留關鍵字。用手機大小回看兩行長句、按鈕和停頓。閉眼聽人名、專有名詞、量詞和數字，再核對嘴形有沒有在音樂或停頓時誤動。

內建產生器先給兩鏡角色對話、中段範例圖解或驗證過的網頁、最後一鏡角色回應。正式製作時由 Agent 依題材換入正確素材、台詞與場景，補齊必要的全景、比喻、計算與趣味鏡頭。程式不會從一個網址自動畫出全套客製角色或劇情。

## 直接試用

指令從技能根目錄執行，輸出到不同空目錄。基礎版只需一般相依套件及支援中文字的字型，含配樂、氣泡與表情。加入 `--narrate` 才會為範本生成中文語音和嘴形，需另依[語音安裝與使用權說明](website.md)準備相依套件。可加 `--model 本機路徑.onnx`。

```sh
python scripts/studio.py styles
python scripts/studio.py init work/direct --intro industry
python scripts/studio.py init work/story --intro industry --presentation story
python scripts/studio.py check work/story
python scripts/studio.py render work/story --out work/story-cut
python scripts/studio.py init work/voiced --intro company --presentation story --narrate
python scripts/studio.py render work/voiced --out work/voiced-cut
```

三個 `--intro` 題材為 `industry`、`company`、`website`。它們都使用虛構物流素材。若有實際網址，改走下一段的擷取流程。只需換顏色、字體與動作強弱時，沿用 `check` 或 `render` 的 `--style 路徑.json`。已建立的工程會讀取原分鏡，調色不會增刪角色鏡頭。

### 網址加角色

網站模式會配音。只有網址也可做，沿用[公開擷取、資料核實與使用界線](website.md)。兩階段工作時，要在擷取和合成兩次命令都指定 `story`。

```sh
python scripts/website.py "https://www.w3.org/zh-hans/" --presentation story --capture-only --out work/review
python scripts/website.py --from-capture work/review --presentation story --out work/web-story
python scripts/website.py --from-capture work/review --presentation standard --out work/web-direct
```

第一次只擷取。Agent 看過 `screens/` 和 `capture.json` 後，將中段操作寫在 `script.json`，將提問、回應與收尾寫在 `dialogue.json`。對話初稿只在有對應結果時取用通過過濾的短連結名稱。只看見首頁就介紹首頁，不虛構下一步。第二、三行以同一份截圖製作兩種版本。省略 `--capture-only` 可以單次直接製作，交付前一樣要看過畫面和講稿。

### 自訂對話與讀音

把以下 JSON 另存成 `work/lines.json`。三個欄位各放一或兩句，每句顯示 1 至 18 字。需要指定念法時使用一組 `text` 和 `spoken`，後者最長 60 字。只會把 `text` 寫入氣泡與字幕。請讓讀音與字幕語意一致。

```json
{
  "question": ["我寄了兩箱，", "為什麼要分開查？"],
  "reply": ["看看寄件單上，", "有幾個追蹤號碼？"],
  "ending": [{"text": "原來有 2 個號碼！", "spoken": "原來有兩個號碼！"}, "我分開查查。"]
}
```

```sh
python scripts/studio.py init work/my-cut --intro website --presentation story --dialogue work/lines.json --narrate
python scripts/studio.py render work/my-cut --out work/my-final
```

以上是對白格式範例。正式示範兩筆查件前，另備能呈現兩個號碼和兩次查詢的去識別畫面。網站模式也可用 `--dialogue` 指定檔案，優先於 `--from-capture` 內的對話。製作後改原始對白需重新生成到新目錄，逐句 WAV 和 `project.json` 都會重新對齊。直接編輯 `project.json` 只改渲染時間軸，不會重配音。

## 自由插入角色鏡頭

[時間軸](project.md)仍使用版本 1。每個角色鏡頭在 `kind: solid` 上新增 `dialogue` 物件。角色和氣泡由本版渲染器繪製。鏡頭示意如下。

```json
{
  "start": 0, "end": 210, "kind": "solid",
  "dialogue": {"actor": "lin", "side": "right", "pose": "surprise"}
}
```

同一時段要有一至兩筆完整落在鏡內的 `cues`。例如 `{"start": 20, "end": 140, "layout": "subtitle", "text": "還有回程呢？"}`。每個氣泡沿用該句字幕，從起幀持續到換鏡，底部描邊字幕在出幀消失。對話不可疊用 `beats`、背景圖、`color`、`fit` 或重點框，旁白與網站截圖請另開鏡頭。一般的 `subtitle` 可分組顯字。

- `actor` 選 `kai` 或 `lin`，`side` 選 `left` 或 `right`，`pose` 選 `ask`、`explain`、`smile` 或 `surprise`。可在同一工程換姿勢與人物。樣式檔 `motion: 0` 停止自動眨眼、平移及彈入，保留已設定的說話口型。
- `mouth` 可省略。配音時會在 `dialogue` 內加入長度等於鏡頭幀數的字串，每幀以 0 至 9 表示開口幅度。以混音前的人聲能量取樣，沒有音素級嘴形，預設兩位角色共用同一語音模型。重剪後需同步更新或移除此字串。
- `story.py` 組裝對話，`story_art.py` 處理氣泡、正反打與鏡頭，`story_room.py` 和 `story_actors.py` 是可替換的原創插畫程式。保留人物在一側、氣泡在另一側、字幕在底部的可讀區域。

## 取捨和回退

情境版增加角色戲與秒數，短廣告、嚴格時限或要求連續螢幕錄影時優先考慮標準版。在相同畫面來源上比較開場能否說清問題、中段有沒有遮住操作、結尾是否解答，另外檢查新增時長。這是供選用的風格，未宣稱普遍改善。回退時保留舊目錄，從同一原始素材或擷取資料夾以 `--presentation standard` 另建一版。若舊版 Agent 不認識新欄位，改用更新後的技能渲染。
