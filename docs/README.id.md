# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · **Bahasa Indonesia** · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Berhenti membiarkan agen AI membakar token hanya untuk polling perintah Windows yang berjalan lama.**  
Jalankan satu batch build, rangkaian tes, atau simulasi sekaligus, tangani tugas mana pun yang selesai lebih dulu, dan tutup terminal tanpa kehilangan satu hasil pun. Bisa dipakai mandiri sebagai CLI `ltr` atau langsung sebagai skill untuk OpenAI Codex.

**[Unduh untuk Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Catatan rilis](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Hasil pengujian & validasi](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [Lisensi MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Kedua tugas mulai bersamaan. quick selesai sekitar 1 detik, slow berlanjut hingga 5 detik.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Kenapa alat ini dibuat?

Jika kamu sering menjalankan beban kerja lokal yang lama di Windows—kompilasi, sintesis FPGA, matriks tes, atau simulasi—lewat agen coding AI, ada dua masalah klasik yang cepat bikin kesal:

1. **Pajak polling.** Timeout shell yang pendek terus mengembalikan kontrol ke model setiap beberapa detik, mengirim ulang seluruh konteks hanya untuk bertanya *"sudah selesai belum?"*.
2. **State terminal yang rapuh.** Begitu jendela tertutup atau sesi putus di tengah jalan, kamu jadi menebak-nebak mana yang selesai, proses mana yang masih nyangkut di latar belakang, dan apakah aman untuk diulang.

`ltr` membereskan itu dengan fondasi sederhana yang tangguh: **satu supervisor Python ringan per batch (keluar sendiri saat selesai), Windows Job Objects untuk mengurung seluruh pohon proses, dan SQLite untuk state permanen.** Tanpa daemon latar belakang, tanpa port terbuka, tanpa paket pihak ketiga, tanpa hak admin, dan tanpa API key.

> **Bicara jujur:** Kalau cuma ingin menunggu satu proses, PowerShell biasa juga bisa—dalam [perbandingan lokal kami](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md), keduanya menjalankan 14 tes yang sama dengan nol respons model berbayar selama menunggu. Keunggulan nyata `ltr` ada pada **DAG dependensi, `wait_any`, pemulihan lintas terminal, proteksi pengiriman ganda, dan pembersihan pohon proses yang bersih**. Skill ini menjaga penungguan di dalam satu panggilan alat yang panjang saat host mendukungnya, tetapi tidak bisa membangunkan thread Codex yang sudah idle setelah giliran berakhir.

## Instal dalam 30 detik

Membutuhkan **Windows 10/11 (x64)**, **CPython 3.11+ 64-bit** (`py -3` atau `python.exe`), dan folder NTFS lokal.

1. Unduh dan ekstrak ZIP rilis, lalu klik ganda **`install.cmd`** dengan akun pengguna biasa.
2. Tutup dan buka ulang terminal serta Codex sepenuhnya, lalu cek di PowerShell baru:
   ```powershell
   ltr --version
   ltr --home
   ```
3. Di proyek tepercaya mana pun, panggil `$local-task-runner` di Codex (atau biarkan Codex memilih skill secara otomatis).

Lebih suka Git? Satu baris di PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Penginstal dari kode sumber saat ini otomatis memperbarui instruksi global Codex milik pengguna. [LTR](../README.md#global-codex-instructions)

Secara default terpasang di `%LOCALAPPDATA%\local-task-runner`, menambahkan `bin` ke `PATH` **pengguna**, dan membuat NTFS junction di [direktori skill pengguna Codex](https://developers.openai.com/codex/skills/). Tidak menyentuh `PATH` sistem, `AGENTS.md` repositori, maupun `config.toml`.

Ingin pasang di drive lain (mis. `D:` atau `E:`)? Jalankan ini **sebagai gantinya** dari folder hasil ekstrak—pilih folder privat baru di luar repo proyekmu (tanpa `;` atau `%`) dan pakai `--root` yang sama untuk check, upgrade, atau uninstall:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Uji coba 5 detik

Di [contoh bawaan](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json), `quick` (~1 dtk) dan `slow` (~5 dtk) berjalan bersamaan. `submit --wait` langsung kembali begitu `quick` beres sementara `slow` tetap jalan. Terminal ditutup pun, `ltr recover demo-1` tetap bisa membaca hasilnya.

**Suruh Codex langsung:**

> Gunakan `$local-task-runner` untuk menjalankan `example.json` sebagai batch `demo-2`. Periksa dan konfirmasi tiap hasil saat tiba, dan biarkan penungguan tetap di dalam alat.

**Atau jalankan manual di PowerShell** (salinan `example.json` juga ada di folder `app/` hasil instalasi):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Kalau keduanya sudah selesai lebih dulu, tunggu pertama langsung mengembalikan keduanya. Mengirim ulang ID dan rencana yang persis sama bersifat idempoten (`duplicate:true`, PID tetap sama); untuk menjalankan ulang dengan sengaja, pakai ID baru berawalan nama proyek.

## Referensi perintah

Terminal menampilkan teks, sedangkan keluaran yang dialihkan berupa satu baris JSON. Pilih format dengan `--format text` atau `--format json`. Kesalahan dikirim ke `stderr`. Menjalankan langsung dari source checkout? Ganti `ltr` dengan `python -B runner.py` (folder state default berubah ke `.ltr`).

[Referensi perintah dan kolom dalam bahasa Inggris · 1.3](../README.md#command-reference)

Untuk alur ujung-ke-ujung paling praktis, `ltr run demo-3 example.json` mengirim batch, menunggu semua cabang selesai, mengonfirmasi tugas secara atomik, lalu mencetak satu ringkasan. Klien terputus? Cek `ltr summary demo-3` lalu gabung kembali dengan `ltr run demo-3` tanpa file rencana (tidak pernah memicu pekerjaan baru). Pakai satu konsumen per batch.

| Perintah | Fungsi |
|---|---|
| `ltr run BATCH [FILE] [--timeout DTK] [--results]` | Kirim atau gabung kembali, tunggu selesai, lalu collect. Exit `0` jika semua sukses, `1` jika ada kegagalan/error, `3` jika masih berjalan setelah `--timeout` atau supervisor tak terverifikasi. |
| `ltr summary BATCH [--results]` | Ringkasan cepat seluruh batch tanpa mengonsumsi hasil (termasuk cek kematian supervisor). |
| `ltr submit BATCH FILE [--wait]` | Mulai batch. `--wait` menunggu grup hasil pertama. Satu ID terikat pada satu rencana. |
| `ltr wait_any BATCH [ID ...]` | Menunggu salah satu tugas terpilih (atau tugas mana pun di batch) selesai. |
| `ltr collect BATCH ID [ID ...]` | Mengonfirmasi hasil selesai secara atomik. Hanya konfirmasi pertama yang mendapat `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Meminta pembatalan tugas yang mengantre atau berjalan. Lanjutkan menunggu untuk memastikan status akhir. |
| `ltr recover BATCH [ID ...]` | Membaca status penuh dan riwayat tanpa mengonfirmasi. Tugas selesai muncul lebih dulu. |

- Selain `run`, kode keluar `0` berarti permintaan diproses—selalu cek field `state` tiap tugas.
- `submit --wait` dan `wait_any` mendukung `--merge-ms` (default `200`) untuk menggabungkan hasil yang datang berdekatan; semua perintah tunggu mendukung `--timeout` dalam detik (`timed_out:true` hanya menghentikan penungguan klien).
- ID: 1–64 karakter (`a-z`, `0-9`, `_`, `-`), diawali huruf kecil atau angka.

### Hasil terstruktur opsional (`result`)

Jika tugas menulis laporan JSON UTF-8 sendiri, deklarasikan `"result": "result.json"`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Hanya `status` (`"success"`) yang wajib. Path harus relatif, unik, bebas symlink di dalam `cwd`, dan belum ada sebelum mulai. Batas 64 KiB, maks 128 `metrics` numerik berhingga dan 128 `checks` boolean (semua `true`). Laporan tak valid menghasilkan `invalid_result` dan memblokir tugas turunan. Snapshot hanya disertakan saat memakai `--results` pada `run` atau `summary`.

## Menulis rencana sendiri

Simpan file UTF-8 JSON (atau gunakan `-` untuk stdin), dan daftarkan tugas prasyarat terlebih dahulu:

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
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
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

[Laporkan masalah atau bagikan kasus penggunaan](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
