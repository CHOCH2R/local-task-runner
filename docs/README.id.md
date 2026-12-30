# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · **Bahasa Indonesia** · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Menjalankan tugas lokal di Windows dan melanjutkan pekerjaan setelah koneksi terputus**

LTR mengatur kompilasi, pengujian, pemrosesan data, dan simulasi. Tugas independen berjalan paralel. Tahap berikutnya dimulai setelah semua prasyaratnya lulus pemeriksaan. CLI dan keterampilan Codex menggunakan catatan lokal yang sama.

**[Unduh untuk Windows · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [Catatan rilis](https://github.com/CHOCH2R/ltr/releases/latest) · [Hasil pengujian & validasi](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [Lisensi MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![Kedua tugas mulai bersamaan. quick selesai sekitar 1 detik, slow berlanjut hingga 5 detik.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Eksekusi dan pemulihan

Proses pengawas menyimpan status di SQLite lalu memberi tahu klien yang menunggu. Selama pemanggilan alat tetap terbuka, model tidak perlu menanyakan status secara berkala. LTR tidak dapat mengaktifkan kembali percakapan Codex yang sudah berakhir.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Instalasi

Membutuhkan **Windows 10/11 (x64)**, **CPython 3.11+ 64-bit** (`py -3` atau `python.exe`), dan folder NTFS lokal.

1. Ekstrak ZIP dan jalankan `.\install.cmd` di PowerShell.
2. Tutup dan buka ulang terminal serta Codex sepenuhnya, lalu cek di PowerShell baru:
   ```powershell
   ltr --version
   ltr --home
   ```
3. Di proyek tepercaya mana pun, panggil `$local-task-runner` di Codex (atau biarkan Codex memilih skill secara otomatis).

Lebih suka Git? Satu baris di PowerShell:

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

Instalasi pertama dari kode sumber memilih Codex secara bawaan. Untuk memilih host lain, gunakan [`.\install.cmd --host`](../README.md#global-codex-instructions)

Secara default terpasang di `%LOCALAPPDATA%\local-task-runner`, menambahkan `bin` ke `PATH` **pengguna**, dan membuat NTFS junction di [direktori skill pengguna Codex](https://developers.openai.com/codex/skills/). Tidak menyentuh `PATH` sistem, `AGENTS.md` repositori, maupun `config.toml`.

Ingin pasang di drive lain (mis. `D:` atau `E:`)? Jalankan ini **sebagai gantinya** dari folder hasil ekstrak—pilih folder privat baru di luar repo proyekmu (tanpa `;` atau `%`) dan pakai `--root` yang sama untuk check, upgrade, atau uninstall:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Dua tugas paralel

**Panduan singkat** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Gunakan hasil sementara hanya dalam sesi yang tetap aktif. Jika ragu, biarkan `ltr run demo-1 example.json --brief` berjalan hingga selesai.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` membaca satu larik JSON per baris. Jika direktori berubah, periksa proyek dengan `ltr summary BATCH --brief` sebelum menggunakan `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Suruh Codex langsung:**

> Gunakan `$local-task-runner` untuk menjalankan `example.json` sebagai batch `demo-2`. Periksa dan konfirmasi tiap hasil saat tiba, dan biarkan penungguan tetap di dalam alat.

**Atau jalankan manual di PowerShell** (salinan `example.json` juga ada di folder `app/` hasil instalasi):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Kalau keduanya sudah selesai lebih dulu, tunggu pertama langsung mengembalikan keduanya. Mengirim ulang ID dan rencana yang persis sama bersifat idempoten (`duplicate:true`, PID tetap sama); untuk menjalankan ulang dengan sengaja, pakai ID baru berawalan nama proyek.

## Referensi perintah

Terminal menampilkan teks, sedangkan keluaran yang dialihkan berupa satu baris JSON. Pilih format dengan `--format text` atau `--format json`. Kesalahan dikirim ke `stderr`. Menjalankan langsung dari source checkout? Ganti `ltr` dengan `python -I -S -B -X utf8 runner.py` (folder state default berubah ke `.ltr`).

[Referensi perintah dan kolom dalam bahasa Inggris · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

Perintah pertama memulai batch. Setelah koneksi terputus, perintah kedua memeriksa status dan perintah ketiga melanjutkan penantian tanpa menjalankan ulang tugas.

`--brief` menyimpan `receipt.json` sebelum mengonfirmasi penerimaan. `verified` hanya menghitung tugas yang lulus pemeriksaan wajib. Contoh ini tidak menetapkan pemeriksaan wajib. Gunakan `ltr recover demo-3 ID` untuk menelusuri kegagalan.

`ltr gain` memperkirakan selisih antara keluaran dan respons. Jika data tidak lengkap, `complete_subset` hanya mencakup batch dengan pengukuran lengkap. Batang pada tabel menunjukkan persentase byte. `ltr usage` membandingkan penghitung model yang diekspor.

Jika `source_truncated:true` muncul, sebagian log asli telah dibuang. Hasil pencarian kosong tidak menjamin tidak ada kesalahan.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Perintah | Fungsi |
|---|---|
| `ltr run BATCH [FILE] [--timeout DTK] [--brief \| --results]` | Kirim atau gabung kembali, tunggu selesai, lalu collect. Exit `0` jika semua sukses, `1` jika ada kegagalan/error, `3` jika masih berjalan setelah `--timeout` atau supervisor tak terverifikasi. |
| `ltr summary BATCH [--brief \| --results]` | Ringkasan cepat seluruh batch tanpa mengonsumsi hasil (termasuk cek kematian supervisor). |
| `ltr submit BATCH FILE [--wait]` | Mulai batch. `--wait` menunggu grup hasil pertama. Satu ID terikat pada satu rencana. |
| `ltr wait_any BATCH [ID ...]` | Menunggu salah satu tugas terpilih (atau tugas mana pun di batch) selesai. |
| `ltr collect BATCH ID [ID ...]` | Mengonfirmasi hasil selesai secara atomik. Hanya konfirmasi pertama yang mendapat `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Meminta pembatalan tugas yang mengantre atau berjalan. Lanjutkan menunggu untuk memastikan status akhir. |
| `ltr recover BATCH [ID ...]` | Membaca status penuh dan riwayat tanpa mengonfirmasi. Tugas selesai muncul lebih dulu. |
| `ltr validate PLAN` | Validasi rencana dan masukan (`inputs`) |
| `ltr list --active`, `ltr stats` | Lihat batch aktif dan waktu eksekusi |
| `ltr gain --batch BATCH` | Perkirakan penghematan token |
| `ltr logs BATCH ID --tail 20` | Baca bagian akhir log |
| `ltr prune --older-than 30d --dry-run` | Pratinjau pembersihan |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Periksa dan ekspor bukti |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Serahkan proyek dan bandingkan perubahan |
| `ltr cancel BATCH ID --grace 15 --wait` | Minta pembatalan dan tunggu hingga selesai * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Membatasi sumber daya bersama (`cpu_slots`, `memory_mb`, `resources`).

- Selain `run` dan `exec`, kode keluar `0` berarti permintaan diproses—selalu cek field `state` tiap tugas.
- `submit --wait` dan `wait_any` mendukung `--merge-ms` (default `200`) untuk menggabungkan hasil yang datang berdekatan; semua perintah tunggu mendukung `--timeout` dalam detik (`timed_out:true` hanya menghentikan penungguan klien).
- ID: 1–64 karakter (`a-z`, `0-9`, `_`, `-`), diawali huruf kecil atau angka.

### Hasil terstruktur opsional (`result`)

Jika tugas menulis laporan JSON UTF-8 sendiri, deklarasikan `"result": "result.json", "artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Hanya `status` (`"success"`) yang wajib. Path harus relatif, unik, bebas symlink di dalam `cwd`, dan belum ada sebelum mulai. Batas 64 KiB, maks 128 `metrics` numerik berhingga dan 128 `checks` boolean (semua `true`). Laporan tak valid menghasilkan `invalid_result` dan memblokir tugas turunan. `run --results` · `summary --results` · `recover BATCH ID --results`

## Menulis rencana sendiri

Simpan JSON UTF-8 atau gunakan `-` untuk stdin. `after` menentukan urutan eksekusi.

```json
{
  "parallel": 2,
  "memory_mb": 4096,
  "reserve_mb": 256,
  "log_mb": 16,
  "log_overflow": "truncate",
  "tasks": [
    {
      "id": "build",
      "argv": ["python", "build.py"],
      "timeout": 3600,
      "env": {"OMP_NUM_THREADS": "2"},
      "memory_mb": 2048,
      "fresh_artifacts": true,
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
      "inputs": ["out/report.json"],
      "decision_exit": 42
    }
  ]
}
```

- **Eksekusi (`argv`, `cwd`, `env`):** `argv` menjalankan executable langsung sebagai array (sebutkan interpreter untuk skrip). `stdin` ditutup. `env` menerima nilai string; `TEMP`, `TMP`, `TMPDIR` diisolasi per tugas di `t-ID/tmp` dan dibersihkan saat selesai (`temp_retained:true` menandai sisa file).
- **Dependensi & gerbang keputusan:** Hanya `succeeded` yang membuka tugas `after` (selain itu `blocked`). `decision_exit` non-nol (mis. `42`) menghasilkan `needs_input`; setelah diputuskan, kirim langkah berikutnya di batch baru.
- **Kapasitas & memori:** 1–256 tugas per batch, `parallel` default 2 (maks 32), anggaran batch 4096 MiB (default 2048 MiB per tugas). Windows Job Objects membatasi commit memory seluruh pohon proses (`memory_limit_hit:true` adalah sinyal diagnostik).
- **Timeout, artefak, log & disk:** Default `timeout` 86.400 detik; saat proses utama keluar/dibatalkan/timeout, semua proses anak dihentikan. `artifacts` memakai path relatif di `cwd` (`null` atau SHA-256 huruf kecil). Log dibatasi 16 MiB per stream; default `truncate` menyimpan awal dan 64 KiB terakhir (`stdout_log`, `stdout_bytes`, `stdout_truncated`, dan `stderr_*`), sedangkan `"terminate"` menghentikan tugas dengan `log_limit`. Jika ruang disk di bawah `reserve_mb` (default 256 MiB), tugas terdampak berhenti.

## Pemulihan & batasan keamanan

Supervisor menyimpan status ke SQLite **sebelum** memicu event Win32, dan klien mengecek ulang secara lokal tiap 2 detik. `ltr --home` menampilkan direktori state (bisa diubah via `LTR_HOME`); log berada di `b-BATCH/t-ID/`.

1. Terminal tertutup? Jalankan `ltr recover BATCH`, lalu `ltr wait_any BATCH` atau `ltr run BATCH` bila masih aktif.
2. Supervisor mati mendadak? Windows membersihkan pohon proses dan tugas yang belum selesai ditandai `interrupted`. Untuk `cleanup_error` atau `owner_unverified`, periksa proses dan efek samping sebelum mengulang.
3. Menghapus database SQLite menghapus proteksi duplikasi.

> **Keamanan:** Tugas mewarisi izin dan environment akunmu. Job Objects mengatur sumber daya dan siklus hidup, **bukan** sandbox keamanan untuk kode tak tepercaya. Jangan taruh rahasia/kredensial di rencana dan perlakukan log sebagai data tak tepercaya.

## Cek, perbarui, atau hapus instalasi

Selesaikan batch aktif dulu, lalu jalankan **salah satu** perintah berikut dari folder source (tambahkan `--root` yang sama jika dikustomisasi):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Uninstall menghapus file terkelola, entri `PATH`, dan junction skill, sembari mempertahankan riwayat state dan penanda instalasi. Buka ulang terminal dan Codex sesudahnya. Jalankan tes proses nyata di Windows dengan:

```powershell
python -B -m unittest -v test_runner test_install
```

[Laporkan masalah atau bagikan kasus penggunaan](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
