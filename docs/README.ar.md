<div dir="rtl">

# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · **العربية** · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**أوقف استنزاف التوكنز بسبب استعلام وكلاء الذكاء الاصطناعي المتكرر عن أوامر Windows الطويلة.**  
أطلق دفعة كاملة من عمليات البناء أو الاختبارات أو المحاكاة دفعة واحدة، وتعامل مع أول مهمة تنتهي فورًا، وأغلق الطرفية متى شئت دون فقدان أي نتيجة. يعمل الأداة كواجهة سطر أوامر مستقلة `ltr` أو كمهارة (Skill) جاهزة لـ OpenAI Codex.

**[تنزيل لنظام Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [ملاحظات الإصدار](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [نتائج الاختبارات والتحقق](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [رخصة MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![تبدأ المهمتان معًا؛ تنتهي quick بعد ثانية تقريبًا وتواصل slow حتى خمس ثوانٍ.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## لماذا بُنيت هذه الأداة؟

إذا كنت تشغّل أحمال عمل محلية بطيئة على Windows — مثل المصرّفات، وتوليف FPGA، ومصفوفات الاختبارات، أو المحاكاة — عبر وكيل برمجة ذكي، فستواجه مشكلتين مزعجتين بسرعة:

1. **ضريبة الاستعلام المتكرر (Polling):** انتهاء مهلة الطرفية القصيرة يعيد التحكم إلى النموذج كل بضع ثوانٍ، فيُعاد إرسال السياق كاملًا لمجرد السؤال: *"هل انتهى؟"*
2. **هشاشة حالة الطرفية:** إذا أغلقت النافذة أو انقطعت الجلسة في منتصف التشغيل، فلن تعرف ما الذي اكتمل، ولا ما العمليات اليتيمة التي بقيت تعمل في الخلفية، ولا إن كانت إعادة المحاولة آمنة.

يعالج `ltr` ذلك بأساسيات بسيطة وصلبة: **مشرف Python خفيف لكل دفعة (يخرج تلقائيًا عند الانتهاء)، وWindows Job Objects لاحتواء شجرة العمليات بالكامل، وSQLite لحفظ الحالة بشكل دائم.** بلا خادم خلفي دائم، وبلا منافذ مفتوحة، وبلا حزم خارجية، وبلا صلاحيات مسؤول، وبلا مفاتيح API.

> **بكل صراحة:** إذا أردت انتظار عملية واحدة فقط، فـ PowerShell العادي يستطيع فعل ذلك أيضًا — في [مقارنتنا المحلية](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)، شغّل كلاهما نفس الـ 14 اختبارًا مع صفر استجابات محتسبة للنموذج أثناء الانتظار. القيمة الحقيقية لـ `ltr` تظهر في **مخططات الاعتماديات (DAGs)، و`wait_any`، والاستعادة من طرفية أخرى، ومنع الإرسال المكرر، وتنظيف شجرة العمليات بالكامل**. كما تحتفظ المهارة بالانتظار داخل استدعاء أداة واحد طويل عندما يدعم العميل ذلك، لكنها لا تستطيع إيقاظ محادثة Codex خاملة بعد انتهاء الدور.

## التثبيت في 30 ثانية

يتطلب **Windows 10/11 (64-bit)** و**CPython 3.11+ بمعمارية 64-bit** (`py -3` أو `python.exe`) ومجلد NTFS محليًا.

1. نزّل ملف ZIP وفك ضغطه، ثم انقر نقرًا مزدوجًا على **`install.cmd`** بحسابك العادي.
2. أعد تشغيل الطرفية وCodex بالكامل، ثم تحقق في نافذة PowerShell جديدة:
   ```powershell
   ltr --version
   ltr --home
   ```
3. داخل أي مشروع موثوق، استدعِ `$local-task-runner` في Codex (أو دع Codex يختار المهارة تلقائيًا).

تفضّل Git؟ أمر واحد في PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

يحدّث مثبّت المصدر الحالي تعليمات Codex العامة للمستخدم تلقائيًا. [LTR](../README.md#global-codex-instructions)

افتراضيًا يُثبّت في `%LOCALAPPDATA%\local-task-runner`، ويضيف `bin` إلى متغير `PATH` الخاص بـ **المستخدم فقط**، وينشئ وصلة NTFS في [مجلد مهارات مستخدم Codex](https://developers.openai.com/codex/skills/). لا يلمس `PATH` للنظام ولا ملف `AGENTS.md` للمستودع ولا `config.toml`.

لاختيار قرص آخر (مثل `D:` أو `E:`)، نفّذ الأمرين التاليين **بدلًا من التثبيت الافتراضي** من داخل المجلد المفكوك — اختر مجلدًا خاصًا جديدًا خارج مستودعاتك (دون `;` أو `%`) واستخدم نفس `--root` لاحقًا:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## تجربة سريعة خلال 5 ثوانٍ

في [المثال المرفق](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)، تبدأ `quick` (~1ث) و`slow` (~5ث) معًا. يعود `submit --wait` بمجرد انتهاء `quick` بينما تواصل `slow` العمل. حتى لو أغلقت النافذة، يستعيد `ltr recover demo-1` الحالة المحفوظة.

**اطلب من Codex مباشرة:**

> استخدم `$local-task-runner` لتشغيل `example.json` كدفعة `demo-2`. افحص كل نتيجة وأكّد استلامها فور وصولها، وأبقِ الانتظار داخل الأداة.

**أو جرّبه يدويًا في PowerShell** (توجد نسخة من `example.json` أيضًا في مجلد `app/`):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

إذا انتهت المهمتان قبل الفحص، تُعاد النتيجتان معًا. إعادة إرسال نفس المعرّف ونفس الخطة عملية آمنة ومكررة (`duplicate:true` بنفس أرقام PID)؛ لإعادة تشغيل مقصودة اختر معرّف دفعة جديدًا مسبوقًا باسم مشروعك.

## مرجع الأوامر

تعرض الأوامر نصًا في الطرفية وسطر JSON واحدًا عند إعادة توجيه المخرجات. اختر التنسيق باستخدام `--format text` أو `--format json`، وتُرسل أخطاء الطلب إلى `stderr`. عند التشغيل من الشيفرة المصدرية دون تثبيت، استبدل `ltr` بـ `python -B runner.py` (مجلد الحالة الافتراضي يكون `.ltr`).

[دليل الأوامر والحقول بالإنجليزية · 1.3](../README.md#command-reference)

لأبسط سير عمل متكامل: `ltr run demo-3 example.json` يرسل الدفعة وينتظر جميع الفروع ويؤكد النتائج ذريًا ويطبع ملخص واحدًا. إذا فُقدت الجلسة، راجع `ltr summary demo-3` ثم أعد الانضمام عبر `ltr run demo-3` دون ملف خطة (لا يبدأ عملًا جديدًا أبدًا). استخدم مستهلكًا واحدًا لكل دفعة.

| الأمر | الوظيفة |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | إرسال أو إعادة انضمام وانتظار وتأكيد. يعيد `0` عند نجاح الكل، و`1` عند فشل نهائي أو خطأ طلب، و`3` إذا بقي عمل نشط بعد `--timeout` أو تعذّر التحقق من المشرف. |
| `ltr summary BATCH [--results]` | لقطة مختصرة للدفعة دون استهلاك النتائج (مع كشف توقف المشرف). |
| `ltr submit BATCH FILE [--wait]` | إطلاق دفعة. `--wait` ينتظر أول مجموعة نتائج. يرتبط المعرّف بخطة واحدة. |
| `ltr wait_any BATCH [ID ...]` | الانتظار حتى انتهاء أي مهمة محددة (أو أي مهمة في الدفعة). |
| `ltr collect BATCH ID [ID ...]` | تأكيد النتائج المكتملة ذريًا. أول تأكيد فقط يحصل على `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | طلب إلغاء المهام المنتظرة أو الجارية. انتظر بعدها لتأكيد الحالة النهائية. |
| `ltr recover BATCH [ID ...]` | عرض الحالة الكاملة والتاريخ دون استهلاك. تظهر المهام المنتهية أولًا. |

- في جميع الأوامر عدا `run`، يعني رمز الخروج `0` أن الطلب عولج — تحقق دائمًا من حقل `state` لكل مهمة.
- يدعم `submit --wait` و`wait_any` خيار `--merge-ms` (الافتراضي `200`) لدمج الإكمالات المتقاربة، وتقبل جميع أوامر الانتظار `--timeout` بالثواني (`timed_out:true` يوقف انتظار العميل فقط).
- المعرّفات من 1 إلى 64 حرفًا (`a-z`، `0-9`، `_`، `-`) تبدأ بحرف صغير أو رقم.

### النتائج المهيكلة الاختيارية (`result`)

إذا كانت المهمة تكتب تقرير JSON بصيغة UTF-8، أضف `"result": "result.json"` للتحقق منه وحفظ لقطة منه عند الاكتمال:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

فقط `status` (`"success"`) مطلوب. يجب أن يكون المسار نسبيًا وفريدًا وداخل `cwd` وبلا روابط وألا يكون موجودًا قبل الإطلاق. الحد الأقصى 64 KiB، حتى 128 قياسًا رقميًا منتهيًا في `metrics` و128 فحصًا منطقيًا في `checks` (جميعها `true`). أي خطأ ينتج `invalid_result` ويوقف التوابع. تُعاد اللقطة المحفوظة فقط عند تمرير `--results` إلى `run` أو `summary`.

## كتابة خطتك الخاصة

احفظ ملف JSON بترميز UTF-8 (أو مرّر `-` لـ stdin)، واذكر المهام المسبقة أولًا:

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

[الإبلاغ عن مشكلة أو مشاركة حالة استخدام](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)

</div>
