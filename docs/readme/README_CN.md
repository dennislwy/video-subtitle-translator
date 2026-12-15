<div align="center">

# Video Subtitle Translator

*在本机转录视频对白，并导出干净、经过验证的任意语言字幕。*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](../../pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](../../LICENSE)

[功能特性](#功能特性) • [快速开始](#快速开始) • [工作流](#工作流) • [模型](#选择模型) • [参考](#参考) • [审查与修复](#审查与修复) • [开发](#开发)

[English](../../README.md) | **简体中文** | [繁體中文](README_TW.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | [Bahasa Melayu](README_MY.md)

</div>

Video Subtitle Translator 使用 FFmpeg 提取音频，通过 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 识别语音，并生成 SubRip（`.srt`）文件。文件在写入前会检查编号、时间和重叠。所有处理都在本地运行：无需云端 API、API 密钥，也不会上传任何内容。

> [!NOTE]
> Whisper 只能将语音翻译成**英语**。对于其他目标语言（例如把日语语音翻译成中文字幕），工作流会准备好 JSON 文件，由你手动或借助助手填入经过审校的译文。

## 功能特性

- **一条命令完成工作流**：`run-subtitles.ps1` 会创建作业、提取音频、识别语音、构建并验证 SRT，下次运行时会复用已完成的步骤。
- **三种字幕模式**：原语言转录、Whisper 翻译成英语，或翻译成任意语言的审校译文。
- **输出安全**：字幕先在临时文件中构建并验证。构建失败时不会覆盖已有字幕。
- **审查标记**：低置信度片段、阅读速度过快和过长的字幕条目都会列在 `review.json` 中。
- **针对性修复**：重新识别一小段内容、找回漏掉的低音量语音，或调整字幕条目的时间，而不改动原始转录文本。
- **找回漏掉的语音**：找出没有识别到词语的区间，重新识别，并将结果与另一个字幕文件进行比较。
- **按语言调整排版**：对有空格分词的语言按单词换行，对中文、日语等文字使用更短的行。

## 工作原理

```mermaid
flowchart LR
    V[视频] -->|提取| A["WAV 音频<br/>单声道，16 kHz"]
    A -->|转录| T["转录文本<br/>source.LANG.jsonl"]
    T -->|译文| J["translations-*.json<br/>审校后的文本"]
    T -->|构建| S[".srt 文件"]
    J -->|构建| S
    S -->|验证| OK[已验证的字幕]
```

每个视频都在一个**作业**中处理：作业是 `jobs/<name>/` 下的文件夹，其中的 `job.json` 清单保存源语言、任务、目标语言和文件路径。

## 快速开始

### 前提条件

- Python 3.11 或更高版本
- [uv](https://docs.astral.sh/uv/)
- `PATH` 中有 [FFmpeg](https://ffmpeg.org/)
- PowerShell 5.1 或更高版本，用于运行 `run-subtitles.ps1`

### 安装

```powershell
uv sync
uv run python subtitle.py --help
```

首次识别时会把所选模型下载到 `.cache/whisper-models/`，因此需要联网一次。

### 运行

把视频放入 `media/`，然后运行一条命令：

```powershell
# 日语语音转英语字幕（Whisper 翻译）
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

结果为 `output/interview.en.srt`。

> [!TIP]
> 如果 Windows 阻止运行该脚本，请使用仅对当前进程生效的执行策略来运行：
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

在 CPU 上识别需要一些时间。作为参考，一段时长两小时、约含 26 分钟语音的视频，使用默认的 `turbo` 模型和 `-Threads 16`，耗时 25–35 分钟。

## 工作流

| 模式         | 作业选项                 | 字幕文本来源                   |
| ------------ | ------------------------ | ------------------------------ |
| 转录（默认） | `--task transcribe`      | 识别出的语音，使用原语言       |
| 翻译成英语   | `--task translate`       | Whisper 对语音的英语翻译       |
| 审校译文     | `--target-language CODE` | 你提供的译文，可以是任意语言   |

### 转录原语言

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

省略 `-Language` 可自动检测语言。检测到的语言保存在 `jobs/<name>/recognition.json` 中。

### 将语音翻译成英语

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

请使用 `medium` 或 `large-v3`（此任务的默认模型）。`turbo` 模型没有经过翻译训练，CLI 会拒绝使用它。

### 提供审校译文

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. 脚本会识别语音，写入 `jobs/interview-zh/translations/translations-001.json`，然后暂停。
2. 在每个条目中填入译文。保留数字形式的片段 ID。对非语言片段使用 `null` 可将其省略。

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. 再次运行同一条命令，构建并验证 `output/interview-zh.zh.srt`。

识别可能会漏掉语音。请在第一次运行时添加 `-Recover`，这样文件中也会包含[漏掉的语音](#找回漏掉的语音)，每一行都有完整的上下文。

空字符串会使构建中止。代码 `zh` 不会指定字形，请按需提供简体中文或繁体中文。

> [!TIP]
> **一次识别，生成多种语言。** 识别是最慢的步骤。若要在不重新识别音频的情况下添加第二种目标语言：
>
> 1. 创建第二个作业：`uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. 将 `media/interview-zh.wav` 复制为 `media/interview-en.wav`。
> 3. 将 `source.ja.jsonl` 从 `jobs/interview-zh/` 复制到 `jobs/interview-en/`，**然后**再复制 `recognition.json`。如果转录文件比 `recognition.json` 更新，脚本会拒绝复用。
> 4. 使用 `-Name interview-en` 运行 `run-subtitles.ps1`，并填写新的译文文件。

### 让输出文件与视频同名

输出文件以作业命名：`output/<name>.<language>.srt`；若作业使用自动语言检测，则为 `output/<name>.srt`。因此，自定义 `-Name` 会改变文件名。若要保留视频的名称，让播放器自动加载字幕，请在构建前设置 `jobs/<name>/job.json` 中的 `output`：

```json
"output": "../../output/interview.zh.srt"
```

## 选择模型

### 各语言对的推荐模型

faster-whisper 运行的是 OpenAI 的 Whisper 模型，因此只能把语音翻译成英语。要获得最佳字幕，请使用对源语言最准确的模型进行转录，再以文本形式提供译文。

| 源语言 → 目标语言 | 识别模型                   | 工作流               | 单次处理方案                      |
| ----------------- | -------------------------- | -------------------- | --------------------------------- |
| 日语 → 英语       | `large-v3-turbo`（默认）   | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 日语 → 中文       | `large-v3-turbo`（默认）   | `-TargetLanguage zh` | 无                                |
| 韩语 → 英语       | `large-v3`                 | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 韩语 → 中文       | `large-v3`                 | `-TargetLanguage zh` | 无                                |

```powershell
# 日语：默认的 turbo 模型识别语音，然后由你提供译文
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# 韩语：使用完整模型进行识别
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# 单次英语翻译：无需提供文本，但质量较低
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

为什么这样选择：

- **单次翻译比较粗糙。** [Whisper 论文](https://arxiv.org/abs/2212.04356)中，`large-v2` 在 FLEURS 语音到英语翻译上的 BLEU 分数，日语为 18.9，韩语为 21.3（`medium` 分别为 14.9 和 19.2）。能看到整段对话的文本翻译通常效果更好。
- **Turbo 无法翻译。** 它是解码器层数由 32 层减为 4 层的 `large-v3`，没有经过翻译训练。CLI 会在 `--task translate` 时拒绝使用它。
- **日语识别本身已经很准确**（`large-v2` 的字错误率为 5.3%），因此 turbo 能以很小的损失换来大幅提速。
- **韩语识别的错误较多**（`large-v2` 的词错误率为 14.3%），因此完整的 `large-v3` 模型值得多花一些时间。如果更看重速度，可以先在一个视频上试用 turbo。
- **一份转录文本可用于两种目标语言。** 用一次识别结果创建英语和中文两个作业（参见[上方提示](#提供审校译文)）。

> [!NOTE]
> 在 CPU 上，`large-v3` 明显比 turbo 慢：两者编码器相同，但前者的解码器大八倍。处理大批量视频前，请先在一个视频上测试。`distil-large-v3` 仅支持英语，不适用于日语或韩语。

### 所有模型

| 模型                       | 参数量 | 转录 | 翻译成英语 | 适用场景                                  |
| -------------------------- | ------ | :--: | :--------: | ----------------------------------------- |
| `tiny`                     | 39 M   |  是  |     是     | 快速试用                                  |
| `base`                     | 74 M   |  是  |     是     | 轻量转录                                  |
| `small`                    | 244 M  |  是  |     是     | 比 `medium` 更小的替代方案                |
| `medium`                   | 769 M  |  是  |     是     | 参数较少的英语翻译                        |
| `large-v3` (`large`)       | 1.55 B |  是  |     是     | 英语翻译的默认模型；推荐用于韩语识别      |
| `large-v3-turbo` (`turbo`) | 809 M  |  是  |     否     | 转录的默认模型                            |

- 如果 `.cache/whisper-models/turbo` 文件夹存在，转录会使用它，否则使用 `large-v3-turbo`。
- 仅支持英语的模型（`tiny.en`、`base.en`、`small.en`、`medium.en`）无法识别其他语言，也无法翻译。
- `--model PATH` 会加载本地的 CTranslate2 模型文件夹。
- 模型不会保存在 `job.json` 中。如果不想使用默认模型，请在 `transcribe`、`recover` 和 `recheck` 中再次传入 `--model`。

要列出已安装的 faster-whisper 版本中的所有模型名称：

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

各任务的支持情况以 [Whisper 模型文档](https://github.com/openai/whisper#available-models-and-languages)为准。参数量不等于内存需求。

## 参考

### `run-subtitles.ps1` 选项

| 选项              | 默认值         | 说明                                                         |
| ----------------- | -------------- | ------------------------------------------------------------ |
| `-VideoPath`      | （必填）       | 视频文件。路径含空格时请加引号。                             |
| `-Name`           | 视频文件名     | 作业名称。同一视频的每种工作流请使用新名称。                 |
| `-Language`       | `auto`         | 源语言代码。                                                 |
| `-Task`           | `transcribe`   | `transcribe` 或 `translate`（仅限英语）。                    |
| `-TargetLanguage` | —              | 审校译文的语言。                                             |
| `-Model`          | 任务默认值     | 模型名称或本地模型文件夹。                                   |
| `-Device`         | `cpu`          | `cpu`、`cuda` 或 `auto`。                                    |
| `-ComputeType`    | `int8`         | CTranslate2 计算类型。                                       |
| `-Threads`        | `6`            | CPU 线程数。                                                 |
| `-BatchSize`      | `4`            | 识别的批大小。                                               |
| `-Recover`        | —              | 翻译之前，重新识别没有词语的区间。速度慢。                   |
| `-Force`          | —              | 重新提取并识别。保留译文、修复内容和字幕条目覆盖设置。       |

对于已有的作业，脚本会使用已保存的语言、任务和目标语言。你传入的设置必须与之一致。模型和推理选项只在运行识别时生效。若要更改已完成作业的模型，请使用 `-Force` 或新的 `-Name`。

### `subtitle.py` 命令

运行 `uv run python subtitle.py <command> --help` 查看所有选项。

| 命令               | 说明                                                                                           |
| ------------------ | ---------------------------------------------------------------------------------------------- |
| `init VIDEO`       | 创建 `jobs/<name>/job.json`。选项：`--name`、`--language`、`--task`、`--target-language`。     |
| `extract JOB`      | 将音频提取为单声道、16 kHz、16 位 PCM，保存到 `media/<name>.wav`。                             |
| `transcribe JOB`   | 使用语音活动检测识别整段录音。                                                                 |
| `gaps JOB`         | 列出没有识别到词语的区间（`--min-gap`、`--start`、`--end`）。                                    |
| `recover JOB`      | 不使用语音活动检测，重新识别这些区间（`--force`）。                                                |
| `translations JOB` | 创建译文文件，为尚无译文的片段 ID 留出空条目。                                                 |
| `split JOB`        | 在停顿处拆分过长的字幕条目（`--max-duration`、`--pause`）。                                         |
| `build JOB`        | 应用修复和覆盖设置，构建 SRT，验证并写入 `review.json`。                                       |
| `validate SRT`     | 检查 SRT 文件的编号、时间戳和重叠。                                                            |
| `compare SRT REF`  | 列出另一个 SRT 中没有对应字幕的行（`--anchor`、`--tolerance`）。                                  |
| `recheck JOB`      | 重新识别 60 秒或更短的一段内容（`--start`、`--end`、`--replace-id`）。                         |
| `detect JOB`       | 列出低音量音频中可能有语音的区间（`--start`、`--end`、`--threshold`、`--gain`）。              |
| `languages`        | 列出已安装的 faster-whisper 版本支持的语言代码。                                               |

除非加上 `--force`，否则 `extract` 和 `transcribe` 不会替换已有文件。

### 作业文件

| 路径                                           | 内容                                                                    |
| ---------------------------------------------- | ----------------------------------------------------------------------- |
| `jobs/<name>/job.json`                         | 作业设置和文件路径                                                      |
| `jobs/<name>/source.<lang>.jsonl`              | 转录文本，每行一个片段（translate 任务为 `translated.en.jsonl`）        |
| `jobs/<name>/recognition.json`                 | 检测到的语言和任务                                                      |
| `jobs/<name>/translations/translations-*.json` | 审校译文，以片段 ID 为键                                                |
| `jobs/<name>/transcript-repairs.json`          | 来自 `recover` 和 `recheck` 的片段                                       |
| `jobs/<name>/recovered-gaps.json`              | `recover` 已检查的区间                                                     |
| `jobs/<name>/cue-overrides.json`               | 手动设置的字幕条目时间和文本                                               |
| `jobs/<name>/split-cues.json`                  | 由 `split` 拆分的字幕条目                                                  |
| `jobs/<name>/review.json`                      | 上次构建的审查标记                                                      |
| `media/<name>.wav`                             | 提取出的音频                                                            |
| `output/`                                      | 导出的字幕（带 BOM 的 UTF-8）                                           |

> [!IMPORTANT]
> `build`、`split`、`gaps`、`recover`、`recheck` 和 `detect` 会读取提取出的 WAV 文件：`build` 使用其时长来限制字幕条目的时间。如果删除了 WAV 文件，请先再次运行 `extract`。`run-subtitles.ps1` 会自动完成这一步。

`media/`、`jobs/` 和 `output/` 已被 Git 排除。如有需要，请单独备份。

## 审查与修复

### 审查标记

每次构建后，`review.json` 会列出需要检查的片段：

- **`confidence/readability`**：平均对数概率低于 -0.7、无语音概率高于 0.6，或每秒超过 12 个字符（中文、日语、粤语）或 20 个字符（其他语言）。
- **`cue longer than 8 seconds`**：在屏幕上停留时间很长的字幕条目。

这些标记只是警告，不会中止构建。

### 找回漏掉的语音

完整识别会使用语音活动检测，它可能跳过电话里的声音、低音量语音，甚至正常的对话。`validate` 和 `review.json` 不会报告漏掉的语音。为脚本添加 `-Recover`，即可重新识别没有词语的区间：

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

如果不使用 `-Recover`，脚本只会显示尚未检查的区间数量。你也可以在识别之后、翻译之前自行运行以下命令：

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps` 按词语之间的间隔来测量，因为一个片段可能跨越一段漏掉语音的长区间。默认最小值为 4 秒。
- `recover` 会识别每个区间，并在每个区间完成后保存结果，因此可以随时停止。下次运行会从尚未检查的区间继续。若要重新识别所有区间，请使用 `--force`。此步骤很慢：在 CPU 上使用 `large-v3` 时，86 秒的音频大约需要 4 分钟。
- `translations` 会为找回的片段创建新文件。

请阅读每一行找回的内容。在音乐或静音处，识别可能会凭空生成文本，例如“感谢观看”。若要省略某一行，请将其译文设为 `null`。对于没有译文的作业，请在 `transcript-repairs.json` 中清空该行的 `segments` 列表。

### 重新检查有难度的片段

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

时间为距视频开头的秒数。省略 `--replace-id` 可添加被漏掉的片段。修复内容会写入 `transcript-repairs.json`，新片段会使用未占用的 ID。对于审校译文作业，请再次运行 `translations` 并填写新增的条目。

### 查找低音量语音

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

这些区间会保存到作业文件夹中的 `quiet-speech-intervals.json`。语音检测可能漏掉耳语，也可能把其他声音误判为语音。

> [!WARNING]
> 在嘈杂或非语言的片段中，识别可能会凭空生成文本。不要把这类文本当作可靠内容来翻译。请检查音频，并用字幕语言标注听不清的词，例如 `[inaudible]` 或 `［听不清］`。

### 拆分过长的字幕条目

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split` 会在停顿处拆分超过 8 秒的条目，以及被找回的行打断的条目。`run-subtitles.ps1` 会在每次构建前运行它。结果保存在 `split-cues.json` 中。请不要编辑此文件，因为每次运行都会替换它。若要自行设置时间，请使用优先级更高的 `cue-overrides.json`。译文按其相对位置放置，因此请检查时间。修改译文后，请先再次运行 `split`，再运行 `build`；在此之前，`build` 会将该片段显示为一个条目。

### 覆盖字幕条目时间

长时间停顿可能使词级时间戳失真。可在 `cue-overrides.json` 中替换某个片段的字幕条目：

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

覆盖设置不会改动转录文本。空列表表示省略该片段。在审校译文作业中，该片段仍须有对应的译文条目。

### 与另一个字幕文件比较

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare` 会列出另一个 UTF-8 SRT 中，在你的文件里没有字幕的时间出现的行。两个文件可以使用不同的语言。如果另一个文件对应不同的剪辑版本，请用 `--anchor 参考时间=视频时间` 提供对应的时间。一个锚点设置固定的偏移量，两个锚点之间的时间按插值计算。有些行是画面上的文字，因此也请查看视频。

## 开发

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Python 代码遵循 [`.claude/rules/python-style.md`](../../.claude/rules/python-style.md) 中的规则：Google 风格的文档字符串、每个函数都有类型提示，以及使用 `pathlib.Path` 处理文件路径。
