<div align="center">

# Video Subtitle Translator

*動画の音声をお使いのマシン上で文字起こしし、検証済みのきれいな字幕を任意の言語で書き出します。*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](../../pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](../../LICENSE)

[特長](#特長) • [クイックスタート](#クイックスタート) • [ワークフロー](#ワークフロー) • [モデル](#モデルを選ぶ) • [リファレンス](#リファレンス) • [レビューと修復](#レビューと修復) • [開発](#開発)

[English](../../README.md) | [简体中文](README_CN.md) | [繁體中文](README_TW.md) | **日本語** | [한국어](README_KO.md) | [Bahasa Melayu](README_MY.md)

</div>

Video Subtitle Translator は、FFmpeg で音声を抽出し、[faster-whisper](https://github.com/SYSTRAN/faster-whisper) で音声を認識して、SubRip（`.srt`）ファイルを作成します。ファイルは書き出す前に、番号、タイミング、重なりが検証されます。すべてローカルで動作するため、クラウド API、API キー、アップロードは不要です。

> [!NOTE]
> Whisper が翻訳できるのは、音声から**英語へ**の場合だけです。それ以外の対象言語（たとえば、日本語の音声から中国語の字幕）では、確認済みの翻訳を入力するための JSON ファイルをワークフローが用意します。入力は手作業でも、アシスタントを使っても行えます。

## 特長

- **ワンコマンドのワークフロー**: `run-subtitles.ps1` が、ジョブの作成、音声の抽出、音声認識、SRT の作成と検証を行います。完了済みの手順は、次回の実行で再利用されます。
- **3 つの字幕モード**: 原語での文字起こし、Whisper による英語への翻訳、または確認済みの翻訳による任意の言語への翻訳です。
- **安全な出力**: 字幕は一時ファイルに作成され、先に検証されます。作成に失敗しても、既存の字幕が上書きされることはありません。
- **レビューフラグ**: 信頼度の低いセグメント、読み取り速度が速いセグメント、長いキューを `review.json` に一覧表示します。
- **ピンポイントの修復**: 元の文字起こしを変更せずに、短い区間の再認識、聞き逃した小さな音声の回復、キューのタイミング調整ができます。
- **聞き逃した音声の回復**: 単語が認識されなかった区間を見つけて再認識し、結果を別の字幕ファイルと比較できます。
- **言語に合わせたレイアウト**: スペースで区切る言語では単語を保ったまま折り返し、中国語、日本語などの文字体系では行を短くします。

## 仕組み

```mermaid
flowchart LR
    V[動画] -->|抽出| A["WAV 音声<br/>モノラル、16 kHz"]
    A -->|文字起こし| T["文字起こし<br/>source.LANG.jsonl"]
    T -->|翻訳| J["translations-*.json<br/>確認済みテキスト"]
    T -->|作成| S[".srt ファイル"]
    J -->|作成| S
    S -->|検証| OK[検証済みの字幕]
```

各動画は**ジョブ**として処理されます。ジョブは `jobs/<name>/` フォルダーで、元の言語、タスク、対象言語、ファイルパスを保存する `job.json` マニフェストを含みます。

## クイックスタート

### 前提条件

- Python 3.11 以降
- [uv](https://docs.astral.sh/uv/)
- `PATH` に通した [FFmpeg](https://ffmpeg.org/)
- PowerShell 5.1 以降（`run-subtitles.ps1` に必要）

### インストール

```powershell
uv sync
uv run python subtitle.py --help
```

最初の音声認識では、選択したモデルが `.cache/whisper-models/` にダウンロードされます。そのため、一度だけネットワークへのアクセスが必要です。

### 実行

動画を `media/` に置き、次のコマンドを 1 つ実行します。

```powershell
# 日本語の音声から英語の字幕を作成（Whisper による翻訳）
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

結果は `output/interview.en.srt` です。

> [!TIP]
> Windows がスクリプトをブロックする場合は、そのプロセスにだけ適用される実行ポリシーを指定して実行します。
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

CPU での音声認識には時間がかかります。目安として、2 時間の動画（音声部分は約 26 分）を、既定の `turbo` モデルと `-Threads 16` で処理したところ、25〜35 分かかりました。

## ワークフロー

| モード | ジョブのオプション | 字幕テキストの出典 |
| ------ | ------------------ | ------------------ |
| 文字起こし（既定） | `--task transcribe` | 認識した音声（原語のまま） |
| 英語への翻訳 | `--task translate` | 音声の Whisper による英訳 |
| 確認済みの翻訳 | `--target-language CODE` | 用意した翻訳（任意の言語） |

### 原語で文字起こしする

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

`-Language` を省略すると、言語が自動的に検出されます。検出された言語は `jobs/<name>/recognition.json` に保存されます。

### 音声を英語に翻訳する

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

`medium` または `large-v3`（このタスクの既定）を使用してください。`turbo` モデルは翻訳向けに学習されていないため、CLI は受け付けません。

### 確認済みの翻訳を用意する

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. スクリプトは音声を認識し、`jobs/interview-zh/translations/translations-001.json` を書き出して、一時停止します。
2. 各エントリに翻訳したテキストを入力します。数値のセグメント ID は変更しないでください。音声以外のセグメントを省略するには `null` を使います。

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. 同じコマンドをもう一度実行すると、`output/interview-zh.zh.srt` が作成され、検証されます。

音声認識は、音声を聞き逃すことがあります。最初の実行に `-Recover` を追加すると、[聞き逃した音声](#聞き逃した音声を回復する)もファイルに含まれ、すべての行の文脈がそろいます。

空の文字列があると、作成は停止します。コード `zh` では文字体系は決まらないため、簡体字または繁体字の中国語を必要に応じて入力してください。

> [!TIP]
> **1 回の音声認識から複数の言語を作成する。** 音声認識は時間のかかる手順です。音声を再認識せずに 2 つ目の対象言語を追加するには、次の手順に従います。
>
> 1. 2 つ目のジョブを作成します: `uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. `media/interview-zh.wav` を `media/interview-en.wav` にコピーします。
> 3. `jobs/interview-zh/` から `jobs/interview-en/` へ `source.ja.jsonl` をコピーし、**その後で** `recognition.json` をコピーします。`recognition.json` より新しい文字起こしは、スクリプトが再利用を拒否します。
> 4. `-Name interview-en` を指定して `run-subtitles.ps1` を実行し、新しい翻訳ファイルに入力します。

### 出力ファイルに動画の名前を付ける

出力ファイルの名前はジョブ名に基づきます。形式は `output/<name>.<language>.srt` で、言語を自動検出するジョブでは `output/<name>.srt` です。そのため、`-Name` を指定するとファイル名が変わります。プレーヤーが字幕を自動的に読み込めるよう、動画の名前を保つには、作成の前に `jobs/<name>/job.json` の `output` を設定します。

```json
"output": "../../output/interview.zh.srt"
```

## モデルを選ぶ

### 言語の組み合わせ別の推奨モデル

faster-whisper は OpenAI の Whisper モデルを実行するため、音声を翻訳できるのは英語に対してだけです。最良の字幕を得るには、元の言語で最も精度の高いモデルで文字起こしを行い、その後で翻訳をテキストとして用意します。

| 元の言語 → 対象言語 | 認識モデル | ワークフロー | 1 パスのオプション |
| ------------------- | ---------- | ------------ | ------------------ |
| 日本語 → 英語 | `large-v3-turbo`（既定） | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 日本語 → 中国語 | `large-v3-turbo`（既定） | `-TargetLanguage zh` | なし |
| 韓国語 → 英語 | `large-v3` | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 韓国語 → 中国語 | `large-v3` | `-TargetLanguage zh` | なし |

```powershell
# 日本語: 既定の turbo モデルで音声を認識し、その後で翻訳を用意します
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# 韓国語: 認識にはフルモデルを使います
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# 1 パスの英語翻訳: テキストの用意は不要ですが、品質は低くなります
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

これらを選ぶ理由は次のとおりです。

- **1 パスの翻訳は粗い仕上がりです。** [Whisper の論文](https://arxiv.org/abs/2212.04356)では、`large-v2` の FLEURS における音声から英語への BLEU は、日本語が 18.9、韓国語が 21.3 です（`medium` は 14.9 と 19.2）。会話全体を見て行うテキスト翻訳のほうが、通常は良い結果になります。
- **turbo は翻訳できません。** turbo は `large-v3` のデコーダー層を 32 から 4 に減らしたモデルで、翻訳向けには学習されていません。`--task translate` では CLI が受け付けません。
- **日本語の認識はすでに高精度です**（`large-v2` の文字誤り率は 5.3%）。そのため、turbo を使うと、わずかな精度の低下で大きく高速化できます。
- **韓国語の認識は誤りが多めです**（`large-v2` の単語誤り率は 14.3%）。そのため、時間がかかっても、フルの `large-v3` モデルを使う価値があります。速度のほうが重要な場合は、1 本の動画で turbo を試してください。
- **1 つの文字起こしで両方の対象言語に対応できます。** 英語用と中国語用のジョブは、1 回の音声認識から作成します（[上のヒント](#確認済みの翻訳を用意する)を参照してください）。

> [!NOTE]
> CPU では、`large-v3` は turbo より明らかに遅くなります。エンコーダーは同じで、デコーダーが 8 倍大きいためです。大量に処理する前に、1 本の動画で試してください。`distil-large-v3` は英語専用であり、日本語や韓国語では動作しません。

### すべてのモデル

| モデル | パラメーター数 | 文字起こし | 英語への翻訳 | 用途 |
| ------ | -------------- | :--------: | :----------: | ---- |
| `tiny` | 39 M | 可 | 可 | 手早い試用 |
| `base` | 74 M | 可 | 可 | 軽量な文字起こし |
| `small` | 244 M | 可 | 可 | `medium` より小さい代替 |
| `medium` | 769 M | 可 | 可 | パラメーター数が少ない英語翻訳 |
| `large-v3`（`large`） | 1.55 B | 可 | 可 | 英語翻訳の既定。韓国語の認識に推奨 |
| `large-v3-turbo`（`turbo`） | 809 M | 可 | 不可 | 文字起こしの既定 |

- 文字起こしでは、`.cache/whisper-models/turbo` フォルダーがあればそれを使い、なければ `large-v3-turbo` を使います。
- 英語専用モデル（`tiny.en`、`base.en`、`small.en`、`medium.en`）は、他の言語の認識も翻訳もできません。
- `--model PATH` は、ローカルの CTranslate2 モデルフォルダーを読み込みます。
- モデルは `job.json` に保存されません。既定以外を使う場合は、`transcribe`、`recover`、`recheck` に `--model` をもう一度指定してください。

インストール済みの faster-whisper のバージョンで使えるすべてのモデル名を一覧表示するには、次のコマンドを実行します。

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

タスクの対応状況は、[Whisper のモデルのドキュメント](https://github.com/openai/whisper#available-models-and-languages)に従っています。パラメーター数は、必要なメモリ量ではありません。

## リファレンス

### `run-subtitles.ps1` のオプション

| オプション | 既定値 | 説明 |
| ---------- | ------ | ---- |
| `-VideoPath` | （必須） | 動画ファイル。スペースを含むパスは引用符で囲みます。 |
| `-Name` | 動画のファイル名 | ジョブ名。同じ動画で別のワークフローを使う場合は、新しい名前にします。 |
| `-Language` | `auto` | 元の言語コード。 |
| `-Task` | `transcribe` | `transcribe` または `translate`（英語のみ）。 |
| `-TargetLanguage` | — | 確認済みの翻訳の言語。 |
| `-Model` | タスクの既定 | モデル名またはローカルのモデルフォルダー。 |
| `-Device` | `cpu` | `cpu`、`cuda`、または `auto`。 |
| `-ComputeType` | `int8` | CTranslate2 の計算タイプ。 |
| `-Threads` | `6` | CPU スレッド数。 |
| `-BatchSize` | `4` | 音声認識のバッチサイズ。 |
| `-Recover` | — | 翻訳の前に、単語のない区間を再認識します。時間がかかります。 |
| `-Force` | — | 音声を再度抽出して認識します。翻訳、修復、キューの上書きは保持されます。 |

既存のジョブでは、スクリプトは保存済みの言語、タスク、対象言語を使います。指定した設定は、それらと一致している必要があります。モデルと推論のオプションは、音声認識が実行されるときにだけ適用されます。完了したジョブのモデルを変更するには、`-Force` を使うか、新しい `-Name` を指定します。

### `subtitle.py` のコマンド

すべてのオプションを確認するには、`uv run python subtitle.py <command> --help` を実行します。

| コマンド | 説明 |
| -------- | ---- |
| `init VIDEO` | `jobs/<name>/job.json` を作成します。オプション: `--name`、`--language`、`--task`、`--target-language`。 |
| `extract JOB` | モノラル、16 kHz、16 ビット PCM の音声を `media/<name>.wav` に抽出します。 |
| `transcribe JOB` | 音声区間検出を使って、録音全体を認識します。 |
| `gaps JOB` | 単語が認識されなかった区間を一覧表示します（`--min-gap`、`--start`、`--end`）。 |
| `recover JOB` | 音声区間検出を使わずに、それらの区間を再認識します（`--force`）。 |
| `translations JOB` | 翻訳がないセグメント ID について、空のエントリを持つ翻訳ファイルを作成します。 |
| `split JOB` | 長いキューを間で分割します（`--max-duration`、`--pause`）。 |
| `build JOB` | 修復と上書きを適用し、SRT を作成して検証し、`review.json` を書き出します。 |
| `validate SRT` | SRT ファイルの番号、タイムスタンプ、重なりを確認します。 |
| `compare SRT REF` | 別の SRT のうち、対応する字幕がない行を一覧表示します（`--anchor`、`--tolerance`）。 |
| `recheck JOB` | 60 秒以内の区間を再認識します（`--start`、`--end`、`--replace-id`）。 |
| `detect JOB` | 小さな音声の中から、音声区間の候補を一覧表示します（`--start`、`--end`、`--threshold`、`--gain`）。 |
| `languages` | インストール済みの faster-whisper のバージョンで使える言語コードを一覧表示します。 |

`extract` と `transcribe` は、`--force` を付けない限り、既存のファイルを置き換えません。

### ジョブのファイル

| パス | 内容 |
| ---- | ---- |
| `jobs/<name>/job.json` | ジョブの設定とファイルパス |
| `jobs/<name>/source.<lang>.jsonl` | 文字起こし（1 行に 1 セグメント。translate タスクでは `translated.en.jsonl`） |
| `jobs/<name>/recognition.json` | 検出された言語とタスク |
| `jobs/<name>/translations/translations-*.json` | 確認済みの翻訳（セグメント ID をキーとする） |
| `jobs/<name>/transcript-repairs.json` | `recover` と `recheck` で得たセグメント |
| `jobs/<name>/recovered-gaps.json` | `recover` が確認済みの区間 |
| `jobs/<name>/cue-overrides.json` | 手動で指定したキューのタイミングとテキスト |
| `jobs/<name>/split-cues.json` | `split` で分割したキュー |
| `jobs/<name>/review.json` | 直前の作成で付いたレビューフラグ |
| `media/<name>.wav` | 抽出した音声 |
| `output/` | 書き出した字幕（BOM 付き UTF-8） |

> [!IMPORTANT]
> `build`、`split`、`gaps`、`recover`、`recheck`、`detect` は、抽出済みの WAV ファイルを読み込みます。`build` は、その長さを使ってキューのタイミングを制限します。WAV を削除した場合は、先に `extract` をもう一度実行してください。`run-subtitles.ps1` はこれを自動的に行います。

`media/`、`jobs/`、`output/` は Git の管理対象外です。必要な場合は、別途バックアップしてください。

## レビューと修復

### レビューフラグ

作成のたびに、`review.json` に確認が必要なセグメントが一覧表示されます。

- **`confidence/readability`**: 平均対数確率が -0.7 未満、無音確率が 0.6 超、または 1 秒あたりの文字数が 12 文字超（中国語、日本語、広東語）か 20 文字超（その他の言語）の場合です。
- **`cue longer than 8 seconds`**: 画面に長時間表示されたままになるキューです。

フラグは警告です。作成は止まりません。

### 聞き逃した音声を回復する

全体の音声認識では音声区間検出を使います。この検出は、電話の声、小さな音声、さらには通常の会話も飛ばすことがあります。`validate` と `review.json` は、抜けている音声を報告しません。単語のない区間を再認識するには、スクリプトに `-Recover` を追加します。

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

`-Recover` を付けない場合、スクリプトは未確認の区間の数だけを表示します。音声認識の後、翻訳の前に、次のコマンドを自分で実行することもできます。

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps` は単語の間隔を測ります。1 つのセグメントが、聞き逃した音声を含む長い区間にまたがることがあるためです。既定の最小値は 4 秒です。
- `recover` はすべての区間を認識し、区間ごとに結果を保存するため、途中で停止できます。次の実行では、未確認の区間から再開します。すべての区間を再認識するには、`--force` を使います。時間がかかる手順です。CPU で `large-v3` を使った場合、86 秒の音声に約 4 分かかりました。
- `translations` は、回復したセグメント用の新しいファイルを作成します。

回復した行は、すべて確認してください。音楽や無音の部分では、「ご視聴ありがとうございました」のような存在しないテキストが生成されることがあります。行を省略するには、翻訳を `null` にします。翻訳を使わないジョブでは、`transcript-repairs.json` でその行の `segments` リストを空にします。

### 難しい区間を再確認する

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

時刻は、動画の先頭からの秒数です。聞き逃した区間を追加するには、`--replace-id` を省略します。修復内容は `transcript-repairs.json` に保存され、新しいセグメントには未使用の ID が付きます。確認済みの翻訳を使うジョブでは、`translations` をもう一度実行し、新しいエントリに入力します。

### 小さな音声を見つける

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

検出した区間は、ジョブフォルダーの `quiet-speech-intervals.json` に保存されます。音声検出は、ささやき声を見逃すことがあり、他の音を音声と誤認することもあります。

> [!WARNING]
> ノイズの多い区間や音声以外の区間では、音声認識が存在しないテキストを生成することがあります。そのようなテキストを、信頼できるものとして翻訳しないでください。音声を確認し、聞き取れない語は、字幕の言語で示します。例: `[inaudible]` または `［听不清］`。

### 長いキューを分割する

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split` は、8 秒を超えるキューと、回復した行が割り込むキューを、間で分割します。`run-subtitles.ps1` は、作成のたびにこれを実行します。結果は `split-cues.json` に保存されます。このファイルは実行のたびに置き換えられるため、編集しないでください。タイミングを自分で指定するには、優先される `cue-overrides.json` を使います。翻訳テキストは相対的な位置に基づいて配置されるため、タイミングを確認してください。翻訳を編集した後は、`build` の前に `split` をもう一度実行します。それまでは、`build` はそのセグメントを 1 つのキューとして表示します。

### キューのタイミングを上書きする

長い間があると、単語のタイムスタンプがずれることがあります。その場合は、`cue-overrides.json` でセグメントのキューを置き換えます。

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

上書きしても、文字起こしは変更されません。空のリストを指定すると、そのセグメントは省略されます。確認済みの翻訳を使うジョブでは、そのセグメントにも翻訳エントリが必要です。

### 別の字幕ファイルと比較する

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare` は、別の UTF-8 の SRT にある行のうち、自分のファイルに字幕がない時間の行を一覧表示します。2 つのファイルの言語は異なっていてもかまいません。別のファイルが異なる編集版のものである場合は、対応する時刻を `--anchor 参照時刻=動画時刻` で指定します。アンカーが 1 つの場合は、一定のずれを設定します。2 つのアンカーの間の時刻は補間されます。画面上の文字である行もあるため、動画も確認してください。

## 開発

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Python コードは、[`.claude/rules/python-style.md`](../../.claude/rules/python-style.md) のルールに従います。Google スタイルの docstring、すべての関数への型ヒント、ファイルパスへの `pathlib.Path` の使用です。
