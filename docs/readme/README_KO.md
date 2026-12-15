<div align="center">

# Video Subtitle Translator

*내 컴퓨터에서 영상 대사를 전사하고, 검증을 마친 깔끔한 자막을 어떤 언어로든 내보냅니다.*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](../../pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](../../LICENSE)

[기능](#기능) • [빠른 시작](#빠른-시작) • [워크플로](#워크플로) • [모델](#모델-선택) • [참조](#참조) • [검토와 수정](#검토와-수정) • [개발](#개발)

[English](../../README.md) | [简体中文](README_CN.md) | [繁體中文](README_TW.md) | [日本語](README_JA.md) | **한국어** | [Bahasa Melayu](README_MY.md)

</div>

Video Subtitle Translator는 FFmpeg로 오디오를 추출하고, [faster-whisper](https://github.com/SYSTRAN/faster-whisper)로 음성을 인식한 뒤, 번호, 타이밍, 겹침을 검사한 SubRip(`.srt`) 파일을 만듭니다. 모든 작업은 로컬에서 실행됩니다. 클라우드 API, API 키, 업로드가 필요하지 않습니다.

> [!NOTE]
> Whisper는 음성을 **영어로만** 번역할 수 있습니다. 그 밖의 대상 언어(예: 일본어 음성을 중국어 자막으로 변환)에서는 워크플로가 JSON 파일을 준비하고, 사용자가 직접 또는 어시스턴트의 도움을 받아 검토를 거친 번역문을 채웁니다.

## 기능

- **단일 명령 워크플로**: `run-subtitles.ps1`이 작업을 만들고, 오디오를 추출하고, 음성을 인식하고, SRT를 생성하고 검증합니다. 다음 실행에서는 완료된 단계를 재사용합니다.
- **세 가지 자막 모드**: 원어 전사, Whisper를 이용한 영어 번역, 또는 검토를 거친 임의 언어 번역.
- **안전한 출력**: 자막은 임시 파일에 생성하여 먼저 검증합니다. 빌드가 실패해도 기존 자막은 교체되지 않습니다.
- **검토 플래그**: 신뢰도가 낮은 세그먼트, 빠른 읽기 속도, 긴 큐를 `review.json`에 나열합니다.
- **부분 수정**: 원본 전사본을 바꾸지 않고 짧은 구간을 다시 인식하거나, 놓친 작은 음성을 복구하거나, 큐 타이밍을 조정합니다.
- **놓친 음성 복구**: 단어가 인식되지 않은 구간을 찾아 다시 인식하고, 결과를 다른 자막 파일과 비교합니다.
- **언어에 맞는 레이아웃**: 띄어쓰기를 쓰는 언어에서는 단어를 유지하는 줄 바꿈을 적용하고, 중국어, 일본어 등의 문자 체계에서는 더 짧은 줄을 사용합니다.

## 동작 방식

```mermaid
flowchart LR
    V[비디오] -->|추출| A["WAV 오디오<br/>모노, 16 kHz"]
    A -->|전사| T["전사본<br/>source.LANG.jsonl"]
    T -->|번역| J["translations-*.json<br/>검토된 텍스트"]
    T -->|빌드| S[".srt 파일"]
    J -->|빌드| S
    S -->|검증| OK[검증된 자막]
```

각 비디오는 **작업(job)** 단위로 처리됩니다. 작업은 `jobs/<name>/` 폴더이며, 원본 언어, 작업 종류, 대상 언어, 파일 경로를 저장하는 `job.json` 매니페스트가 들어 있습니다.

## 빠른 시작

### 사전 요구 사항

- Python 3.11 이상
- [uv](https://docs.astral.sh/uv/)
- `PATH`에 등록된 [FFmpeg](https://ffmpeg.org/)
- PowerShell 5.1 이상 (`run-subtitles.ps1` 실행용)

### 설치

```powershell
uv sync
uv run python subtitle.py --help
```

처음 음성을 인식할 때 선택한 모델을 `.cache/whisper-models/`에 다운로드하므로, 한 번은 네트워크 연결이 필요합니다.

### 실행

`media/`에 비디오를 넣고 명령 하나를 실행합니다.

```powershell
# 일본어 음성을 영어 자막으로 변환 (Whisper 번역)
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

결과는 `output/interview.en.srt`입니다.

> [!TIP]
> Windows가 스크립트를 차단하면 프로세스 범위의 실행 정책으로 실행합니다.
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

CPU에서의 음성 인식에는 시간이 걸립니다. 참고로, 음성이 약 26분인 2시간 길이의 비디오를 기본 `turbo` 모델과 `-Threads 16`으로 처리하는 데 25~35분이 걸렸습니다.

## 워크플로

| 모드               | 작업 옵션                | 자막 텍스트의 출처                     |
| ------------------ | ------------------------ | -------------------------------------- |
| 전사 (기본값)      | `--task transcribe`      | 인식된 음성, 원어 그대로               |
| 영어로 번역        | `--task translate`       | Whisper가 음성을 영어로 번역한 결과    |
| 검토를 거친 번역   | `--target-language CODE` | 사용자가 제공한 번역문, 모든 언어 가능 |

### 원어로 전사

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

`-Language`를 생략하면 언어를 자동으로 감지합니다. 감지된 언어는 `jobs/<name>/recognition.json`에 저장됩니다.

### 음성을 영어로 번역

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

`medium` 또는 `large-v3`(이 작업의 기본값)를 사용합니다. `turbo` 모델은 번역용으로 학습되지 않았으며, CLI가 이를 거부합니다.

### 검토를 거친 번역 제공

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. 스크립트가 음성을 인식하고, `jobs/interview-zh/translations/translations-001.json`을 작성한 뒤 일시 중지합니다.
2. 각 항목에 번역문을 채웁니다. 숫자 세그먼트 ID는 그대로 유지합니다. 비언어적 세그먼트를 생략하려면 `null`을 사용합니다.

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. 같은 명령을 다시 실행하면 `output/interview-zh.zh.srt`를 빌드하고 검증합니다.

인식은 음성을 놓칠 수 있습니다. 첫 실행에 `-Recover`를 추가하면 파일에 [놓친 음성](#놓친-음성-복구)도 포함되어 모든 줄의 문맥이 갖추어집니다.

빈 문자열이 있으면 빌드가 중단됩니다. 코드 `zh`는 문자 체계를 지정하지 않으므로, 필요에 따라 간체 또는 번체 중국어로 제공합니다.

> [!TIP]
> **한 번의 인식으로 여러 언어 만들기.** 가장 느린 단계는 음성 인식입니다. 오디오를 다시 인식하지 않고 두 번째 대상 언어를 추가하려면 다음과 같이 합니다.
>
> 1. 두 번째 작업을 만듭니다. `uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. `media/interview-zh.wav`를 `media/interview-en.wav`로 복사합니다.
> 3. `jobs/interview-zh/`의 `source.ja.jsonl`을 `jobs/interview-en/`로 복사한 **다음에** `recognition.json`을 복사합니다. 스크립트는 `recognition.json`보다 새로운 전사본의 재사용을 거부합니다.
> 4. `-Name interview-en`으로 `run-subtitles.ps1`을 실행하고 새 번역 파일을 채웁니다.

### 출력 파일을 비디오 이름으로 지정

출력 파일 이름은 작업 이름을 따릅니다. `output/<name>.<language>.srt`이며, 언어를 자동 감지하는 작업에서는 `output/<name>.srt`입니다. 따라서 사용자 지정 `-Name`을 쓰면 파일 이름이 바뀝니다. 플레이어가 자막을 자동으로 불러오도록 비디오 이름을 유지하려면, 빌드하기 전에 `jobs/<name>/job.json`의 `output`을 설정합니다.

```json
"output": "../../output/interview.zh.srt"
```

## 모델 선택

### 언어쌍별 권장 모델

faster-whisper는 OpenAI의 Whisper 모델을 실행하므로 음성을 영어로만 번역할 수 있습니다. 최상의 자막을 얻으려면 원본 언어에 가장 정확한 모델로 전사한 뒤, 번역문을 텍스트로 제공합니다.

| 원본 → 대상        | 인식 모델                  | 워크플로             | 단일 패스 옵션                    |
| ------------------ | -------------------------- | -------------------- | --------------------------------- |
| 일본어 → 영어      | `large-v3-turbo` (기본값)  | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 일본어 → 중국어    | `large-v3-turbo` (기본값)  | `-TargetLanguage zh` | 없음                              |
| 한국어 → 영어      | `large-v3`                 | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| 한국어 → 중국어    | `large-v3`                 | `-TargetLanguage zh` | 없음                              |

```powershell
# 일본어: 기본 turbo 모델이 음성을 인식하고, 번역문은 사용자가 제공
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# 한국어: 인식에는 풀 모델 사용
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# 단일 패스 영어 번역: 제공할 텍스트 없음, 품질은 낮음
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

이렇게 선택하는 이유는 다음과 같습니다.

- **단일 패스 번역은 거칩니다.** [Whisper 논문](https://arxiv.org/abs/2212.04356)에서 `large-v2`의 FLEURS 음성→영어 BLEU는 일본어 18.9, 한국어 21.3입니다(`medium`은 14.9와 19.2). 대화 전체를 보고 번역하는 텍스트 번역이 보통 더 좋습니다.
- **Turbo는 번역할 수 없습니다.** `large-v3`에서 디코더 레이어를 32개에서 4개로 줄인 모델이며, 번역용으로 학습되지 않았습니다. CLI는 `--task translate`에서 이 모델을 거부합니다.
- **일본어 인식은 이미 정확합니다**(`large-v2`의 문자 오류율 5.3%). 따라서 turbo는 작은 손실로 큰 속도 향상을 줍니다.
- **한국어 인식은 오류가 더 많습니다**(`large-v2`의 단어 오류율 14.3%). 따라서 추가 시간을 들여 풀 `large-v3` 모델을 쓸 가치가 있습니다. 속도가 더 중요하다면 비디오 하나로 turbo를 시험해 보십시오.
- **하나의 전사본으로 두 대상 언어를 처리합니다.** 영어 작업과 중국어 작업을 한 번의 인식 결과로 만듭니다([위의 팁](#검토를-거친-번역-제공) 참조).

> [!NOTE]
> CPU에서는 `large-v3`가 turbo보다 확실히 느립니다. 인코더는 같고 디코더는 8배 큽니다. 대량 작업 전에 비디오 하나로 시험해 보십시오. `distil-large-v3`는 영어 전용이며 일본어와 한국어에서는 작동하지 않습니다.

### 전체 모델

| 모델                       | 파라미터 | 전사 | 영어로 번역 | 용도                                                  |
| -------------------------- | -------- | :--: | :---------: | ----------------------------------------------------- |
| `tiny`                     | 39 M     |  예  |     예      | 빠른 시험                                             |
| `base`                     | 74 M     |  예  |     예      | 경량 전사                                             |
| `small`                    | 244 M    |  예  |     예      | `medium`보다 작은 대안                                |
| `medium`                   | 769 M    |  예  |     예      | 더 적은 파라미터로 하는 영어 번역                     |
| `large-v3` (`large`)       | 1.55 B   |  예  |     예      | 영어 번역의 기본값, 한국어 인식에 권장                |
| `large-v3-turbo` (`turbo`) | 809 M    |  예  |   아니요    | 전사의 기본값                                         |

- 전사에는 `.cache/whisper-models/turbo` 폴더가 있으면 그것을 사용하고, 없으면 `large-v3-turbo`를 사용합니다.
- 영어 전용 모델(`tiny.en`, `base.en`, `small.en`, `medium.en`)은 다른 언어를 인식하거나 번역할 수 없습니다.
- `--model PATH`는 로컬 CTranslate2 모델 폴더를 불러옵니다.
- 모델은 `job.json`에 저장되지 않습니다. 기본값을 쓰지 않으려면 `transcribe`, `recover`, `recheck`에 `--model`을 다시 지정합니다.

설치된 faster-whisper 버전의 모든 모델 이름을 나열하려면 다음을 실행합니다.

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

작업 지원 여부는 [Whisper 모델 문서](https://github.com/openai/whisper#available-models-and-languages)를 따릅니다. 파라미터 수는 메모리 요구량이 아닙니다.

## 참조

### `run-subtitles.ps1` 옵션

| 옵션              | 기본값             | 설명                                                                               |
| ----------------- | ------------------ | ---------------------------------------------------------------------------------- |
| `-VideoPath`      | (필수)             | 비디오 파일. 공백이 포함된 경로는 따옴표로 감쌉니다.                               |
| `-Name`           | 비디오 파일 이름   | 작업 이름. 같은 비디오의 워크플로마다 새 이름을 사용합니다.                        |
| `-Language`       | `auto`             | 원본 언어 코드.                                                                    |
| `-Task`           | `transcribe`       | `transcribe` 또는 `translate`(영어 전용).                                          |
| `-TargetLanguage` | —                  | 검토를 거친 번역의 대상 언어.                                                      |
| `-Model`          | 작업별 기본값      | 모델 이름 또는 로컬 모델 폴더.                                                     |
| `-Device`         | `cpu`              | `cpu`, `cuda` 또는 `auto`.                                                         |
| `-ComputeType`    | `int8`             | CTranslate2 연산 유형.                                                             |
| `-Threads`        | `6`                | CPU 스레드 수.                                                                     |
| `-BatchSize`      | `4`                | 음성 인식의 배치 크기.                                                             |
| `-Recover`        | —                  | 번역하기 전에 단어가 없는 구간을 다시 인식합니다. 느립니다.                        |
| `-Force`          | —                  | 추출과 인식을 다시 실행합니다. 번역, 수정, 큐 덮어쓰기는 유지합니다.               |

기존 작업에서는 스크립트가 저장된 언어, 작업 종류, 대상 언어를 사용합니다. 사용자가 전달하는 설정은 저장된 값과 일치해야 합니다. 모델과 추론 옵션은 인식이 실행될 때만 적용됩니다. 완료된 작업의 모델을 바꾸려면 `-Force` 또는 새 `-Name`을 사용합니다.

### `subtitle.py` 명령

모든 옵션은 `uv run python subtitle.py <command> --help`로 확인합니다.

| 명령               | 설명                                                                                                |
| ------------------ | --------------------------------------------------------------------------------------------------- |
| `init VIDEO`       | `jobs/<name>/job.json`을 만듭니다. 옵션: `--name`, `--language`, `--task`, `--target-language`.     |
| `extract JOB`      | 모노, 16 kHz, 16비트 PCM 오디오를 `media/<name>.wav`로 추출합니다.                                  |
| `transcribe JOB`   | 음성 활동 감지를 사용하여 전체 녹음을 인식합니다.                                                   |
| `gaps JOB`         | 단어가 인식되지 않은 구간을 나열합니다(`--min-gap`, `--start`, `--end`).                        |
| `recover JOB`      | 음성 활동 감지 없이 해당 구간을 다시 인식합니다(`--force`).                                        |
| `translations JOB` | 번역이 없는 세그먼트 ID에 대해 빈 항목이 있는 번역 파일을 만듭니다.                                 |
| `split JOB`        | 긴 큐를 휴지에서 나눕니다(`--max-duration`, `--pause`).                                       |
| `build JOB`        | 수정과 덮어쓰기를 적용하고, SRT를 빌드하고 검증한 뒤 `review.json`을 작성합니다.                    |
| `validate SRT`     | SRT 파일의 번호, 타임스탬프, 겹침을 검사합니다.                                                     |
| `compare SRT REF`  | 다른 SRT에서 대응하는 자막이 없는 줄을 나열합니다(`--anchor`, `--tolerance`).                         |
| `recheck JOB`      | 60초 이하의 구간을 다시 인식합니다(`--start`, `--end`, `--replace-id`).                             |
| `detect JOB`       | 작은 오디오에서 음성 후보 구간을 나열합니다(`--start`, `--end`, `--threshold`, `--gain`).           |
| `languages`        | 설치된 faster-whisper 버전의 언어 코드를 나열합니다.                                                |

`extract`와 `transcribe`는 `--force`를 추가하지 않으면 기존 파일을 교체하지 않습니다.

### 작업 파일

| 경로                                           | 내용                                                                              |
| ---------------------------------------------- | --------------------------------------------------------------------------------- |
| `jobs/<name>/job.json`                         | 작업 설정과 파일 경로                                                             |
| `jobs/<name>/source.<lang>.jsonl`              | 전사본, 한 줄에 세그먼트 하나(translate 작업은 `translated.en.jsonl`)             |
| `jobs/<name>/recognition.json`                 | 감지된 언어와 작업 종류                                                           |
| `jobs/<name>/translations/translations-*.json` | 검토를 거친 번역, 세그먼트 ID를 키로 사용                                         |
| `jobs/<name>/transcript-repairs.json`          | `recover`와 `recheck`로 얻은 세그먼트                                              |
| `jobs/<name>/recovered-gaps.json`              | `recover`가 확인한 구간                                                                 |
| `jobs/<name>/cue-overrides.json`               | 수동 큐 타이밍과 텍스트                                                                 |
| `jobs/<name>/split-cues.json`                  | `split`으로 나눈 큐                                                                     |
| `jobs/<name>/review.json`                      | 마지막 빌드의 검토 플래그                                                         |
| `media/<name>.wav`                             | 추출된 오디오                                                                     |
| `output/`                                      | 내보낸 자막 (BOM이 있는 UTF-8)                                                    |

> [!IMPORTANT]
> `build`, `split`, `gaps`, `recover`, `recheck`, `detect`는 추출된 WAV 파일을 읽습니다. `build`는 WAV의 길이를 사용하여 큐 타이밍을 제한합니다. WAV를 삭제했다면 먼저 `extract`를 다시 실행합니다. `run-subtitles.ps1`은 이 작업을 자동으로 수행합니다.

`media/`, `jobs/`, `output/`는 Git에서 제외됩니다. 필요하면 별도로 백업합니다.

## 검토와 수정

### 검토 플래그

빌드할 때마다 `review.json`이 확인이 필요한 세그먼트를 나열합니다.

- **`confidence/readability`**: 평균 로그 확률이 -0.7 미만, 무음 확률이 0.6 초과, 또는 초당 12자 초과(중국어, 일본어, 광둥어) 혹은 초당 20자 초과(그 밖의 언어)인 경우.
- **`cue longer than 8 seconds`**: 화면에 오래 표시되는 큐.

플래그는 경고이며 빌드를 중단하지 않습니다.

### 놓친 음성 복구

전체 인식은 음성 활동 감지를 사용합니다. 이 감지는 전화 목소리, 작은 음성, 심지어 일반 대화도 건너뛸 수 있습니다. `validate`와 `review.json`은 빠진 음성을 보고하지 않습니다. 단어가 없는 구간을 다시 인식하려면 스크립트에 `-Recover`를 추가합니다.

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

`-Recover`가 없으면 스크립트는 확인하지 않은 구간의 수만 표시합니다. 인식한 다음, 번역하기 전에 다음 명령을 직접 실행할 수도 있습니다.

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps`는 단어 사이의 간격을 측정합니다. 하나의 세그먼트가 놓친 음성이 있는 긴 구간에 걸칠 수 있기 때문입니다. 기본 최솟값은 4초입니다.
- `recover`는 모든 구간을 인식하고 구간마다 결과를 저장하므로 중간에 멈출 수 있습니다. 다음 실행은 확인하지 않은 구간부터 계속합니다. 모든 구간을 다시 인식하려면 `--force`를 사용합니다. 이 단계는 느립니다. CPU에서 `large-v3`를 사용했을 때 86초 분량의 오디오에 약 4분이 걸렸습니다.
- `translations`는 복구한 세그먼트를 위한 새 파일을 만듭니다.

복구한 줄을 모두 읽어 봅니다. 음악이나 무음 구간에서는 "시청해 주셔서 감사합니다"처럼 없는 텍스트를 만들어 낼 수 있습니다. 줄을 생략하려면 번역을 `null`로 지정합니다. 번역이 없는 작업에서는 `transcript-repairs.json`에서 해당 줄의 `segments` 목록을 비웁니다.

### 어려운 구간 다시 확인

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

시간은 비디오 시작 지점부터의 초 단위입니다. 놓친 구간을 추가하려면 `--replace-id`를 생략합니다. 수정 내용은 `transcript-repairs.json`에 저장되고, 새 세그먼트에는 사용하지 않은 ID가 부여됩니다. 검토를 거친 번역 작업에서는 `translations`를 다시 실행하고 새 항목을 채웁니다.

### 작은 음성 찾기

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

감지된 구간은 작업 폴더의 `quiet-speech-intervals.json`에 저장됩니다. 음성 감지는 속삭임을 놓치거나 다른 소리를 음성으로 잘못 판단할 수 있습니다.

> [!WARNING]
> 소음이 있거나 비언어적인 구간에서는 인식 결과가 없는 텍스트를 만들어 낼 수 있습니다. 이런 텍스트를 신뢰할 수 있는 것처럼 번역하지 마십시오. 오디오를 확인하고, 알아들을 수 없는 부분은 자막 언어로 표시합니다. 예: `[inaudible]` 또는 `［听不清］`.

### 긴 큐 나누기

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split`은 8초보다 긴 큐와 복구한 줄이 끼어드는 큐를 휴지에서 나눕니다. `run-subtitles.ps1`은 빌드할 때마다 먼저 이 명령을 실행합니다. 결과는 `split-cues.json`에 저장됩니다. 실행할 때마다 파일이 교체되므로 이 파일을 편집하지 마십시오. 타이밍을 직접 지정하려면 우선 적용되는 `cue-overrides.json`을 사용합니다. 번역문은 상대적 위치에 따라 배치되므로 타이밍을 확인합니다. 번역을 수정한 뒤에는 `build` 전에 `split`을 다시 실행합니다. 그전까지 `build`는 해당 세그먼트를 하나의 큐로 표시합니다.

### 큐 타이밍 덮어쓰기

긴 휴지는 단어 타임스탬프를 왜곡할 수 있습니다. `cue-overrides.json`에서 세그먼트의 큐를 교체합니다.

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

덮어쓰기는 전사본을 바꾸지 않습니다. 빈 목록은 해당 세그먼트를 생략합니다. 검토를 거친 번역 작업에서는 해당 세그먼트에 번역 항목이 여전히 있어야 합니다.

### 다른 자막 파일과 비교

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare`는 다른 UTF-8 SRT의 줄 중에서 내 파일에 자막이 없는 시간에 나오는 줄을 나열합니다. 두 파일의 언어는 달라도 됩니다. 다른 파일이 다른 편집본용이면 일치하는 시간을 `--anchor 참조시간=비디오시간`으로 지정합니다. 앵커가 하나이면 고정된 차이를 적용하고, 두 앵커 사이의 시간은 보간합니다. 화면에 표시된 글자인 줄도 있으므로 비디오도 확인합니다.

## 개발

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Python 코드는 [`.claude/rules/python-style.md`](../../.claude/rules/python-style.md)의 규칙을 따릅니다. Google 스타일 docstring, 모든 함수의 타입 힌트, 파일 경로에 `pathlib.Path` 사용.
