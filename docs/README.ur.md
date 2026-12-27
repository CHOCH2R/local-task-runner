<div dir="rtl">

# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · **اردو** · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Windows پر طویل کمانڈز کے لیے AI ایجنٹس کے بار بار polling کر کے ٹوکن ضائع کرنے کا سلسلہ بند کریں۔**  
بلڈز، ٹیسٹ سوئٹس یا سیمولیشنز کا پورا بیچ ایک ہی بار چلائیں، جو کام پہلے مکمل ہو فوراً اس پر کارروائی کریں، اور ٹرمینل بند ہونے پر بھی ایک بھی نتیجہ ضائع کیے بغیر واپس جڑ جائیں۔ اسے اکیلے `ltr` CLI یا OpenAI Codex کے اسکل کے طور پر استعمال کریں۔

**[Windows کے لیے ڈاؤن لوڈ کریں · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [ریلیز نوٹس](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [ٹیسٹ اور توثیق](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT لائسنس](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![دونوں کام ایک ساتھ شروع ہوتے ہیں۔ quick تقریباً 1 سیکنڈ میں اور slow 5 سیکنڈ میں مکمل ہوتا ہے۔](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## یہ ٹول کیوں بنایا گیا؟

اگر آپ کسی AI کوڈنگ ایجنٹ کے ذریعے Windows پر بھاری مقامی کام — کمپائلرز، FPGA سنتھیسس، طویل ٹیسٹ یا سیمولیشنز — چلاتے ہیں تو دو مسائل فوراً پریشان کرتے ہیں:

1. **Polling کا غیر ضروری خرچ:** مختصر شیل ٹائم آؤٹس ہر چند سیکنڈ میں کنٹرول ماڈل کو واپس بھیجتے ہیں اور صرف *"کیا مکمل ہوا؟"* پوچھنے کے لیے پورا کانٹیکسٹ بار بار بھیجا جاتا ہے۔
2. **کمزور ٹرمینل اسٹیٹ:** اگر درمیان میں ونڈو بند یا سیشن منقطع ہو جائے تو پتہ نہیں چلتا کیا مکمل ہوا، کون سے پراسیس بیک گراؤنڈ میں رہ گئے، اور دوبارہ چلانا محفوظ ہے یا نہیں۔

`ltr` اسے سادہ مگر مضبوط بنیادوں پر حل کرتا ہے: **ہر بیچ کے لیے ایک ہلکا Python سپروائزر (جو کام ختم ہوتے ہی خود بند ہو جاتا ہے)، پورے پراسیس ٹری کے لیے Windows Job Objects، اور مستقل اسٹیٹ کے لیے SQLite۔** کوئی بیک گراؤنڈ ڈیمن نہیں، کوئی کھلا پورٹ نہیں، کوئی تھرڈ پارٹی پیکج نہیں، ایڈمن حقوق یا API کلید کی ضرورت نہیں۔

> **صاف بات:** اگر آپ صرف ایک پراسیس کا انتظار کرنا چاہتے ہیں تو عام PowerShell بھی یہ کر سکتا ہے — ہمارے [مقامی موازنے](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) میں دونوں نے وہی 14 ٹیسٹ بغیر کسی میٹرڈ ماڈل ریسپانس کے چلائے۔ `ltr` کا اصل فائدہ **ڈیپینڈنسی DAGs، `wait_any`، دوسرے ٹرمینل سے ریکوری، ڈپلیکیٹ سبمشن سے تحفظ اور یقینی پراسیس-ٹری کلین اپ** ہے۔ یہ اسکل ہوسٹ کی اجازت کے مطابق انتظار کو ایک طویل ٹول کال میں رکھتی ہے، تاہم ٹرن ختم ہونے کے بعد کسی غیر فعال Codex تھریڈ کو خودکار طور پر نہیں جگا سکتی۔

## 30 سیکنڈ میں انسٹال کریں

تقاضے: **Windows 10/11 (x64)**، **64-بٹ CPython 3.11+** (`py -3` یا `python.exe`) اور ایک مقامی NTFS فولڈر۔

1. ریلیز ZIP ڈاؤن لوڈ اور ان زپ کریں، پھر اپنے عام یوزر اکاؤنٹ سے **`install.cmd`** پر ڈبل کلک کریں۔
2. ٹرمینل اور Codex کو مکمل طور پر ری اسٹارٹ کریں، پھر نئی PowerShell ونڈو میں تصدیق کریں:
   ```powershell
   ltr --version
   ltr --home
   ```
3. کسی بھی قابلِ اعتماد پروجیکٹ میں Codex کے اندر `$local-task-runner` چلائیں (یا Codex کو اسکل خود منتخب کرنے دیں)۔

Git پسند ہے؟ PowerShell میں ایک ہی کمانڈ:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

موجودہ سورس کوڈ کا انسٹالر صارف کی عالمی Codex ہدایات خودکار طور پر اپ ڈیٹ کرتا ہے۔ [LTR](../README.md#global-codex-instructions)

ڈیفالٹ طور پر یہ `%LOCALAPPDATA%\local-task-runner` میں انسٹال ہوتا ہے، یوزر `PATH` میں `bin` شامل کرتا ہے اور [Codex یوزر اسکل ڈائریکٹری](https://developers.openai.com/codex/skills/) میں NTFS جنکشن بناتا ہے۔ یہ سسٹم `PATH`، ریپوزٹری کی `AGENTS.md` یا `config.toml` کو نہیں چھیڑتا۔ کسی دوسری ڈرائیو (`D:` یا `E:`) کے لیے ان زپ فولڈر سے نیچے دی گئی کمانڈز چلائیں (پروجیکٹس سے باہر `;` یا `%` کے بغیر نیا پرائیویٹ فولڈر چنیں اور آگے وہی `--root` دیں):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5 سیکنڈ میں آزمائیں

[مثال کے پلان](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json) میں `quick` (~1s) اور `slow` (~5s) ایک ساتھ چلتے ہیں۔ `quick` مکمل ہوتے ہی `submit --wait` واپس آ جاتا ہے جبکہ `slow` پس منظر میں جاری رہتا ہے۔ ٹرمینل بند ہو جائے تب بھی `ltr recover demo-1` محفوظ شدہ حالت دکھا دیتا ہے۔

**Codex سے براہِ راست کہیں:**

> `$local-task-runner` کے ذریعے `example.json` کو بیچ `demo-2` کے طور پر چلاؤ۔ ہر نتیجہ آتے ہی جانچو اور تصدیق کرو، اور انتظار کو ٹول کے اندر ہی رکھو۔

**یا PowerShell میں خود چلائیں** (`example.json` کی کاپی انسٹالیشن کے `app/` فولڈر میں بھی موجود ہے):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

اگر دونوں کام پہلے ہی مکمل ہو چکے ہوں تو پہلی بار دونوں ایک ساتھ مل جاتے ہیں۔ وہی ID اور پلان دوبارہ بھیجنے پر `duplicate:true` ملتا ہے؛ نئی رن کے لیے پروجیکٹ کے نام کے ساتھ نئی ID استعمال کریں۔

## کمانڈز کا حوالہ

ٹرمینل میں قابلِ مطالعہ متن اور آؤٹ پٹ ری ڈائریکٹ کرنے پر JSON کی ایک سطر ملتی ہے۔ فارمیٹ `--format text` یا `--format json` سے منتخب کریں۔ خرابیاں `stderr` پر آتی ہیں۔ انسٹال کیے بغیر سورس سے چلانے کے لیے `ltr` کی جگہ `python -B runner.py` لکھیں (ڈیفالٹ اسٹیٹ فولڈر `.ltr`)۔

[کمانڈز اور فیلڈز کی انگریزی رہنمائی · 1.3](../README.md#command-reference)

مکمل بیچ ایک ساتھ چلانے کے لیے `ltr run demo-3 example.json` استعمال کریں: یہ بیچ شروع کرتا ہے، تمام شاخیں مکمل ہونے تک رکتا ہے، نتائج کو ایٹامک طور پر اکٹھا کرتا ہے اور ایک خلاصہ دیتا ہے۔ کنکشن ٹوٹ جائے تو `ltr summary demo-3` دیکھیں اور بغیر پلان فائل `ltr run demo-3` سے دوبارہ جڑیں۔

| کمانڈ | کام |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | سبمٹ یا ری جوائن کریں، مکمل ہونے دیں اور کلیکٹ کریں۔ سب کامیاب ہوں تو `0`، ناکامی/غلطی پر `1`، اور `--timeout` کے بعد کام جاری رہنے یا غیر تصدیق شدہ سپروائزر پر `3`۔ |
| `ltr summary BATCH [--results]` | نتائج استعمال کیے بغیر پورے بیچ کا مختصر خلاصہ (سپروائزر کریش چیک سمیت)۔ |
| `ltr submit BATCH FILE [--wait]` | بیچ شروع کرتا ہے۔ `--wait` پہلے گروپ کے نتائج تک انتظار کرتا ہے۔ ایک ID ایک پلان سے منسلک ہوتی ہے۔ |
| `ltr wait_any BATCH [ID ...]` | منتخب کردہ کسی بھی ٹاسک (یا بیچ کے کسی بھی ٹاسک) کے مکمل ہونے تک رکتا ہے۔ |
| `ltr collect BATCH ID [ID ...]` | مکمل شدہ نتائج کی ایٹامک تصدیق کرتا ہے۔ صرف پہلی تصدیق پر `new:true` ملتا ہے۔ |
| `ltr cancel BATCH (ID ... \| --all)` | قطار میں موجود یا جاری ٹاسکس کو منسوخ کرنے کی درخواست دیتا ہے۔ حتمی حالت کے لیے انتظار کریں۔ |
| `ltr recover BATCH [ID ...]` | تصدیق کیے بغیر مکمل حالت اور تاریخ دکھاتا ہے (مکمل شدہ ٹاسکس پہلے آتے ہیں)۔ |

- `run` کے علاوہ باقی کمانڈز میں ایگزٹ کوڈ `0` کا مطلب درخواست کا پراسیس ہونا ہے — ہر ٹاسک کا `state` لازمی دیکھیں۔
- `submit --wait` اور `wait_any` میں `--merge-ms` (ڈیفالٹ `200`) قریبی نتائج کو اکٹھا کرتا ہے، اور تمام ویٹ کمانڈز `--timeout` (سیکنڈ) قبول کرتی ہیں۔
- IDs: 1 سے 64 حروف (`a-z`، `0-9`، `_`، `-`)، ابتدا چھوٹے حرف یا عدد سے۔

### اختیاری اسٹرکچرڈ نتائج (`result`)

اگر کوئی ٹاسک اپنی UTF-8 JSON رپورٹ لکھتا ہے تو `"result": "result.json"` شامل کریں:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

صرف `status` (`"success"`) لازمی ہے۔ پاتھ `cwd` کے اندر نیا، ریلیٹو اور لنکس کے بغیر ہونا چاہیے۔ حد 64 KiB، زیادہ سے زیادہ 128 محدود عددی `metrics` اور 128 بولین `checks` (سب `true`)۔ غلط رپورٹ پر `invalid_result` ملتا ہے اور منحصر ٹاسکس رک جاتے ہیں۔ محفوظ اسنیپ شاٹ صرف `run --results` یا `summary --results` پر ملتا ہے۔

## اپنا پلان خود لکھیں

UTF-8 JSON فائل محفوظ کریں (یا stdin کے لیے `-` دیں) اور پہلے پیشگی شرائط والے ٹاسکس درج کریں:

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

[مسئلہ رپورٹ کریں یا استعمال شیئر کریں](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)

</div>
