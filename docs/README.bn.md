# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · **বাংলা** · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Windows-এ স্থানীয় কাজ চালানো ও সংযোগ ফিরে পাওয়া**

LTR বিল্ড, পরীক্ষা, তথ্য প্রক্রিয়াকরণ ও সিমুলেশনের কাজ পরিচালনা করে। স্বতন্ত্র কাজ একসঙ্গে চলে। পূর্বশর্ত যাচাই হলে পরবর্তী ধাপ শুরু হয়। CLI ও Codex স্কিল একই স্থানীয় রেকর্ড ব্যবহার করে।

**[Windows-এর জন্য ডাউনলোড করুন · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [রিলিজ নোট](https://github.com/CHOCH2R/ltr/releases/latest) · [পরীক্ষা ও যাচাইকরণ](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT লাইসেন্স](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![দুটি টাস্ক একসাথে শুরু হয়। quick প্রায় ১ সেকেন্ডে এবং slow ৫ সেকেন্ডে শেষ হয়।](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## কাজ চালানো ও পুনরায় সংযোগ

তত্ত্বাবধায়ক SQLite-এ অবস্থা লিখে অপেক্ষারত ক্লায়েন্টকে জানায়। টুলের কল চালু থাকলে মডেলকে বারবার অবস্থা জানতে হয় না। শেষ হয়ে যাওয়া Codex কথোপকথন LTR আবার চালু করতে পারে না।

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## ইনস্টলেশন

প্রয়োজন: **Windows 10/11 (x64)**, **64-বিট CPython 3.11+** (`py -3` বা `python.exe`) এবং একটি লোকাল NTFS ফোল্ডার।

1. ZIP খুলে PowerShell থেকে `.\install.cmd` চালান।
2. টার্মিনাল ও Codex পুরোপুরি রিস্টার্ট করুন, তারপর নতুন PowerShell-এ যাচাই করুন:
   ```powershell
   ltr --version
   ltr --home
   ```
3. যেকোনো বিশ্বস্ত প্রজেক্টে Codex-এ `$local-task-runner` কল করুন (অথবা Codex-কে নিজেই স্কিলটি বেছে নিতে দিন)।

Git ব্যবহার করেন? PowerShell-এ এক লাইনের কমান্ড:

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

সোর্স থেকে প্রথমবার ইনস্টল করলে ডিফল্টভাবে Codex নির্বাচিত হয়। অন্য হোস্ট বেছে নিতে ব্যবহার করুন [`.\install.cmd --host`](../README.md#global-codex-instructions)

ডিফল্টভাবে `%LOCALAPPDATA%\local-task-runner`-এ ইনস্টল হয়, ইউজার `PATH`-এ `bin` যোগ করে এবং [Codex ইউজার স্কিল ফোল্ডারে](https://developers.openai.com/codex/skills/) একটি NTFS জাংশন তৈরি করে। সিস্টেম `PATH`, রিপোজিটরির `AGENTS.md` বা `config.toml` স্পর্শ করে না। অন্য ড্রাইভে (`D:` বা `E:`) রাখতে চাইলে আনজিপ ফোল্ডার থেকে নিচের কমান্ড চালান (`;` বা `%` ছাড়া নতুন প্রাইভেট ফোল্ডার নিন এবং পরবর্তীতে একই `--root` ব্যবহার করুন):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## দুটি কাজ একসঙ্গে চালানো

**সংক্ষিপ্ত নির্দেশিকা** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

কেবল স্থায়ী সেশনে মধ্যবর্তী ফলাফল নিন। নিশ্চিত না হলে `ltr run demo-1 example.json --brief` শেষ হওয়া পর্যন্ত চালু রাখুন।

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` প্রতি লাইনে একটি JSON অ্যারে পড়ে। ডিরেক্টরি বদলালে `--expect-plan PLAN_ID` দেওয়ার আগে `ltr summary BATCH --brief` দিয়ে প্রকল্পটি যাচাই করুন।

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Codex-কে সরাসরি বলুন:**

> `$local-task-runner` দিয়ে `example.json`-কে ব্যাচ `demo-2` হিসেবে চালাও। প্রতিটি রেজাল্ট আসার সাথে সাথে যাচাই ও কনফার্ম করো এবং অপেক্ষাটা টুলের ভেতরেই রাখো।

**অথবা PowerShell-এ নিজে চালান** (ইনস্টলেশনের `app/` ফোল্ডারেও `example.json` আছে):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

দুটি টাস্ক আগেই শেষ হয়ে থাকলে প্রথম অপেক্ষাতেই দুটি একসাথে আসে। একই ব্যাচ ID ও প্ল্যান আবার পাঠালে `duplicate:true` ফেরত আসে। নতুন রানের জন্য প্রজেক্টের নামসহ নতুন ID দিন।

## কমান্ড রেফারেন্স

টার্মিনালে পাঠযোগ্য লেখা এবং আউটপুট অন্যত্র পাঠালে এক লাইনের JSON দেখা যায়। `--format text` বা `--format json` দিয়ে ফরম্যাট বেছে নিন। ত্রুটি যায় `stderr`-এ। ইনস্টল ছাড়া সোর্স থেকে চালাতে `ltr`-এর বদলে `python -I -S -B -X utf8 runner.py` ব্যবহার করুন (ডিফল্ট স্টেট ফোল্ডার `.ltr`)।

[ইংরেজিতে কমান্ড ও ফিল্ডের নির্দেশিকা · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

প্রথম কমান্ড ব্যাচ শুরু করে। সংযোগ বিচ্ছিন্ন হলে দ্বিতীয়টি দিয়ে অবস্থা দেখুন এবং তৃতীয়টি দিয়ে একই ব্যাচের জন্য অপেক্ষা চালিয়ে যান। কাজগুলো নতুন করে শুরু হয় না।

`--brief` প্রাপ্তি নিশ্চিত করার আগে `receipt.json` সংরক্ষণ করে। `verified` কেবল বাধ্যতামূলক পরীক্ষায় উত্তীর্ণ কাজের সংখ্যা দেখায়। উদাহরণে এমন কোনো পরীক্ষা নেই। ব্যর্থতার বিবরণ দেখতে `ltr recover demo-3 ID` ব্যবহার করুন।

`ltr gain` মূল আউটপুট ও উত্তরের আনুমানিক পার্থক্য দেখায়। তথ্য অসম্পূর্ণ হলে `complete_subset` কেবল সম্পূর্ণ পরিমাপ করা ব্যাচগুলো গণনা করে। সারণির বারগুলো বাইটের অনুপাত দেখায়। মডেল থেকে রপ্তানি করা হিসাব তুলনা করতে `ltr usage` ব্যবহার করুন।

`source_truncated:true` মানে মূল লগের কিছু অংশ সংরক্ষিত হয়নি। অনুসন্ধানে কিছু না পেলেও ত্রুটির সম্ভাবনা থাকে।

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| কমান্ড | কাজ |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | সাবমিট বা রিজয়েন করে শেষ পর্যন্ত অপেক্ষা ও কালেক্ট করে। সব সফল হলে `0`, ব্যর্থতা/ভুল অনুরোধে `1`, `--timeout` শেষেও কাজ চালু থাকলে বা সুপারভাইজার অযাচাইকৃত হলে `3` রিটার্ন করে। |
| `ltr summary BATCH [--brief \| --results]` | রেজাল্ট কনজিউম না করেই পুরো ব্যাচের সংক্ষিপ্ত স্ন্যাপশট দেখায়। |
| `ltr submit BATCH FILE [--wait]` | ব্যাচ শুরু করে। `--wait` প্রথম রেজাল্ট গ্রুপ পর্যন্ত অপেক্ষা করে। প্রতিটি ID একটি প্ল্যানে বাঁধা থাকে। |
| `ltr wait_any BATCH [ID ...]` | নির্বাচিত যেকোনো টাস্ক (বা ব্যাচের যেকোনো টাস্ক) শেষ হওয়া পর্যন্ত অপেক্ষা করে। |
| `ltr collect BATCH ID [ID ...]` | শেষ হওয়া টাস্ক অ্যাটোমিকভাবে কনফার্ম করে। কেবল প্রথমবারই `new:true` পাওয়া যায়। |
| `ltr cancel BATCH (ID ... \| --all)` | কিউড বা চলমান টাস্ক বাতিলের অনুরোধ পাঠায়। চূড়ান্ত অবস্থা নিশ্চিত করতে অপেক্ষা করুন। |
| `ltr recover BATCH [ID ...]` | কনফার্ম না করেই সম্পূর্ণ অবস্থা ও ইতিহাস দেখায় (শেষ হওয়া টাস্ক আগে থাকে)। |
| `ltr validate PLAN` | পরিকল্পনা ও ইনপুট ফাইল যাচাই করুন (`inputs`) |
| `ltr list --active`, `ltr stats` | সক্রিয় ব্যাচ ও সময় দেখুন |
| `ltr gain --batch BATCH` | টোকেন সাশ্রয়ের হিসাব দেখুন |
| `ltr logs BATCH ID --tail 20` | লগের শেষ অংশ পড়ুন |
| `ltr prune --older-than 30d --dry-run` | মোছার আগে তালিকা দেখুন |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | প্রমাণ যাচাই ও রপ্তানি করুন |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | প্রকল্প হস্তান্তর ও পরিবর্তন যাচাই করুন |
| `ltr cancel BATCH ID --grace 15 --wait` | বাতিলের অনুরোধ করে শেষ হওয়া পর্যন্ত অপেক্ষা করুন * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · ভাগ করা সম্পদের সীমা নির্ধারণ করে (`cpu_slots`, `memory_mb`, `resources`).

- `run` ও `exec` বাদে অন্য কমান্ডে এক্সিট কোড `0` মানে অনুরোধ প্রক্রিয়া হয়েছে—প্রতিটি টাস্কের `state` দেখুন।
- `submit --wait` ও `wait_any` কাছাকাছি ফলাফল একত্র করতে `--merge-ms` (ডিফল্ট `200`) সমর্থন করে; সব অপেক্ষাতেই `--timeout` (সেকেন্ড) দেওয়া যায়।
- ID হতে হবে 1–64 অক্ষরের (`a-z`, `0-9`, `_`, `-`), শুরু ছোট হাতের অক্ষর বা সংখ্যা দিয়ে।

### ঐচ্ছিক স্ট্রাকচার্ড রেজাল্ট (`result`)

কোনো টাস্ক নিজস্ব UTF-8 JSON রিপোর্ট লিখলে `"result": "result.json", "artifacts": {"out/report.json": null}` যোগ করুন:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

কেবল `status` (`"success"`) বাধ্যতামূলক। পথটি `cwd`-এর ভেতরে নতুন, রিলেটিভ এবং লিংকমুক্ত হতে হবে। সর্বোচ্চ 64 KiB, সর্বোচ্চ 128টি সসীম সংখ্যার `metrics` ও 128টি বুলিয়ান `checks` (সব `true`)। ত্রুটি হলে `invalid_result` হয় এবং নির্ভরশীল টাস্ক `blocked` থাকে। `run --results` · `summary --results` · `recover BATCH ID --results`

## নিজের প্ল্যান তৈরি করুন

UTF-8 JSON ফাইল লিখুন বা stdin-এর জন্য `-` দিন। `after` দিয়ে কাজের ক্রম নির্ধারণ করা যায়।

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

- **নির্বাহ (`argv`, `cwd`, `env`):** `argv` সরাসরি অ্যারে হিসেবে এক্সিকিউটেবল চালায় (স্ক্রিপ্টের জন্য ইন্টারপ্রেটার উল্লেখ করুন)। `stdin` বন্ধ থাকে। `env` স্ট্রিং মান নেয়; `TEMP`, `TMP`, `TMPDIR` প্রতিটি টাস্কের জন্য আলাদা `t-ID/tmp`-এ ব্যবস্থাপনা হয় এবং শেষে মুছে ফেলা হয় (`temp_retained:true` অবশিষ্ট ফাইল দেখায়)।
- **ডিপেন্ডেন্সি ও মানব সিদ্ধান্ত:** শুধু `succeeded` হলেই `after`-এর পরবর্তী টাস্ক চলে (নয়তো `blocked`)। `decision_exit` (যেমন `42`) দিলে `needs_input` পাওয়া যায়।
- **ক্ষমতা ও মেমরি:** প্রতি ব্যাচে 1–256 টাস্ক, `parallel` ডিফল্ট 2 (সর্বোচ্চ 32), ব্যাচ মেমরি 4096 MiB (প্রতি টাস্ক ডিফল্ট 2048 MiB পর্যন্ত)। Windows Job Objects পুরো প্রসেস-ট্রির মেমরি সীমাবদ্ধ করে (`memory_limit_hit:true` একটি ডায়াগনস্টিক ইঙ্গিত)।
- **টাইমআউট, আর্টিফ্যাক্ট, লগ ও ডিস্ক:** ডিফল্ট `timeout` 86,400 সেকেন্ড; মূল প্রসেস শেষ বা বাতিল হলে সব চাইল্ড প্রসেস বন্ধ হয়। `artifacts`-এ `cwd`-এর ভেতরের রিলেটিভ পথ দিন (`null` বা লোয়ারকেস SHA-256)। লগ সীমা প্রতি স্ট্রিমে 16 MiB; ডিফল্ট `truncate` শুরু ও শেষ 64 KiB রাখে (`stdout_log`, `stdout_bytes`, `stdout_truncated` সহ), আর `"terminate"` সীমা পেরোলে `log_limit` দিয়ে টাস্ক থামায়। ফ্রি স্পেস `reserve_mb` (ডিফল্ট 256 MiB)-এর নিচে নামলে সংশ্লিষ্ট টাস্ক থেমে যায়।

## রিকভারি ও নিরাপত্তা

সুপারভাইজার Win32 ইভেন্ট পাঠানোর **আগেই** SQLite-এ ফলাফল কমিট করে, আর ক্লায়েন্ট প্রতি ২ সেকেন্ডে লোকালি যাচাই করে। `ltr --home` স্টেট ফোল্ডার দেখায় (`LTR_HOME` দিয়ে বদলানো যায়); লগ থাকে `b-BATCH/t-ID/`-এ।

1. টার্মিনাল বন্ধ হয়ে গেলে `ltr recover BATCH`, এবং কাজ চললে `ltr wait_any BATCH` বা `ltr run BATCH` চালান।
2. সুপারভাইজার ক্র্যাশ করলে Windows সব চাইল্ড প্রসেস বন্ধ করে দেয় এবং অসমাপ্ত টাস্ক `interrupted` হয়। `cleanup_error` বা `owner_unverified` দেখলে পুনরায় চালানোর আগে প্রসেস ও ফলাফল যাচাই করুন।
3. SQLite ডাটাবেস মুছলে ডুপ্লিকেট প্রতিরোধের রেকর্ডও মুছে যায়।

> **নিরাপত্তা সীমা:** টাস্ক আপনার অ্যাকাউন্টের অনুমতি ও এনভায়রনমেন্ট উত্তরাধিকারসূত্রে পায়। Job Objects রিসোর্স ও ক্লিনআপ নিয়ন্ত্রণ করে—এটি অবিশ্বস্ত কোডের জন্য স্যান্ডবক্স নয়। প্ল্যানে পাসওয়ার্ড/কী রাখবেন না এবং লগকে অবিশ্বস্ত ডেটা হিসেবে দেখুন।

## যাচাই, আপডেট বা আনইনস্টল

সক্রিয় ব্যাচ শেষ করে সোর্স ফোল্ডার থেকে নিচের **একটি** কমান্ড চালান (কাস্টম পাথ থাকলে একই `--root` দিন):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

আনইনস্টল করলে ম্যানেজড ফাইল, `PATH` এন্ট্রি ও স্কিল লিংক মুছে যায়, তবে স্টেট ডেটা ও মার্কার অক্ষত থাকে। এরপর টার্মিনাল ও Codex রিস্টার্ট করুন। Windows-এ টেস্ট চালাতে:

```powershell
python -B -m unittest -v test_runner test_install
```

[সমস্যা রিপোর্ট করুন বা ব্যবহারের অভিজ্ঞতা জানান](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
