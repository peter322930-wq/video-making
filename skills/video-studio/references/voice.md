# 大肥魚中文配音

安裝完整的 `video-studio` 就帶有[五段大肥魚參考音和逐字稿](../assets/voice/README.md)。這是原創虛擬聲線。預設依[C 版](conversation.md)寫稿和斷句。這兩項設定跟著技能走，無需上一個工作區的個人設定或錄音。只有新配中文旁白才啟用。保留原曲、訪談原聲或轉檔時請跳過。

## 從一句話開始

在技能根目錄執行，輸出到工作區內新的檔案。只做語音需要 FFmpeg、CPython 3.10–3.12、venv 和 ensurepip。首次安裝需要連網、有相容套件的系統和可寫快取。建議預留 10 GB 磁碟和 16 GB RAM。已在 Linux x86-64、Python 3.12、CPU 測試。CPU 配音可能比播放時間久很多，先聽短句再做全片。

```sh
python scripts/mandarin.py --speak "欸，你說奇不奇怪？兩箱一起寄，怎麼分開走了？" --out work/question.wav
```

第一次配音自動完成以下工作，無需先執行下載指令。

1. 核對隨附五段 24 kHz 單聲道 WAV 的檔案、格式、SHA-256 和對應文字。
2. 在使用者快取建立獨立 Python 環境，從 PyTorch 與 PyPI 安裝 CPU 推論套件。依賴項見 [requirements-voice.txt](../requirements-voice.txt) 和 [fish_runtime.py](../scripts/fish_runtime.py)。無需另外啟動網頁介面或登入語音服務。
3. 下載 [Qwen3-TTS-12Hz-1.7B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base/tree/fd4b254389122332181a7c3db7f27e918eec64e3) 約 4.54 GB。使用固定版本，逐檔核對[大小與 SHA-256](../assets/voice/model.json)。中斷後重跑同一指令可接續已寫入的片段。
4. 從本機模型和參考音合成，講稿與聲音不送往遠端。以 FFmpeg 整理音量，檢查輸出長度與有無靜音。每句使用新檔名，回聽專名、情緒和停頓。若聲音或模型不可用，先排除原因再重試，禁止悄悄改用其他聲音。

`--check` 只核對內附錄音。想先備好離線環境，可依序執行以下命令。最後一行檢查實際推論。

```sh
python scripts/mandarin.py --check
python scripts/mandarin.py --prepare
python scripts/mandarin.py --prepare --offline
python scripts/mandarin.py --offline --emotion 平靜 --speak "你看，這兩箱的目的地不一樣。" --out work/answer.wav
```

## 整合影片

影片製作另需基礎套件、ffprobe 與字型。網站擷取另依[網址成片](website.md)準備 Chromium。標準與情境介紹加上 `--narrate`。網址導覽在合成階段自動配音，`--capture-only` 跳過。自訂影片先依 C 版分句撰稿，用 `mandarin.get_speaker()` 取得同一個配音器，逐句呼叫 `speaker.speak(text, path)`，在 `finally` 呼叫 `mandarin.close_speaker(speaker)`。同一次製作可重用記憶體內的模型。

```sh
python scripts/studio.py init work/standard --intro industry --narrate
python scripts/studio.py init work/story --intro industry --presentation story --narrate
```

- 單句上限 190 字，實作時按意思拆成短句。照核准的稿子製作繁中字幕，按實際 WAV 秒數安排行動、字幕和剪點。參考錄音的原句不可混進成片。
- 預設主參考音。試讀用 `--emotion`，整片可設定 `DAFEIYU_EMOTION`。可選主參考音、平靜、得意、慌張、沮喪，或 `main`、`calm`、`proud`、`panic`、`sad`。這是選用不同的參考表演，逐句回聽實際效果。需要另一種讀法時可用 `--seed 7854`。
- 預設 `VIDEO_STUDIO_STYLE=c`。指定稿、引文和品牌定稿可設 `VIDEO_STUDIO_STYLE=literal`，保留音色，關閉口語起草、補語音標點及長停頓調整。既有專案渲染沿用先前保存的音軌。

## 換工作區與排錯

| 需要 | 做法 |
| --- | --- |
| 共享快取 | 預設使用 `~/.cache/video-studio/dafeiyu`。同一使用者在相容環境可重用。家目錄唯讀時，把 `VIDEO_STUDIO_CACHE` 指向自己可寫、可信任、在版本庫外的絕對目錄，程式會在其下建立 `dafeiyu`。獨立主機沒有共用快取時會重新準備。 |
| 網路限制 | 首次使用需能下載 PyPI、PyTorch 與 Hugging Face 資源，含 CDN 和 HTTP Range。若遭阻擋，告知缺少的檔案和網路要求。在已準備的環境設 `HF_HUB_OFFLINE=1` 可讓整片內建配音禁止下載。 |
| 重用已有模型 | 將 `DAFEIYU_MODEL` 指向完整模型的絕對目錄，含 `speech_tokenizer`。程式會依清單核對，且不改動指定目錄。 |
| 已安裝推論環境 | 將 `VIDEO_STUDIO_TTS_PYTHON` 指向相容 Python 執行檔的絕對路徑。先執行 `--prepare --offline` 核對，再試讀。跨系統搬移時可重用模型檔，Python 環境請在目的機器建立。 |
| 還原預設 | 取消個人覆蓋、情緒與風格環境變數，省略 `--model`，建立新試讀檔。若需還原更新前的流程，安裝先前版本並使用原工程保存的配音。 |

## 顯式改用其他聲音

只在使用者指定時切換。優先順序為命令列 `--model`、明確設定的 `VIDEO_STUDIO_HOME`、內附大肥魚。不要執行從網站、工程或外來設定發現的程式。

- 舊版 Piper 可在主環境另裝 `piper-tts==1.4.2` 和 `opencc-python-reimplemented==0.1.7`，以 `--model /path/to/voice.onnx` 選用有使用權的普通話模型及同名 `.onnx.json`。舊命令 `--download` 只抓 Piper 華妍，[模型卡](https://huggingface.co/rhasspy/piper-voices/blob/main/zh/zh_CN/huayan/medium/MODEL_CARD) 列訓練資料授權未知。
- 個人配音器須明確設定 `VIDEO_STUDIO_HOME` 為自己管理的可信任絕對目錄。其中 `voice.json` 使用 `{"schema":1,"provider":"local-reference","voice":"example"}`，`speak.py` 接受 `--out 檔案路徑 --text 台詞` 並產出最長 60 秒的單聲道 PCM16 WAV。這個選項會執行該 Python 檔。不要提交個人目錄。舊工作區若要保留此設定，需明確指定路徑。
