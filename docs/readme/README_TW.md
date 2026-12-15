<div align="center">

# Video Subtitle Translator

*在自己的電腦上轉錄影片對白，並匯出乾淨、經過驗證的任何語言字幕。*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](../../pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](../../LICENSE)

[功能特色](#功能特色) • [快速開始](#快速開始) • [工作流程](#工作流程) • [模型](#選擇模型) • [參考資料](#參考資料) • [檢查與修復](#檢查與修復) • [開發](#開發)

[English](../../README.md) | [简体中文](README_CN.md) | **繁體中文** | [日本語](README_JA.md) | [한국어](README_KO.md) | [Bahasa Melayu](README_MY.md)

</div>

Video Subtitle Translator 使用 FFmpeg 擷取音訊，以 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 辨識語音，並產生 SubRip（`.srt`）檔案。這些檔案在寫入之前，會先檢查編號、時間和重疊情形。所有處理都在本機執行：不需要雲端 API、API 金鑰，也不會上傳任何內容。

> [!NOTE]
> Whisper 只能將語音翻譯成**英文**。若目標是其他語言（例如把日語語音做成中文字幕），工作流程會準備好 JSON 檔案，讓你手動或請助理填入經過審閱的翻譯。

## 功能特色

- **一個指令完成整個流程**：`run-subtitles.ps1` 會建立工作、擷取音訊、辨識語音、建置並驗證 SRT，下次執行時會重複使用已完成的步驟。
- **三種字幕模式**：原始語言轉錄、Whisper 翻譯成英文，或翻譯成任何語言的已審閱翻譯。
- **安全的輸出**：字幕會先在暫存檔中建置並驗證。建置失敗時，絕不會覆蓋現有的字幕。
- **檢查標記**：低信心度的片段、閱讀速度過快和過長的字幕條目都會列在 `review.json` 中。
- **針對性修復**：重新辨識一小段內容、找回遺漏的小聲語音，或重新調整字幕條目的時間，而不更動原始逐字稿。
- **找回遺漏的語音**：找出沒有辨識到字詞的區間，重新辨識，並將結果與另一個字幕檔案比較。
- **配合語言的排版**：對有空格的語言，以保留完整單字的方式換行；對中文、日文等文字，則使用較短的行。

## 運作原理

```mermaid
flowchart LR
    V[影片] -->|擷取| A["WAV 音訊<br/>單聲道，16 kHz"]
    A -->|轉錄| T["逐字稿<br/>source.LANG.jsonl"]
    T -->|翻譯| J["translations-*.json<br/>已審閱的文字"]
    T -->|建置| S[".srt 檔案"]
    J -->|建置| S
    S -->|驗證| OK[已驗證的字幕]
```

每支影片都在一個**工作**（job）中處理：這是位於 `jobs/<name>/` 的資料夾，內含 `job.json` 清單檔，記錄來源語言、任務、目標語言和檔案路徑。

## 快速開始

### 事前準備

- Python 3.11 或更新版本
- [uv](https://docs.astral.sh/uv/)
- 位於 `PATH` 中的 [FFmpeg](https://ffmpeg.org/)
- PowerShell 5.1 或更新版本，用於執行 `run-subtitles.ps1`

### 安裝

```powershell
uv sync
uv run python subtitle.py --help
```

第一次辨識時，會把所選的模型下載到 `.cache/whisper-models/`，所以需要連線一次。

### 執行

把影片放進 `media/`，然後執行一個指令：

```powershell
# 日語語音轉成英文字幕（Whisper 翻譯）
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

結果會是 `output/interview.en.srt`。

> [!TIP]
> 如果 Windows 封鎖了指令碼，請改用只對該處理程序生效的執行原則來執行：
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

在 CPU 上辨識需要一些時間。作為參考，一支長兩小時、約有 26 分鐘語音的影片，使用預設的 `turbo` 模型和 `-Threads 16`，花了 25–35 分鐘。

## 工作流程

| 模式         | 工作選項                 | 字幕文字的來源                 |
| ------------ | ------------------------ | ------------------------------ |
| 轉錄（預設） | `--task transcribe`      | 辨識出的語音，使用原始語言     |
| 翻譯成英文   | `--task translate`       | Whisper 對語音的英文翻譯       |
| 已審閱的翻譯 | `--target-language CODE` | 由你提供的翻譯，可為任何語言   |

### 以原始語言轉錄

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

省略 `-Language` 就會自動偵測語言。偵測到的語言會儲存在 `jobs/<name>/recognition.json`。

### 將語音翻譯成英文

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

請使用 `medium` 或 `large-v3`（此任務的預設值）。`turbo` 模型沒有針對翻譯訓練，CLI 會拒絕它。

### 提供已審閱的翻譯

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. 指令碼會辨識語音、寫出 `jobs/interview-zh/translations/translations-001.json`，然後暫停。
2. 在每個項目中填入翻譯後的文字。請保留數字的片段 ID。非語音的片段請用 `null` 省略。

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. 再執行一次相同的指令，就會建置並驗證 `output/interview-zh.zh.srt`。

辨識可能會遺漏語音。請在第一次執行時加上 `-Recover`，這樣檔案中也會包含[遺漏的語音](#找回遺漏的語音)，每一行都有完整的上下文。

空字串會中止建置。代碼 `zh` 並不會決定使用哪種文字，所以請依需求提供簡體或繁體中文。

> [!TIP]
> **用一次辨識產生多種語言。** 辨識是最慢的步驟。若要在不重新辨識音訊的情況下新增第二種目標語言：
>
> 1. 建立第二個工作：`uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. 把 `media/interview-zh.wav` 複製為 `media/interview-en.wav`。
> 3. 把 `source.ja.jsonl` 從 `jobs/interview-zh/` 複製到 `jobs/interview-en/`，**然後**再複製 `recognition.json`。如果逐字稿比 `recognition.json` 更新，指令碼會拒絕重複使用。
> 4. 以 `-Name interview-en` 執行 `run-subtitles.ps1`，並填寫新的翻譯檔案。

### 讓輸出檔名與影片同名

輸出檔案以工作名稱命名：`output/<name>.<language>.srt`；若工作使用自動偵測語言，則為 `output/<name>.srt`。因此自訂 `-Name` 會改變檔名。若要保留影片的名稱，讓播放器自動載入字幕，請在建置之前，先設定 `jobs/<name>/job.json` 中的 `output`：

```json
"output": "../../output/interview.zh.srt"
```

## 選擇模型

### 依語言組合推薦的模型

faster-whisper 執行的是 OpenAI 的 Whisper 模型，因此只能把語音翻譯成英文。若要得到最佳字幕，請使用對來源語言最準確的模型進行轉錄，再以文字形式提供翻譯。

| 來源 → 目標  | 辨識模型                   | 工作流程             | 單次處理選項                      |
| ------------ | -------------------------- | -------------------- | --------------------------------- |
| 日語 → 英文  | `large-v3-turbo`（預設）   | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 日語 → 中文  | `large-v3-turbo`（預設）   | `-TargetLanguage zh` | 無                                |
| 韓語 → 英文  | `large-v3`                 | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 韓語 → 中文  | `large-v3`                 | `-TargetLanguage zh` | 無                                |

```powershell
# 日語：預設的 turbo 模型辨識語音，再由你提供翻譯
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# 韓語：使用完整模型進行辨識
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# 單次處理的英文翻譯：不需提供文字，但品質較低
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

選擇這些設定的原因：

- **單次處理的翻譯品質粗糙。** [Whisper 論文](https://arxiv.org/abs/2212.04356)中，`large-v2` 在 FLEURS 語音轉英文的 BLEU 分數，日語為 18.9，韓語為 21.3（`medium`：14.9 和 19.2）。能看到整段對話的文字翻譯，通常會更好。
- **Turbo 無法翻譯。** 它是解碼器層數從 32 層減為 4 層的 `large-v3`，沒有針對翻譯訓練。CLI 會拒絕在 `--task translate` 中使用它。
- **日語辨識本來就很準確**（`large-v2` 的字元錯誤率為 5.3%），所以 turbo 能以很小的損失換取大幅的速度提升。
- **韓語辨識的錯誤較多**（`large-v2` 的詞錯誤率為 14.3%），所以完整的 `large-v3` 模型值得多花一些時間。如果更在意速度，可以先用一支影片試試 turbo。
- **一份逐字稿可供兩種目標語言使用。** 用一次辨識建立英文和中文的工作（請見[上方的提示](#提供已審閱的翻譯)）。

> [!NOTE]
> 在 CPU 上，`large-v3` 明顯比 turbo 慢：兩者的編碼器相同，但前者的解碼器大了八倍。處理大量影片之前，請先用一支影片測試。`distil-large-v3` 僅支援英文，不適用於日語或韓語。

### 所有模型

| 模型                       | 參數量 | 轉錄 | 翻譯成英文 | 適用情境                                           |
| -------------------------- | ------ | :--: | :--------: | -------------------------------------------------- |
| `tiny`                     | 39 M   |  是  |     是     | 快速試用                                           |
| `base`                     | 74 M   |  是  |     是     | 輕量轉錄                                           |
| `small`                    | 244 M  |  是  |     是     | 比 `medium` 更小的替代方案                         |
| `medium`                   | 769 M  |  是  |     是     | 參數較少的英文翻譯                                 |
| `large-v3` (`large`)       | 1.55 B |  是  |     是     | 英文翻譯的預設值；建議用於韓語辨識                 |
| `large-v3-turbo` (`turbo`) | 809 M  |  是  |     否     | 轉錄的預設值                                       |

- 轉錄時，若 `.cache/whisper-models/turbo` 資料夾存在就使用它，否則使用 `large-v3-turbo`。
- 僅支援英文的模型（`tiny.en`、`base.en`、`small.en`、`medium.en`）無法辨識其他語言，也無法翻譯。
- `--model PATH` 會載入本機的 CTranslate2 模型資料夾。
- 模型不會儲存在 `job.json` 中。如果不想使用預設值，請在 `transcribe`、`recover` 和 `recheck` 中再次傳入 `--model`。

若要列出已安裝的 faster-whisper 版本中的所有模型名稱：

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

各任務的支援情形依據 [Whisper 模型文件](https://github.com/openai/whisper#available-models-and-languages)。參數量並不等於記憶體需求。

## 參考資料

### `run-subtitles.ps1` 選項

| 選項              | 預設值         | 說明                                                              |
| ----------------- | -------------- | ----------------------------------------------------------------- |
| `-VideoPath`      | （必填）       | 影片檔案。路徑含有空格時請加上引號。                              |
| `-Name`           | 影片檔名       | 工作名稱。同一支影片的每種工作流程請使用新的名稱。                |
| `-Language`       | `auto`         | 來源語言代碼。                                                    |
| `-Task`           | `transcribe`   | `transcribe` 或 `translate`（僅限英文）。                         |
| `-TargetLanguage` | —              | 已審閱翻譯的語言。                                                |
| `-Model`          | 該任務的預設值 | 模型名稱或本機模型資料夾。                                        |
| `-Device`         | `cpu`          | `cpu`、`cuda` 或 `auto`。                                         |
| `-ComputeType`    | `int8`         | CTranslate2 運算類型。                                            |
| `-Threads`        | `6`            | CPU 執行緒數。                                                    |
| `-BatchSize`      | `4`            | 辨識的批次大小。                                                  |
| `-Recover`        | —              | 翻譯之前，重新辨識沒有字詞的區間。速度慢。                        |
| `-Force`          | —              | 重新擷取並重新辨識。會保留翻譯、修復和字幕條目覆寫。              |

對於既有的工作，指令碼會使用已儲存的語言、任務和目標。你傳入的設定必須與它們一致。模型和推論選項僅在執行辨識時生效。若要變更已完成工作的模型，請使用 `-Force` 或新的 `-Name`。

### `subtitle.py` 指令

執行 `uv run python subtitle.py <command> --help` 可查看所有選項。

| 指令               | 說明                                                                                     |
| ------------------ | ---------------------------------------------------------------------------------------- |
| `init VIDEO`       | 建立 `jobs/<name>/job.json`。選項：`--name`、`--language`、`--task`、`--target-language`。 |
| `extract JOB`      | 將單聲道、16 kHz、16 位元 PCM 音訊擷取到 `media/<name>.wav`。                            |
| `transcribe JOB`   | 搭配語音活動偵測，辨識整段錄音。                                                         |
| `gaps JOB`         | 列出沒有辨識到字詞的區間（`--min-gap`、`--start`、`--end`）。                             |
| `recover JOB`      | 不使用語音活動偵測，重新辨識這些區間（`--force`）。                                         |
| `translations JOB` | 建立翻譯檔案，並為沒有翻譯的片段 ID 加入空白項目。                                       |
| `split JOB`        | 在停頓處分割過長的字幕條目（`--max-duration`、`--pause`）。                                 |
| `build JOB`        | 套用修復和覆寫、建置 SRT、驗證它，並寫入 `review.json`。                                 |
| `validate SRT`     | 檢查 SRT 檔案的編號、時間戳記和重疊情形。                                                |
| `compare SRT REF`  | 列出另一個 SRT 中沒有對應字幕的行（`--anchor`、`--tolerance`）。                         |
| `recheck JOB`      | 重新辨識 60 秒以內的一段內容（`--start`、`--end`、`--replace-id`）。                     |
| `detect JOB`       | 列出安靜音訊中可能有語音的區間（`--start`、`--end`、`--threshold`、`--gain`）。          |
| `languages`        | 列出已安裝的 faster-whisper 版本支援的語言代碼。                                         |

除非加上 `--force`，否則 `extract` 和 `transcribe` 不會取代既有的檔案。

### 工作檔案

| 路徑                                           | 內容                                                                     |
| ---------------------------------------------- | ------------------------------------------------------------------------ |
| `jobs/<name>/job.json`                         | 工作設定和檔案路徑                                                       |
| `jobs/<name>/source.<lang>.jsonl`              | 逐字稿，每行一個片段（翻譯任務為 `translated.en.jsonl`）                 |
| `jobs/<name>/recognition.json`                 | 偵測到的語言和任務                                                       |
| `jobs/<name>/translations/translations-*.json` | 已審閱的翻譯，以片段 ID 作為鍵                                           |
| `jobs/<name>/transcript-repairs.json`          | 來自 `recover` 和 `recheck` 的片段                                        |
| `jobs/<name>/recovered-gaps.json`              | `recover` 已檢查的區間                                                      |
| `jobs/<name>/cue-overrides.json`               | 手動設定的字幕條目時間和文字                                                |
| `jobs/<name>/split-cues.json`                  | 由 `split` 分割的字幕條目                                                   |
| `jobs/<name>/review.json`                      | 上次建置的檢查標記                                                       |
| `media/<name>.wav`                             | 擷取出的音訊                                                             |
| `output/`                                      | 匯出的字幕（含 BOM 的 UTF-8）                                            |

> [!IMPORTANT]
> `build`、`split`、`gaps`、`recover`、`recheck` 和 `detect` 會讀取擷取出的 WAV 檔案：`build` 使用它的長度來限制字幕條目的時間。如果你刪除了 WAV，請先再次執行 `extract`。`run-subtitles.ps1` 會自動處理這件事。

`media/`、`jobs/` 和 `output/` 已排除在 Git 之外。如有需要，請另外備份。

## 檢查與修復

### 檢查標記

每次建置之後，`review.json` 會列出需要檢查的片段：

- **`confidence/readability`**：平均對數機率低於 -0.7、無語音機率高於 0.6，或每秒超過 12 個字元（中文、日文、粵語）或 20 個字元（其他語言）。
- **`cue longer than 8 seconds`**：在畫面上停留很久的字幕條目。

這些標記只是警告，不會中止建置。

### 找回遺漏的語音

完整辨識會使用語音活動偵測，它可能略過電話裡的聲音、小聲的語音，甚至正常的對話。`validate` 和 `review.json` 不會回報遺漏的語音。為指令碼加上 `-Recover`，即可重新辨識沒有字詞的區間：

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

如果不使用 `-Recover`，指令碼只會顯示尚未檢查的區間數量。你也可以在辨識之後、翻譯之前自行執行以下指令：

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps` 以字詞之間的間隔來測量，因為一個片段可能跨越一段遺漏語音的長區間。預設最小值為 4 秒。
- `recover` 會辨識每個區間，並在每個區間完成後儲存結果，因此可以隨時停止。下次執行會從尚未檢查的區間繼續。若要重新辨識所有區間，請使用 `--force`。這個步驟很慢：在 CPU 上使用 `large-v3` 時，86 秒的音訊大約需要 4 分鐘。
- `translations` 會為找回的片段建立新檔案。

請閱讀每一行找回的內容。在音樂或靜音處，辨識可能會編造出文字，例如「感謝觀看」。若要省略某一行，請將其翻譯設為 `null`。對於沒有翻譯的工作，請在 `transcript-repairs.json` 中清空該行的 `segments` 清單。

### 重新辨識困難的段落

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

時間是從影片開頭算起的秒數。若要新增被遺漏的段落，請省略 `--replace-id`。修復結果會寫入 `transcript-repairs.json`，新的片段會取得未使用的 ID。對於已審閱翻譯的工作，請再次執行 `translations` 並填寫新的項目。

### 找出小聲的語音

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

這些區間會儲存在工作資料夾的 `quiet-speech-intervals.json`。語音偵測可能漏掉耳語，也可能把其他聲音誤判為語音。

> [!WARNING]
> 在吵雜或非語音的段落中，辨識可能會編造出文字。請不要把這類文字當成可靠內容來翻譯。請檢查音訊，並以字幕的語言標示聽不清楚的字詞，例如 `[inaudible]` 或 `［聽不清］`。

### 分割過長的字幕條目

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split` 會在停頓處分割超過 8 秒的條目，以及被找回的行打斷的條目。`run-subtitles.ps1` 會在每次建置前執行它。結果儲存在 `split-cues.json` 中。請不要編輯此檔案，因為每次執行都會取代它。若要自行設定時間，請使用優先順序較高的 `cue-overrides.json`。翻譯文字依其相對位置放置，因此請檢查時間。修改翻譯後，請先再次執行 `split`，再執行 `build`；在此之前，`build` 會將該片段顯示為一個條目。

### 覆寫字幕條目時間

長時間的停頓可能使字詞的時間戳記失真。請在 `cue-overrides.json` 中取代某個片段的字幕條目：

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

覆寫不會更動逐字稿。空清單表示省略該片段。在已審閱翻譯的工作中，該片段仍然必須有翻譯項目。

### 與另一個字幕檔案比較

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare` 會列出另一個 UTF-8 SRT 中，在你的檔案裡沒有字幕的時間出現的行。兩個檔案可以使用不同的語言。如果另一個檔案對應不同的剪輯版本，請用 `--anchor 參考時間=影片時間` 提供對應的時間。一個錨點設定固定的偏移量，兩個錨點之間的時間以內插計算。有些行是畫面上的文字，因此也請查看影片。

## 開發

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Python 程式碼遵循 [`.claude/rules/python-style.md`](../../.claude/rules/python-style.md) 中的規則：Google 風格的 docstring、每個函式都有型別提示，並以 `pathlib.Path` 處理檔案路徑。
