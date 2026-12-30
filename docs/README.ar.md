<div dir="rtl">

# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · **العربية** · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**تنفيذ المهام المحلية على Windows واستئناف المتابعة بعد انقطاع الاتصال**

ينظّم LTR عمليات البناء والاختبار ومعالجة البيانات والمحاكاة. تعمل المهام المستقلة بالتوازي وتنتظر المراحل اللاحقة اجتياز الفحوص المطلوبة. تستخدم واجهة الأوامر ومهارة Codex السجل المحلي نفسه.

**[تنزيل لنظام Windows · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [ملاحظات الإصدار](https://github.com/CHOCH2R/ltr/releases/latest) · [نتائج الاختبارات والتحقق](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [رخصة MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![تبدأ المهمتان معًا؛ تنتهي quick بعد ثانية تقريبًا وتواصل slow حتى خمس ثوانٍ.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## التنفيذ واستئناف المتابعة

يحفظ المشرف الحالة في SQLite ثم يُخطر العميل المنتظر. ما دام استدعاء الأداة مفتوحًا، يمكن للنموذج تجنّب الاستعلام المتكرر عن الحالة. لا يستطيع LTR إعادة تنشيط محادثة Codex انتهت بالفعل.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## التثبيت

يتطلب **Windows 10/11 (64-bit)** و**CPython 3.11+ بمعمارية 64-bit** (`py -3` أو `python.exe`) ومجلد NTFS محليًا.

1. فك ضغط الملف ثم شغّل `.\install.cmd` في PowerShell.
2. أعد تشغيل الطرفية وCodex بالكامل، ثم تحقق في نافذة PowerShell جديدة:
   ```powershell
   ltr --version
   ltr --home
   ```
3. داخل أي مشروع موثوق، استدعِ `$local-task-runner` في Codex (أو دع Codex يختار المهارة تلقائيًا).

تفضّل Git؟ أمر واحد في PowerShell:

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

عند التثبيت الأول من المصدر يكون Codex هو الخيار الافتراضي. لتحديد بيئة أخرى استخدم [`.\install.cmd --host`](../README.md#global-codex-instructions)

افتراضيًا يُثبّت في `%LOCALAPPDATA%\local-task-runner`، ويضيف `bin` إلى متغير `PATH` الخاص بـ **المستخدم فقط**، وينشئ وصلة NTFS في [مجلد مهارات مستخدم Codex](https://developers.openai.com/codex/skills/). لا يلمس `PATH` للنظام ولا ملف `AGENTS.md` للمستودع ولا `config.toml`.

لاختيار قرص آخر (مثل `D:` أو `E:`)، نفّذ الأمرين التاليين **بدلًا من التثبيت الافتراضي** من داخل المجلد المفكوك — اختر مجلدًا خاصًا جديدًا خارج مستودعاتك (دون `;` أو `%`) واستخدم نفس `--root` لاحقًا:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## تنفيذ مهمتين بالتوازي

**دليل مختصر** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

استخدم النتائج المرحلية في جلسة مستمرة فقط. عند الشك اترك `ltr run demo-1 example.json --brief` يعمل حتى النهاية.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

يقرأ `ltr query` مصفوفة JSON واحدة في كل سطر. عند تغيير المجلد، راجع `ltr summary BATCH --brief` وتحقق من المشروع قبل استخدام `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**اطلب من Codex مباشرة:**

> استخدم `$local-task-runner` لتشغيل `example.json` كدفعة `demo-2`. افحص كل نتيجة وأكّد استلامها فور وصولها، وأبقِ الانتظار داخل الأداة.

**أو جرّبه يدويًا في PowerShell** (توجد نسخة من `example.json` أيضًا في مجلد `app/`):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

إذا انتهت المهمتان قبل الفحص، تُعاد النتيجتان معًا. إعادة إرسال نفس المعرّف ونفس الخطة عملية آمنة ومكررة (`duplicate:true` بنفس أرقام PID)؛ لإعادة تشغيل مقصودة اختر معرّف دفعة جديدًا مسبوقًا باسم مشروعك.

## مرجع الأوامر

تعرض الأوامر نصًا في الطرفية وسطر JSON واحدًا عند إعادة توجيه المخرجات. اختر التنسيق باستخدام `--format text` أو `--format json`، وتُرسل أخطاء الطلب إلى `stderr`. عند التشغيل من الشيفرة المصدرية دون تثبيت، استبدل `ltr` بـ `python -I -S -B -X utf8 runner.py` (مجلد الحالة الافتراضي يكون `.ltr`).

[دليل الأوامر والحقول بالإنجليزية · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

يبدأ الأمر الأول الدفعة. بعد انقطاع الاتصال، يعرض الأمر الثاني حالتها ويستأنف الثالث انتظار الدفعة نفسها دون إعادة تشغيل المهام.

يحفظ `--brief` ملف `receipt.json` قبل تأكيد الاستلام. يحصي `verified` المهام التي اجتازت الفحوص الإلزامية فقط. لا يفرض هذا المثال أي فحص إلزامي. استخدم `ltr recover demo-3 ID` لمعرفة تفاصيل الإخفاق.

يقدّر `ltr gain` الفرق بين المخرجات والردود. عند نقص البيانات، يقتصر `complete_subset` على الدفعات التي اكتمل قياسها. تبيّن الأشرطة في الجداول نسب البايتات. يقارن `ltr usage` عدادات النموذج المصدّرة.

تعني `source_truncated:true` أن جزءًا من السجل الأصلي لم يُحفظ. لا تكفي نتيجة البحث الفارغة لاستبعاد الخطأ.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| الأمر | الوظيفة |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | إرسال أو إعادة انضمام وانتظار وتأكيد. يعيد `0` عند نجاح الكل، و`1` عند فشل نهائي أو خطأ طلب، و`3` إذا بقي عمل نشط بعد `--timeout` أو تعذّر التحقق من المشرف. |
| `ltr summary BATCH [--brief \| --results]` | لقطة مختصرة للدفعة دون استهلاك النتائج (مع كشف توقف المشرف). |
| `ltr submit BATCH FILE [--wait]` | إطلاق دفعة. `--wait` ينتظر أول مجموعة نتائج. يرتبط المعرّف بخطة واحدة. |
| `ltr wait_any BATCH [ID ...]` | الانتظار حتى انتهاء أي مهمة محددة (أو أي مهمة في الدفعة). |
| `ltr collect BATCH ID [ID ...]` | تأكيد النتائج المكتملة ذريًا. أول تأكيد فقط يحصل على `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | طلب إلغاء المهام المنتظرة أو الجارية. انتظر بعدها لتأكيد الحالة النهائية. |
| `ltr recover BATCH [ID ...]` | عرض الحالة الكاملة والتاريخ دون استهلاك. تظهر المهام المنتهية أولًا. |
| `ltr validate PLAN` | تحقق من الخطة وملفات الإدخال (`inputs`) |
| `ltr list --active`, `ltr stats` | اعرض الدفعات النشطة وأوقات التنفيذ |
| `ltr gain --batch BATCH` | قدّر التوفير في الرموز |
| `ltr logs BATCH ID --tail 20` | اقرأ نهاية السجل |
| `ltr prune --older-than 30d --dry-run` | عاين الملفات قبل حذفها |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | تحقق من الأدلة وصدّرها |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | سلّم المشروع وقارن التغييرات |
| `ltr cancel BATCH ID --grace 15 --wait` | اطلب الإلغاء وانتظر انتهاء المهمة * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · يحدد الموارد المشتركة (`cpu_slots`, `memory_mb`, `resources`).

- في جميع الأوامر عدا `run` و`exec`، يعني رمز الخروج `0` أن الطلب عولج — تحقق دائمًا من حقل `state` لكل مهمة.
- يدعم `submit --wait` و`wait_any` خيار `--merge-ms` (الافتراضي `200`) لدمج الإكمالات المتقاربة، وتقبل جميع أوامر الانتظار `--timeout` بالثواني (`timed_out:true` يوقف انتظار العميل فقط).
- المعرّفات من 1 إلى 64 حرفًا (`a-z`، `0-9`، `_`، `-`) تبدأ بحرف صغير أو رقم.

### النتائج المهيكلة الاختيارية (`result`)

إذا كانت المهمة تكتب تقرير JSON بصيغة UTF-8، أضف `"result": "result.json", "artifacts": {"out/report.json": null}` للتحقق منه وحفظ لقطة منه عند الاكتمال:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

فقط `status` (`"success"`) مطلوب. يجب أن يكون المسار نسبيًا وفريدًا وداخل `cwd` وبلا روابط وألا يكون موجودًا قبل الإطلاق. الحد الأقصى 64 KiB، حتى 128 قياسًا رقميًا منتهيًا في `metrics` و128 فحصًا منطقيًا في `checks` (جميعها `true`). أي خطأ ينتج `invalid_result` ويوقف التوابع. `run --results` · `summary --results` · `recover BATCH ID --results`

## كتابة خطتك الخاصة

احفظ ملف JSON بترميز UTF-8 أو استخدم `-` للإدخال القياسي. يحدد `after` ترتيب التنفيذ.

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

- **التنفيذ (`argv`, `cwd`, `env`):** يشغّل `argv` الملف التنفيذي مباشرة كمصفوفة دون shell. `stdin` مغلق. يقبل `env` قيمًا نصية، وتُدار `TEMP` و`TMP` و`TMPDIR` لكل مهمة داخل `t-ID/tmp` وتُحذف عند الانتهاء (`temp_retained:true` ينبّه لما تبقّى).
- **الاعتماديات وبوابات القرار:** فقط `succeeded` يسمح بتشغيل المهام التابعة في `after` (وإلا تصبح `blocked`). تحديد `decision_exit` غير صفري (مثل `42`) يعيد `needs_input`.
- **السعة والذاكرة:** 1–256 مهمة لكل دفعة، `parallel` افتراضيًا 2 (بحد أقصى 32)، وميزانية الذاكرة 4096 MiB افتراضيًا (حتى 2048 MiB للمهمة). تحدّ Windows Job Objects من الذاكرة المخصصة لشجرة العمليات، ويظهر `memory_limit_hit:true` كإشارة تشخيصية.
- **المهل وتنظيف الشجرة:** `timeout` الافتراضي 86,400 ثانية؛ عند خروج العملية الجذرية أو الإلغاء أو انتهاء المهلة يُنهي Windows جميع العمليات الفرعية.
- **المخرجات والسجلات والقرص:** مسارات `artifacts` نسبية داخل `cwd` (`null` لملف غير فارغ، أو SHA-256 بأحرف صغيرة). السجلات بحد 16 MiB لكل قناة؛ الوضع الافتراضي `truncate` يحفظ البداية وآخر 64 KiB مع `stdout_log` و`stdout_bytes` و`stdout_truncated` (ومثلها لـ `stderr`)، بينما `"terminate"` يوقف المهمة بـ `log_limit`. يُفحص القرص كل ثانية تقريبًا وتتوقف المهام عند الهبوط تحت `reserve_mb` (256 MiB افتراضيًا).

## الاستعادة بعد الانقطاع ونموذج الأمان

يكتب المشرف الحالة في SQLite **قبل** إطلاق حدث Win32، كما يتحقق العميل محليًا كل ثانيتين. يعرض `ltr --home` مجلد الحالة (ويمكن تغييره بـ `LTR_HOME`)، وتُحفظ السجلات داخل `b-BATCH/t-ID/`.

1. أُغلقت الطرفية؟ نفّذ `ltr recover BATCH` ثم `ltr wait_any BATCH` أو `ltr run BATCH`.
2. توقف المشرف فجأة؟ يُنهي Windows شجرة العمليات وتتحول المهام غير المكتملة إلى `interrupted`. عند `cleanup_error` أو `owner_unverified` افحص العمليات والآثار الجانبية قبل إعادة التشغيل.
3. حذف قاعدة SQLite يزيل الحماية ضد التكرار.

> **حدود الأمان:** ترث المهام صلاحيات حسابك وبيئتك. Job Objects تضبط الموارد ودورة الحياة فقط وليست صندوق رمل لعزل الشيفرات الخبيثة. لا تضع بيانات سرية في الخطط، وعامل السجلات كبيانات غير موثوقة.

## التحقق والتحديث وإزالة التثبيت

أنهِ الدفعات النشطة أولًا، ثم نفّذ **أحد** الأوامر التالية من مجلد المصدر (أضف نفس `--root` إن خصّصته):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

إزالة التثبيت تحذف الملفات المُدارة و`PATH` ووصلة المهارة مع الإبقاء على بيانات الحالة. أعد تشغيل الطرفية وCodex بعدها. ولتشغيل اختبارات العمليات الحقيقية على Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

[الإبلاغ عن مشكلة أو مشاركة حالة استخدام](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)

</div>
