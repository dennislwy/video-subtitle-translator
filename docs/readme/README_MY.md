<div align="center">

# Video Subtitle Translator

*Transkripsikan dialog video pada mesin anda sendiri dan eksport sari kata yang bersih dan telah disahkan dalam mana-mana bahasa.*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](../../pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](../../LICENSE)

[Ciri-ciri](#ciri-ciri) • [Mula pantas](#mula-pantas) • [Aliran kerja](#aliran-kerja) • [Model](#pilih-model) • [Rujukan](#rujukan) • [Semak dan baiki](#semak-dan-baiki) • [Pembangunan](#pembangunan)

[English](../../README.md) | [简体中文](README_CN.md) | [繁體中文](README_TW.md) | [日本語](README_JA.md) | [한국어](README_KO.md) | **Bahasa Melayu**

</div>

Video Subtitle Translator mengekstrak audio dengan FFmpeg, mengecam pertuturan dengan [faster-whisper](https://github.com/SYSTRAN/faster-whisper), dan membina fail SubRip (`.srt`) yang disemak dari segi penomboran, masa dan pertindihan sebelum ditulis. Semuanya berjalan secara setempat: tiada API awan, kunci API atau muat naik.

> [!NOTE]
> Whisper hanya boleh menterjemah pertuturan ke dalam **bahasa Inggeris sahaja**. Untuk mana-mana bahasa sasaran lain (contohnya, pertuturan bahasa Jepun kepada sari kata bahasa Cina), aliran kerja menyediakan fail JSON yang anda isi dengan terjemahan yang telah disemak, secara manual atau dengan bantuan pembantu.

## Ciri-ciri

- **Aliran kerja satu arahan**: `run-subtitles.ps1` mencipta tugasan, mengekstrak audio, mengecam pertuturan, membina dan mengesahkan SRT, serta menggunakan semula langkah yang telah siap pada larian seterusnya.
- **Tiga mod sari kata**: transkripsi dalam bahasa asal, terjemahan Whisper ke dalam bahasa Inggeris, atau terjemahan yang telah disemak ke dalam mana-mana bahasa.
- **Output selamat**: sari kata dibina dalam fail sementara dan disahkan dahulu. Binaan yang gagal tidak akan menggantikan sari kata sedia ada.
- **Penanda semakan**: segmen berkeyakinan rendah, kelajuan bacaan yang pantas dan kue yang panjang disenaraikan dalam `review.json`.
- **Pembaikan bersasar**: kecam semula petikan pendek, pulihkan pertuturan perlahan yang terlepas, atau laraskan semula masa kue tanpa mengubah transkrip asal.
- **Pemulihan pertuturan yang terlepas**: cari bahagian tanpa perkataan yang dikecam, kecam semula, dan bandingkan hasilnya dengan fail sari kata lain.
- **Susun atur mengikut bahasa**: pemecahan baris yang mengekalkan perkataan untuk bahasa yang menggunakan ruang, dan baris yang lebih pendek untuk bahasa Cina, Jepun dan skrip yang serupa.

## Cara ia berfungsi

```mermaid
flowchart LR
    V[Video] -->|ekstrak| A["Audio WAV<br/>mono, 16 kHz"]
    A -->|transkripsi| T["Transkrip<br/>source.LANG.jsonl"]
    T -->|terjemahan| J["translations-*.json<br/>teks yang disemak"]
    T -->|bina| S["Fail .srt"]
    J -->|bina| S
    S -->|sahkan| OK[Sari kata yang disahkan]
```

Setiap video diproses dalam satu **tugasan** (job): folder dalam `jobs/<name>/` dengan manifest `job.json` yang menyimpan bahasa sumber, tugas, bahasa sasaran dan laluan fail.

## Mula pantas

### Prasyarat

- Python 3.11 atau lebih baharu
- [uv](https://docs.astral.sh/uv/)
- [FFmpeg](https://ffmpeg.org/) dalam `PATH`
- PowerShell 5.1 atau lebih baharu, untuk `run-subtitles.ps1`

### Pasang

```powershell
uv sync
uv run python subtitle.py --help
```

Pengecaman pertama memuat turun model yang dipilih ke `.cache/whisper-models/`, jadi capaian rangkaian diperlukan sekali sahaja.

### Jalankan

Letakkan video dalam `media/` dan jalankan satu arahan:

```powershell
# Pertuturan bahasa Jepun kepada sari kata bahasa Inggeris (terjemahan Whisper)
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

Hasilnya ialah `output/interview.en.srt`.

> [!TIP]
> Jika Windows menyekat skrip, jalankannya dengan dasar pelaksanaan untuk proses semasa sahaja:
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

Pengecaman pada CPU mengambil masa. Sebagai panduan, video dua jam dengan kira-kira 26 minit pertuturan mengambil masa 25–35 minit dengan model `turbo` lalai dan `-Threads 16`.

## Aliran kerja

| Mod                    | Pilihan tugasan          | Teks sari kata datang daripada                  |
| ---------------------- | ------------------------ | ----------------------------------------------- |
| Transkripsi (lalai)    | `--task transcribe`      | Pertuturan yang dikecam, dalam bahasa asal      |
| Terjemah ke Inggeris   | `--task translate`       | Terjemahan bahasa Inggeris Whisper bagi pertuturan |
| Terjemahan disemak     | `--target-language CODE` | Terjemahan yang anda sediakan, dalam mana-mana bahasa |

### Transkripsi dalam bahasa asal

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

Abaikan `-Language` untuk mengesan bahasa secara automatik. Bahasa yang dikesan disimpan dalam `jobs/<name>/recognition.json`.

### Terjemah pertuturan ke dalam bahasa Inggeris

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

Gunakan `medium` atau `large-v3` (lalai untuk tugas ini). Model `turbo` tidak dilatih untuk terjemahan, dan CLI menolaknya.

### Sediakan terjemahan yang telah disemak

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. Skrip mengecam pertuturan, menulis `jobs/interview-zh/translations/translations-001.json`, dan berhenti seketika.
2. Isi setiap entri dengan teks terjemahan. Kekalkan ID segmen berangka. Gunakan `null` untuk meninggalkan segmen bukan lisan.

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. Jalankan arahan yang sama sekali lagi untuk membina dan mengesahkan `output/interview-zh.zh.srt`.

Pengecaman boleh terlepas pertuturan. Tambah `-Recover` pada larian pertama, supaya fail itu turut mengandungi [pertuturan yang terlepas](#pulihkan-pertuturan-yang-terlepas) dan setiap baris mempunyai konteks yang lengkap.

Rentetan kosong menghentikan proses binaan. Kod `zh` tidak memilih skrip, jadi sediakan bahasa Cina Ringkas atau Tradisional mengikut keperluan anda.

> [!TIP]
> **Beberapa bahasa daripada satu pusingan pengecaman.** Pengecaman ialah langkah yang perlahan. Untuk menambah bahasa sasaran kedua tanpa mengecam audio sekali lagi:
>
> 1. Cipta tugasan kedua: `uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. Salin `media/interview-zh.wav` ke `media/interview-en.wav`.
> 3. Salin `source.ja.jsonl` daripada `jobs/interview-zh/` ke `jobs/interview-en/`, **kemudian** salin `recognition.json`. Skrip enggan menggunakan semula transkrip yang lebih baharu daripada `recognition.json`.
> 4. Jalankan `run-subtitles.ps1` dengan `-Name interview-en` dan isi fail terjemahan yang baharu.

### Namakan output mengikut nama video

Fail output dinamakan mengikut tugasan: `output/<name>.<language>.srt`, atau `output/<name>.srt` untuk tugasan dengan pengesanan bahasa automatik. Oleh itu, `-Name` tersuai mengubah nama fail. Untuk mengekalkan nama video supaya pemain memuatkan sari kata secara automatik, tetapkan `output` dalam `jobs/<name>/job.json` sebelum anda membina:

```json
"output": "../../output/interview.zh.srt"
```

## Pilih model

### Model yang disyorkan mengikut pasangan bahasa

faster-whisper menjalankan model Whisper OpenAI, jadi ia hanya boleh menterjemah pertuturan ke dalam bahasa Inggeris. Untuk sari kata terbaik, transkripsikan dengan model yang paling tepat bagi bahasa sumber, kemudian sediakan terjemahan sebagai teks.

| Sumber → sasaran     | Model pengecaman           | Aliran kerja         | Pilihan satu pusingan             |
| -------------------- | -------------------------- | -------------------- | --------------------------------- |
| Jepun → Inggeris     | `large-v3-turbo` (lalai)   | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| Jepun → Cina         | `large-v3-turbo` (lalai)   | `-TargetLanguage zh` | Tiada                             |
| Korea → Inggeris     | `large-v3`                 | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| Korea → Cina         | `large-v3`                 | `-TargetLanguage zh` | Tiada                             |

```powershell
# Jepun: model turbo lalai mengecam pertuturan, kemudian anda menyediakan terjemahan
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# Korea: gunakan model penuh untuk pengecaman
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# Terjemahan Inggeris satu pusingan: tiada teks untuk disediakan, kualiti lebih rendah
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

Sebab pilihan ini:

- **Terjemahan satu pusingan adalah kasar.** [Kertas Whisper](https://arxiv.org/abs/2212.04356) memberikan `large-v2` skor BLEU FLEURS pertuturan-ke-Inggeris sebanyak 18.9 untuk bahasa Jepun dan 21.3 untuk bahasa Korea (`medium`: 14.9 dan 19.2). Terjemahan teks yang melihat keseluruhan perbualan biasanya lebih baik.
- **Turbo tidak boleh menterjemah.** Ia ialah `large-v3` dengan 4 lapisan penyahkod dan bukannya 32, dan ia tidak dilatih untuk terjemahan. CLI menolaknya untuk `--task translate`.
- **Pengecaman bahasa Jepun sudah tepat** (kadar ralat aksara 5.3% untuk `large-v2`), jadi turbo memberikan peningkatan kelajuan yang besar dengan kehilangan yang kecil.
- **Pengecaman bahasa Korea mempunyai lebih banyak ralat** (kadar ralat perkataan 14.3% untuk `large-v2`), jadi model `large-v3` penuh berbaloi dengan masa tambahan. Cuba turbo pada satu video jika kelajuan lebih penting.
- **Satu transkrip melayani kedua-dua sasaran.** Cipta tugasan bahasa Inggeris dan bahasa Cina daripada satu pusingan pengecaman (lihat [petua di atas](#sediakan-terjemahan-yang-telah-disemak)).

> [!NOTE]
> Pada CPU, `large-v3` jelas lebih perlahan daripada turbo: ia mempunyai pengekod yang sama dan penyahkod yang lapan kali lebih besar. Uji pada satu video sebelum kelompok yang besar. `distil-large-v3` hanya untuk bahasa Inggeris dan tidak berfungsi untuk bahasa Jepun atau Korea.

### Semua model

| Model                      | Parameter | Transkripsi | Terjemah ke Inggeris | Gunakan untuk                                                          |
| -------------------------- | --------- | :---------: | :------------------: | ---------------------------------------------------------------------- |
| `tiny`                     | 39 M      |     Ya      |          Ya          | Percubaan pantas                                                       |
| `base`                     | 74 M      |     Ya      |          Ya          | Transkripsi ringan                                                     |
| `small`                    | 244 M     |     Ya      |          Ya          | Alternatif yang lebih kecil daripada `medium`                          |
| `medium`                   | 769 M     |     Ya      |          Ya          | Terjemahan Inggeris dengan parameter yang lebih sedikit                |
| `large-v3` (`large`)       | 1.55 B    |     Ya      |          Ya          | Lalai untuk terjemahan Inggeris; disyorkan untuk pengecaman bahasa Korea |
| `large-v3-turbo` (`turbo`) | 809 M     |     Ya      |        Tidak         | Lalai untuk transkripsi                                                |

- Transkripsi menggunakan `.cache/whisper-models/turbo` jika folder itu wujud, jika tidak `large-v3-turbo`.
- Model khusus bahasa Inggeris (`tiny.en`, `base.en`, `small.en`, `medium.en`) tidak boleh mengecam bahasa lain atau menterjemah.
- `--model PATH` memuatkan folder model CTranslate2 setempat.
- Model tidak disimpan dalam `job.json`. Hantar `--model` sekali lagi kepada `transcribe`, `recover` dan `recheck` jika anda tidak mahu model lalai.

Untuk menyenaraikan setiap nama model dalam versi faster-whisper yang dipasang:

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

Sokongan tugas mengikut [dokumentasi model Whisper](https://github.com/openai/whisper#available-models-and-languages). Bilangan parameter bukan keperluan memori.

## Rujukan

### Pilihan `run-subtitles.ps1`

| Pilihan           | Lalai              | Penerangan                                                                       |
| ----------------- | ------------------ | -------------------------------------------------------------------------------- |
| `-VideoPath`      | (diperlukan)       | Fail video. Letakkan laluan yang mengandungi ruang dalam tanda petikan.          |
| `-Name`           | Nama fail video    | Nama tugasan. Gunakan nama baharu bagi setiap aliran kerja pada video yang sama. |
| `-Language`       | `auto`             | Kod bahasa sumber.                                                               |
| `-Task`           | `transcribe`       | `transcribe` atau `translate` (bahasa Inggeris sahaja).                          |
| `-TargetLanguage` | —                  | Bahasa untuk terjemahan yang telah disemak.                                      |
| `-Model`          | Lalai tugas        | Nama model atau folder model setempat.                                           |
| `-Device`         | `cpu`              | `cpu`, `cuda` atau `auto`.                                                       |
| `-ComputeType`    | `int8`             | Jenis pengiraan CTranslate2.                                                     |
| `-Threads`        | `6`                | Benang CPU.                                                                      |
| `-BatchSize`      | `4`                | Saiz kelompok untuk pengecaman.                                                  |
| `-Recover`        | —                  | Kecam semula bahagian tanpa perkataan sebelum terjemahan. Perlahan.              |
| `-Force`          | —                  | Ekstrak dan kecam semula. Mengekalkan terjemahan, pembaikan dan penggantian kue. |

Untuk tugasan sedia ada, skrip menggunakan bahasa, tugas dan sasaran yang disimpan. Tetapan yang anda hantar mesti sepadan dengannya. Pilihan model dan inferens hanya terpakai apabila pengecaman dijalankan. Untuk menukar model bagi tugasan yang telah siap, gunakan `-Force` atau `-Name` baharu.

### Arahan `subtitle.py`

Jalankan `uv run python subtitle.py <command> --help` untuk semua pilihan.

| Arahan             | Penerangan                                                                                           |
| ------------------ | ---------------------------------------------------------------------------------------------------- |
| `init VIDEO`       | Cipta `jobs/<name>/job.json`. Pilihan: `--name`, `--language`, `--task`, `--target-language`.        |
| `extract JOB`      | Ekstrak audio PCM mono, 16 kHz, 16-bit ke `media/<name>.wav`.                                        |
| `transcribe JOB`   | Kecam keseluruhan rakaman dengan pengesanan aktiviti suara.                                          |
| `gaps JOB`         | Senaraikan bahagian tanpa perkataan yang dikecam (`--min-gap`, `--start`, `--end`).                  |
| `recover JOB`      | Kecam semula bahagian tersebut tanpa pengesanan aktiviti suara (`--force`).                          |
| `translations JOB` | Cipta fail terjemahan dengan entri kosong bagi ID segmen yang belum mempunyainya.                    |
| `split JOB`        | Bahagikan kue panjang pada jeda (`--max-duration`, `--pause`).                                       |
| `build JOB`        | Gunakan pembaikan dan penggantian, bina SRT, sahkannya dan tulis `review.json`.                      |
| `validate SRT`     | Semak penomboran, cap masa dan pertindihan bagi fail SRT.                                            |
| `compare SRT REF`  | Senaraikan baris SRT lain yang tiada sari kata (`--anchor`, `--tolerance`).                          |
| `recheck JOB`      | Kecam semula petikan 60 saat atau kurang (`--start`, `--end`, `--replace-id`).                       |
| `detect JOB`       | Senaraikan selang pertuturan calon dalam audio yang perlahan (`--start`, `--end`, `--threshold`, `--gain`). |
| `languages`        | Senaraikan kod bahasa bagi versi faster-whisper yang dipasang.                                       |

`extract` dan `transcribe` tidak menggantikan fail sedia ada kecuali anda menambah `--force`.

### Fail tugasan

| Laluan                                         | Kandungan                                                                          |
| ---------------------------------------------- | ---------------------------------------------------------------------------------- |
| `jobs/<name>/job.json`                         | Tetapan tugasan dan laluan fail                                                    |
| `jobs/<name>/source.<lang>.jsonl`              | Transkrip, satu segmen setiap baris (`translated.en.jsonl` untuk tugas terjemahan) |
| `jobs/<name>/recognition.json`                 | Bahasa dan tugas yang dikesan                                                      |
| `jobs/<name>/translations/translations-*.json` | Terjemahan yang telah disemak, mengikut ID segmen                                  |
| `jobs/<name>/transcript-repairs.json`          | Segmen daripada `recover` dan `recheck`                                            |
| `jobs/<name>/recovered-gaps.json`              | Bahagian yang telah disemak oleh `recover`                                         |
| `jobs/<name>/cue-overrides.json`               | Masa dan teks kue manual                                                           |
| `jobs/<name>/split-cues.json`                  | Kue yang dibahagikan oleh `split`                                                  |
| `jobs/<name>/review.json`                      | Penanda semakan daripada binaan terakhir                                           |
| `media/<name>.wav`                             | Audio yang diekstrak                                                               |
| `output/`                                      | Sari kata yang dieksport (UTF-8 dengan BOM)                                        |

> [!IMPORTANT]
> `build`, `split`, `gaps`, `recover`, `recheck` dan `detect` membaca fail WAV yang diekstrak: `build` menggunakan tempohnya untuk mengehadkan masa kue. Jika anda memadam fail WAV, jalankan `extract` sekali lagi dahulu. `run-subtitles.ps1` melakukannya secara automatik.

`media/`, `jobs/` dan `output/` dikecualikan daripada Git. Sandarkannya secara berasingan jika anda memerlukannya.

## Semak dan baiki

### Penanda semakan

Selepas setiap binaan, `review.json` menyenaraikan segmen yang perlu disemak:

- **`confidence/readability`**: purata kebarangkalian log di bawah -0.7, kebarangkalian tiada-pertuturan melebihi 0.6, atau lebih daripada 12 aksara sesaat (bahasa Cina, Jepun, Kantonis) atau 20 aksara sesaat (bahasa lain).
- **`cue longer than 8 seconds`**: kue yang kekal di skrin untuk masa yang lama.

Penanda ini ialah amaran. Ia tidak menghentikan proses binaan.

### Pulihkan pertuturan yang terlepas

Pengecaman penuh menggunakan pengesanan aktiviti suara, yang boleh melangkau suara telefon, pertuturan perlahan, malah dialog biasa. `validate` dan `review.json` tidak melaporkan pertuturan yang hilang. Tambah `-Recover` pada skrip untuk mengecam semula bahagian tanpa perkataan:

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

Tanpa `-Recover`, skrip hanya memaparkan bilangan bahagian yang belum disemak. Anda juga boleh menjalankan arahan ini sendiri, selepas pengecaman dan sebelum anda menterjemah:

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps` mengukur jarak antara perkataan, kerana satu segmen boleh merentasi bahagian panjang yang mengandungi pertuturan yang terlepas. Minimum lalai ialah 4 saat.
- `recover` mengecam setiap bahagian dan menyimpan hasil selepas setiap satu, jadi anda boleh menghentikannya. Larian seterusnya menyambung dengan bahagian yang belum disemak. Untuk mengecam semula semua bahagian, gunakan `--force`. Langkah ini perlahan: dengan `large-v3` pada CPU, 86 saat audio mengambil masa kira-kira 4 minit.
- `translations` mencipta fail baharu untuk segmen yang dipulihkan.

Baca setiap baris yang dipulihkan. Pengecaman boleh mereka-reka teks semasa muzik atau senyap, seperti "Terima kasih kerana menonton". Untuk meninggalkan sesuatu baris, gunakan `null` sebagai terjemahannya. Dalam tugasan tanpa terjemahan, kosongkan senarai `segments` baris itu dalam `transcript-repairs.json`.

### Semak semula petikan yang sukar

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

Masa dalam saat dari permulaan video. Abaikan `--replace-id` untuk menambah petikan yang terlepas. Pembaikan disimpan ke `transcript-repairs.json`, dan segmen baharu mendapat ID yang belum digunakan. Untuk tugasan terjemahan yang disemak, jalankan `translations` sekali lagi dan isi entri yang baharu.

### Cari pertuturan perlahan

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

Selang disimpan ke `quiet-speech-intervals.json` dalam folder tugasan. Pengesanan pertuturan boleh terlepas bisikan dan boleh tersilap menganggap bunyi lain sebagai pertuturan.

> [!WARNING]
> Pengecaman boleh mereka-reka teks dalam bahagian yang bising atau bukan lisan. Jangan terjemah teks sebegitu seolah-olah ia boleh dipercayai. Semak audio, dan tandakan perkataan yang tidak jelas dalam bahasa sari kata, contohnya `[inaudible]` atau `［听不清］`.

### Bahagikan kue yang panjang

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split` membahagikan kue yang melebihi 8 saat pada jeda, dan kue yang disampuk oleh baris yang dipulihkan. `run-subtitles.ps1` menjalankannya sebelum setiap binaan. Hasilnya disimpan ke `split-cues.json`. Jangan sunting fail ini, kerana setiap larian menggantikannya. Untuk menetapkan masa sendiri, gunakan `cue-overrides.json`, yang diutamakan. Teks terjemahan diletakkan mengikut kedudukan relatifnya, jadi semak masanya. Selepas menyunting terjemahan, jalankan `split` sekali lagi sebelum `build`; sehingga itu, `build` memaparkan segmen itu sebagai satu kue.

### Gantikan masa kue

Jeda yang panjang boleh memesongkan cap masa perkataan. Gantikan kue bagi sesuatu segmen dalam `cue-overrides.json`:

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

Penggantian tidak mengubah transkrip. Senarai kosong meninggalkan segmen itu. Dalam tugasan terjemahan yang disemak, segmen itu masih mesti mempunyai entri terjemahan.

### Bandingkan dengan fail sari kata lain

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare` menyenaraikan baris daripada SRT UTF-8 lain pada masa fail anda tiada sari kata. Kedua-dua fail boleh menggunakan bahasa yang berbeza. Jika fail lain itu untuk suntingan video yang berbeza, berikan masa yang sepadan sebagai `--anchor RUJUKAN=VIDEO`. Satu sauh menetapkan ofset tetap. Masa antara dua sauh diinterpolasi. Sesetengah baris ialah teks pada skrin, jadi lihat video juga.

## Pembangunan

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Kod Python mengikut peraturan dalam [`.claude/rules/python-style.md`](../../.claude/rules/python-style.md): docstring gaya Google, petunjuk jenis pada setiap fungsi, dan `pathlib.Path` untuk laluan fail.
