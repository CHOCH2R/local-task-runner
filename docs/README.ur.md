<div dir="rtl">

# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · **اردو** · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Windows پر مقامی کام چلانا اور رابطہ بحال کرنا**

LTR بلڈ، ٹیسٹ، ڈیٹا پروسیسنگ اور سیمولیشن کا انتظام کرتا ہے۔ آزاد کام متوازی چلتے ہیں۔ اگلے مرحلے کا آغاز مطلوبہ جانچ کامیاب ہونے پر ہوتا ہے۔ CLI اور Codex اسکل ایک ہی مقامی ریکارڈ استعمال کرتے ہیں۔

**[Windows کے لیے ڈاؤن لوڈ کریں · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [ریلیز نوٹس](https://github.com/CHOCH2R/ltr/releases/latest) · [ٹیسٹ اور توثیق](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT لائسنس](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![دونوں کام ایک ساتھ شروع ہوتے ہیں۔ quick تقریباً 1 سیکنڈ میں اور slow 5 سیکنڈ میں مکمل ہوتا ہے۔](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## عمل درآمد اور رابطے کی بحالی

نگران عمل SQLite میں حالت محفوظ کر کے منتظر کلائنٹ کو اطلاع دیتا ہے۔ ٹول کی کال جاری ہو تو ماڈل کو بار بار حالت دریافت کرنے کی ضرورت نہیں پڑتی۔ LTR ختم شدہ Codex گفتگو دوبارہ شروع نہیں کر سکتا۔

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## تنصیب

تقاضے: **Windows 10/11 (x64)**، **64-بٹ CPython 3.11+** (`py -3` یا `python.exe`) اور ایک مقامی NTFS فولڈر۔

1. ZIP کھولیں اور PowerShell میں `.\install.cmd` چلائیں۔
2. ٹرمینل اور Codex کو مکمل طور پر ری اسٹارٹ کریں، پھر نئی PowerShell ونڈو میں تصدیق کریں:
   ```powershell
   ltr --version
   ltr --home
   ```
3. کسی بھی قابلِ اعتماد پروجیکٹ میں Codex کے اندر `$local-task-runner` چلائیں (یا Codex کو اسکل خود منتخب کرنے دیں)۔

Git پسند ہے؟ PowerShell میں ایک ہی کمانڈ:

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

سورس سے پہلی تنصیب میں Codex منتخب ہوتا ہے۔ دوسرا میزبان منتخب کرنے کے لیے استعمال کریں [`.\install.cmd --host`](../README.md#global-codex-instructions)

ڈیفالٹ طور پر یہ `%LOCALAPPDATA%\local-task-runner` میں انسٹال ہوتا ہے، یوزر `PATH` میں `bin` شامل کرتا ہے اور [Codex یوزر اسکل ڈائریکٹری](https://developers.openai.com/codex/skills/) میں NTFS جنکشن بناتا ہے۔ یہ سسٹم `PATH`، ریپوزٹری کی `AGENTS.md` یا `config.toml` کو نہیں چھیڑتا۔ کسی دوسری ڈرائیو (`D:` یا `E:`) کے لیے ان زپ فولڈر سے نیچے دی گئی کمانڈز چلائیں (پروجیکٹس سے باہر `;` یا `%` کے بغیر نیا پرائیویٹ فولڈر چنیں اور آگے وہی `--root` دیں):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## دو کام متوازی چلانا

**مختصر رہنما** · [v1.4.2](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

درمیانی نتائج صرف مستقل سیشن میں حاصل کریں۔ اگر یقین نہ ہو تو `ltr run demo-1 example.json --brief` کو مکمل ہونے تک چلنے دیں۔

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` ہر سطر میں ایک JSON ارے پڑھتا ہے۔ ڈائریکٹری بدلنے پر `--expect-plan PLAN_ID` استعمال کرنے سے پہلے `ltr summary BATCH --brief` سے پروجیکٹ کی تصدیق کریں۔

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Codex سے براہِ راست کہیں:**

> `$local-task-runner` کے ذریعے `example.json` کو بیچ `demo-2` کے طور پر چلاؤ۔ ہر نتیجہ آتے ہی جانچو اور تصدیق کرو، اور انتظار کو ٹول کے اندر ہی رکھو۔

**یا PowerShell میں خود چلائیں** (`example.json` کی کاپی انسٹالیشن کے `app/` فولڈر میں بھی موجود ہے):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

اگر دونوں کام پہلے ہی مکمل ہو چکے ہوں تو پہلی بار دونوں ایک ساتھ مل جاتے ہیں۔ وہی ID اور پلان دوبارہ بھیجنے پر `duplicate:true` ملتا ہے؛ نئی رن کے لیے پروجیکٹ کے نام کے ساتھ نئی ID استعمال کریں۔

## کمانڈز کا حوالہ

ٹرمینل میں قابلِ مطالعہ متن اور آؤٹ پٹ ری ڈائریکٹ کرنے پر JSON کی ایک سطر ملتی ہے۔ فارمیٹ `--format text` یا `--format json` سے منتخب کریں۔ خرابیاں `stderr` پر آتی ہیں۔ انسٹال کیے بغیر سورس سے چلانے کے لیے `ltr` کی جگہ `python -I -S -B -X utf8 runner.py` لکھیں (ڈیفالٹ اسٹیٹ فولڈر `.ltr`)۔

[کمانڈز اور فیلڈز کی انگریزی رہنمائی · 1.4.2](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

پہلی کمانڈ بیچ شروع کرتی ہے۔ رابطہ منقطع ہو جائے تو دوسری کمانڈ سے حالت دیکھیں اور تیسری سے اسی بیچ کا انتظار جاری رکھیں۔ کام دوبارہ شروع نہیں ہوتے۔

`--brief` وصولی کی تصدیق سے پہلے `receipt.json` محفوظ کرتا ہے۔ `verified` میں صرف وہ کام شمار ہوتے ہیں جو لازمی جانچ میں کامیاب رہے۔ اس مثال میں کوئی لازمی جانچ نہیں ہے۔ ناکامی کی تفصیل کے لیے `ltr recover demo-3 ID` استعمال کریں۔

`ltr gain` اصل آؤٹ پٹ اور جوابات کے فرق کا تخمینہ دیتا ہے۔ نامکمل پیمائش کی صورت میں `complete_subset` میں صرف مکمل پیمائش والے بیچ شامل ہوتے ہیں۔ جدول کی پٹیاں بائٹس کا تناسب دکھاتی ہیں۔ ماڈل کے برآمد شدہ اعداد کا موازنہ `ltr usage` سے کریں۔

`source_truncated:true` کا مطلب ہے کہ اصل لاگ کا کچھ حصہ محفوظ نہیں ہوا۔ تلاش کا خالی نتیجہ خرابی کے امکان کو ختم نہیں کرتا۔

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| کمانڈ | کام |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | سبمٹ یا ری جوائن کریں، مکمل ہونے دیں اور کلیکٹ کریں۔ سب کامیاب ہوں تو `0`، ناکامی/غلطی پر `1`، اور `--timeout` کے بعد کام جاری رہنے یا غیر تصدیق شدہ سپروائزر پر `3`۔ |
| `ltr summary BATCH [--brief \| --results]` | نتائج استعمال کیے بغیر پورے بیچ کا مختصر خلاصہ (سپروائزر کریش چیک سمیت)۔ |
| `ltr submit BATCH FILE [--wait]` | بیچ شروع کرتا ہے۔ `--wait` پہلے گروپ کے نتائج تک انتظار کرتا ہے۔ ایک ID ایک پلان سے منسلک ہوتی ہے۔ |
| `ltr wait_any BATCH [ID ...]` | منتخب کردہ کسی بھی ٹاسک (یا بیچ کے کسی بھی ٹاسک) کے مکمل ہونے تک رکتا ہے۔ |
| `ltr collect BATCH ID [ID ...]` | مکمل شدہ نتائج کی ایٹامک تصدیق کرتا ہے۔ صرف پہلی تصدیق پر `new:true` ملتا ہے۔ |
| `ltr cancel BATCH (ID ... \| --all)` | قطار میں موجود یا جاری ٹاسکس کو منسوخ کرنے کی درخواست دیتا ہے۔ حتمی حالت کے لیے انتظار کریں۔ |
| `ltr recover BATCH [ID ...]` | تصدیق کیے بغیر مکمل حالت اور تاریخ دکھاتا ہے (مکمل شدہ ٹاسکس پہلے آتے ہیں)۔ |
| `ltr validate PLAN` | منصوبہ اور ان پٹ فائلیں جانچیں (`inputs`) |
| `ltr list --active`, `ltr stats` | فعال بیچ اور وقت دیکھیں |
| `ltr gain --batch BATCH` | ٹوکن کی بچت کا تخمینہ دیکھیں |
| `ltr logs BATCH ID --tail 20` | لاگ کی آخری سطریں پڑھیں |
| `ltr prune --older-than 30d --dry-run` | حذف کرنے سے پہلے فہرست دیکھیں |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | شواہد جانچیں اور برآمد کریں |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | منصوبہ منتقل کریں اور تبدیلیاں جانچیں |
| `ltr cancel BATCH ID --grace 15 --wait` | منسوخی کی درخواست کریں اور اختتام کا انتظار کریں * |

\* v1.4.2 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · مشترکہ وسائل کی حد طے کرتا ہے (`cpu_slots`, `memory_mb`, `resources`).

- `run` اور `exec` کے علاوہ باقی کمانڈز میں ایگزٹ کوڈ `0` کا مطلب درخواست کا پراسیس ہونا ہے — ہر ٹاسک کا `state` لازمی دیکھیں۔
- `submit --wait` اور `wait_any` میں `--merge-ms` (ڈیفالٹ `200`) قریبی نتائج کو اکٹھا کرتا ہے، اور تمام ویٹ کمانڈز `--timeout` (سیکنڈ) قبول کرتی ہیں۔
- IDs: 1 سے 64 حروف (`a-z`، `0-9`، `_`، `-`)، ابتدا چھوٹے حرف یا عدد سے۔

### اختیاری اسٹرکچرڈ نتائج (`result`)

اگر کوئی ٹاسک اپنی UTF-8 JSON رپورٹ لکھتا ہے تو `"result": "result.json", "artifacts": {"out/report.json": null}` شامل کریں:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

صرف `status` (`"success"`) لازمی ہے۔ پاتھ `cwd` کے اندر نیا، ریلیٹو اور لنکس کے بغیر ہونا چاہیے۔ حد 64 KiB، زیادہ سے زیادہ 128 محدود عددی `metrics` اور 128 بولین `checks` (سب `true`)۔ غلط رپورٹ پر `invalid_result` ملتا ہے اور منحصر ٹاسکس رک جاتے ہیں۔ `run --results` · `summary --results` · `recover BATCH ID --results`

## اپنا پلان خود لکھیں

JSON فائل UTF-8 میں محفوظ کریں یا stdin کے لیے `-` استعمال کریں۔ کام کی ترتیب `after` سے طے ہوتی ہے۔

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

- **عملدرآمد (`argv`, `cwd`, `env`):** `argv` براہِ راست ایگزیکیوٹیبل کو ایرے کے طور پر چلاتا ہے (اسکرپٹس کے لیے انٹرپریٹر لکھیں)۔ `stdin` بند رہتا ہے۔ `env` سٹرنگ ویلیوز لیتا ہے؛ `TEMP`، `TMP` اور `TMPDIR` ہر ٹاسک کے لیے الگ `t-ID/tmp` پر سیٹ ہو کر بعد میں صاف ہو جاتے ہیں (`temp_retained:true` باقی فائلوں کی نشاندہی کرتا ہے)۔
- **ڈیپینڈنسیز اور انسانی فیصلہ:** صرف `succeeded` سے اگلے `after` ٹاسکس چلتے ہیں (ورنہ `blocked`)۔ غیر صفر `decision_exit` (مثلاً `42`) سے `needs_input` ملتا ہے۔
- **گنجائش، میموری، ٹائم آؤٹ اور لاگز:** فی بیچ 1–256 ٹاسکس، `parallel` ڈیفالٹ 2 (زیادہ سے زیادہ 32)، بیچ میموری 4096 MiB (فی ٹاسک ڈیفالٹ 2048 MiB تک)۔ Windows Job Objects پورے پراسیس ٹری کی میموری محدود کرتے ہیں (`memory_limit_hit:true` تشخیصی اشارہ ہے)۔ ڈیفالٹ `timeout` 86,400 سیکنڈ ہے۔ `artifacts` میں `cwd` کے اندر ریلیٹو پاتھ دیں (`null` یا لوئر کیس SHA-256)۔ لاگ کی حد 16 MiB فی اسٹریم ہے؛ ڈیفالٹ `truncate` آغاز اور آخری 64 KiB محفوظ رکھتا ہے (`stdout_log`، `stdout_bytes`، `stdout_truncated` اور `stderr_*` کے ساتھ)، جبکہ `"terminate"` حد عبور ہونے پر `log_limit` کے ساتھ ٹاسک روک دیتا ہے۔ خالی جگہ `reserve_mb` (ڈیفالٹ 256 MiB) سے کم ہونے پر متاثرہ ٹاسکس رک جاتے ہیں۔

## ریکوری اور سیکیورٹی حدود

سپروائزر Win32 ایونٹ بھیجنے سے **پہلے** SQLite میں اسٹیٹ محفوظ کرتا ہے اور کلائنٹ ہر 2 سیکنڈ میں مقامی چیک بھی کرتا ہے۔ `ltr --home` اسٹیٹ فولڈر دکھاتا ہے (`LTR_HOME` سے بدلا جا سکتا ہے)؛ لاگز `b-BATCH/t-ID/` میں ہوتے ہیں۔

1. ٹرمینل بند ہو گیا؟ `ltr recover BATCH` چلائیں، اور کام جاری ہو تو `ltr wait_any BATCH` یا `ltr run BATCH` سے جڑ جائیں۔
2. سپروائزر بند ہونے پر Windows تمام ذیلی پراسیس ختم کر دیتا ہے اور نامکمل ٹاسکس `interrupted` ہو جاتے ہیں۔ `cleanup_error` یا `owner_unverified` کی صورت میں دوبارہ چلانے سے پہلے پراسیس اور آؤٹ پٹس چیک کریں۔
3. SQLite ڈیٹا بیس حذف کرنے سے ڈپلیکیٹ تحفظ بھی ختم ہو جاتا ہے۔

> **سیکیورٹی حدود:** ٹاسکس آپ کے اکاؤنٹ کے حقوق اور ماحول وراثت میں لیتے ہیں۔ Job Objects وسائل اور کلین اپ سنبھالتے ہیں، غیر محفوظ کوڈ کے لیے سینڈ باکس نہیں۔ پلان میں خفیہ کلیدیں نہ رکھیں اور لاگز کو غیر معتبر ڈیٹا سمجھیں۔

## جانچ، اپ ڈیٹ اور ان انسٹال

فعال بیچز مکمل کر کے سورس فولڈر سے ان میں سے **ایک** کمانڈ چلائیں (کسٹم پاتھ ہو تو وہی `--root` شامل کریں):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

ان انسٹال کرنے سے مینجڈ فائلیں، `PATH` انٹری اور اسکل لنک ہٹ جاتے ہیں، جبکہ اسٹیٹ ڈیٹا محفوظ رہتا ہے۔ اس کے بعد ٹرمینل اور Codex دوبارہ کھولیں۔ Windows پر ٹیسٹ چلانے کے لیے:

```powershell
python -B -m unittest -v test_runner test_install
```

[مسئلہ رپورٹ کریں یا استعمال شیئر کریں](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)

</div>
