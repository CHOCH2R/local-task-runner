# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · **हिन्दी** · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Windows पर लंबे कमांड्स के लिए AI एजेंट्स द्वारा बार-बार polling करके टोकन बर्बाद करना बंद करें।**  
बिल्ड्स, टेस्ट सूट्स या सिमुलेशन का पूरा बैच एक साथ चलाएँ, जो टास्क पहले पूरा हो उस पर तुरंत काम करें, और टर्मिनल बंद हो जाने पर भी बिना कोई रिज़ल्ट खोए वापस जुड़ जाएँ। इसे अकेले `ltr` CLI के रूप में या OpenAI Codex के स्किल के साथ इस्तेमाल करें।

**[Windows के लिए डाउनलोड करें · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [रिलीज़ नोट्स](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [टेस्ट और सत्यापन](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT लाइसेंस](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![दोनों टास्क एक साथ शुरू होते हैं। quick लगभग 1 सेकंड में और slow 5 सेकंड में पूरा होता है।](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## यह टूल क्यों बनाया गया?

जब आप किसी AI कोडिंग एजेंट से भारी लोकल काम (कंपाइल, FPGA सिंथेसिस, लंबे टेस्ट या सिमुलेशन) करवाते हैं, तो दो दिक्कतें तुरंत सामने आती हैं:

1. **Polling का भारी खर्च:** छोटे शेल टाइमआउट हर कुछ सेकंड में कंट्रोल मॉडल को वापस भेजते हैं, जिससे पूरा कॉन्टेक्स्ट बार-बार सिर्फ *"क्या पूरा हुआ?"* पूछने में खर्च होता है।
2. **कमज़ोर टर्मिनल स्टेट:** बीच में टर्मिनल बंद या सेशन डिस्कनेक्ट हो जाए, तो पता ही नहीं चलता कि क्या पूरा हुआ, कौन-से बैकग्राउंड प्रोसेस बचे हैं और दोबारा चलाना सुरक्षित है या नहीं।

`ltr` इसे सीधे और भरोसेमंद तरीक़े से हल करता है: **हर बैच के लिए एक हल्का Python सुपरवाइज़र (जो काम खत्म होते ही खुद बंद हो जाता है), पूरे प्रोसेस ट्री को कंट्रोल करने के लिए Windows Job Objects, और टिकाऊ स्टेट के लिए SQLite।** कोई बैकग्राउंड डेमन नहीं, कोई खुला पोर्ट नहीं, कोई थर्ड-पार्टी पैकेज नहीं, एडमिन अधिकार नहीं और कोई API की नहीं।

> **सीधी बात:** अगर आपको केवल एक प्रोसेस का इंतज़ार करना है, तो साधारण PowerShell भी यह कर सकता है—हमारे [लोकल तुलना परीक्षण](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) में दोनों ने वही 14 टेस्ट बिना किसी मीटर्ड मॉडल रिस्पॉन्स के पूरे किए। `ltr` की असली ताक़त है **डिपेंडेंसी DAGs, `wait_any`, दूसरे टर्मिनल से रिकवरी, डुप्लिकेट सबमिशन से सुरक्षा और पक्की प्रोसेस-ट्री सफ़ाई**। ध्यान रखें: होस्ट के समर्थन होने पर यह स्किल इंतज़ार को एक लंबे टूल कॉल में रखती है, लेकिन टर्न खत्म होने के बाद यह किसी निष्क्रिय Codex थ्रेड को अपने आप नहीं जगा सकती।

## 30 सेकंड में इंस्टॉल करें

इसके लिए **Windows 10/11 (x64)**, **64-बिट CPython 3.11+** (`py -3` या `python.exe`) और एक लोकल NTFS फ़ोल्डर चाहिए।

1. ZIP डाउनलोड करके अनज़िप करें और अपने सामान्य यूज़र अकाउंट से **`install.cmd`** पर डबल-क्लिक करें।
2. टर्मिनल और Codex को पूरी तरह रीस्टार्ट करें, फिर नई PowerShell विंडो में जांचें:
   ```powershell
   ltr --version
   ltr --home
   ```
3. किसी भी विश्वसनीय प्रोजेक्ट में `$local-task-runner` चलाएँ (या Codex को स्किल खुद चुनने दें)।

Git पसंद है? PowerShell में यह एक कमांड चलाएँ:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

वर्तमान स्रोत कोड का इंस्टॉलर उपयोगकर्ता के वैश्विक Codex निर्देश अपने आप अपडेट करता है। [LTR](../README.md#global-codex-instructions)

डिफ़ॉल्ट रूप से यह `%LOCALAPPDATA%\local-task-runner` में इंस्टॉल होता है, यूज़र `PATH` में `bin` जोड़ता है और [Codex यूज़र स्किल डायरेक्टरी](https://developers.openai.com/codex/skills/) में NTFS जंक्शन बनाता है। यह सिस्टम `PATH`, रिपॉज़िटरी की `AGENTS.md` या `config.toml` को नहीं छूता।

किसी दूसरे ड्राइव (`D:` या `E:`) पर इंस्टॉल करना हो तो अनज़िप किए गए फ़ोल्डर से नीचे दिए कमांड चलाएँ—अपने प्रोजेक्ट्स से बाहर एक नया प्राइवेट फ़ोल्डर चुनें (जिसमें `;` या `%` न हो) और आगे check/upgrade/uninstall के लिए वही `--root` दें:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5 सेकंड में आज़माएँ

[उदाहरण प्लान](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json) में `quick` (~1s) और `slow` (~5s) साथ शुरू होते हैं। `quick` खत्म होते ही `submit --wait` लौट आता है जबकि `slow` बैकग्राउंड में चलता रहता है। टर्मिनल बंद भी हो जाए, तो `ltr recover demo-1` से पूरा स्टेट मिल जाता है।

**Codex से सीधे कहें:**

> `$local-task-runner` से `example.json` को बैच `demo-2` के रूप में चलाओ। हर रिज़ल्ट आते ही उसे जाँचो और कन्फ़र्म करो, और इंतज़ार को टूल के भीतर ही रखो।

**या PowerShell में खुद चलाएँ** (`example.json` की एक कॉपी इंस्टॉलेशन के `app/` फ़ोल्डर में भी मिलती है):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

अगर दोनों टास्क पहले ही पूरे हो चुके हों, तो पहली प्रतीक्षा में दोनों साथ मिल जाते हैं। वही बैच ID और प्लान दोबारा भेजने पर `duplicate:true` मिलता है (वही PIDs)। नए रन के लिए नई ID चुनें और प्रोजेक्ट का नाम प्रीफ़िक्स में लगाएँ।

## कमांड रेफ़रेंस

टर्मिनल में पढ़ने योग्य टेक्स्ट मिलता है और आउटपुट रीडायरेक्ट करने पर एक पंक्ति में JSON मिलता है। प्रारूप `--format text` या `--format json` से चुनें। त्रुटियाँ `stderr` पर आती हैं। सोर्स फ़ोल्डर से बिना इंस्टॉल किए चलाने के लिए `ltr` की जगह `python -B runner.py` लिखें (सोर्स चेकआउट में डिफ़ॉल्ट स्टेट फ़ोल्डर `.ltr` होता है)।

[कमांड और फ़ील्ड का अंग्रेज़ी संदर्भ · 1.3](../README.md#command-reference)

सीधे पूरे बैच के लिए `ltr run demo-3 example.json` चलाएँ: यह बैच शुरू करता है, सभी ब्रांच पूरे होने का इंतज़ार करता है, रिज़ल्ट्स को एटॉमिक रूप से कलेक्ट करता है और एक सारांश देता है। कनेक्शन टूटने पर `ltr summary demo-3` से स्थिति देखें और बिना फ़ाइल दिए `ltr run demo-3` से उसी बैच से दोबारा जुड़ें। हर बैच के लिए एक ही कंज्यूमर रखें।

| कमांड | काम |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | सबमिट या रीजॉइन करें, पूरा होने दें और कलेक्ट करें। सब सफल होने पर `0`, किसी टर्मिनल विफलता/त्रुटि पर `1`, और `--timeout` के बाद काम जारी रहने या असत्यापित सुपरवाइज़र पर `3` देता है। |
| `ltr summary BATCH [--results]` | बिना कलेक्ट किए पूरे बैच का संक्षिप्त स्नैपशॉट दिखाता है (सुपरवाइज़र क्रैश जाँच सहित)। |
| `ltr submit BATCH FILE [--wait]` | बैच शुरू करता है। `--wait` पहले रिज़ल्ट ग्रुप तक रुकता है। एक ID एक ही प्लान से बंधी होती है। |
| `ltr wait_any BATCH [ID ...]` | चुने गए किसी भी टास्क (या पूरे बैच में किसी भी टास्क) के पूरा होने तक रुकता है। |
| `ltr collect BATCH ID [ID ...]` | पूरे हो चुके टास्क को एटॉमिक रूप से कन्फ़र्म करता है। पहली बार ही `new:true` मिलता है। |
| `ltr cancel BATCH (ID ... \| --all)` | कतारबद्ध या चल रहे टास्क को रोकने का अनुरोध करता है। अंतिम स्थिति की पुष्टि के लिए आगे प्रतीक्षा करें। |
| `ltr recover BATCH [ID ...]` | बिना कन्फ़र्म किए पूरी स्थिति और इतिहास दिखाता है। पूरे हो चुके टास्क पहले दिखते हैं। |

- `run` के अलावा सभी कमांड्स में एग्ज़िट कोड `0` का मतलब है कि अनुरोध प्रोसेस हो गया—हर टास्क का `state` ज़रूर जांचें।
- `submit --wait` और `wait_any` में पास-पास पूरे हुए टास्क को जोड़ने के लिए `--merge-ms` (डिफ़ॉल्ट `200`) है। सभी वेट कमांड `--timeout` (सेकंड में) स्वीकार करते हैं (`timed_out:true` सिर्फ़ क्लाइंट की प्रतीक्षा रोकता है)।
- `collect` होने तक रिज़ल्ट दोबारा मिल सकते हैं। `drained:true` का मतलब है कि कोई सक्रिय काम या अनकलेक्टेड रिज़ल्ट नहीं बचा।
- बैच और टास्क IDs: 1–64 अक्षर (`a-z`, `0-9`, `_`, `-`), शुरुआत छोटे अक्षर या अंक से।

### वैकल्पिक स्ट्रक्चर्ड रिज़ल्ट (`result`)

अगर कोई टास्क अपनी UTF-8 JSON रिपोर्ट लिखता है, तो `"result": "result.json"` जोड़ें। `"artifacts": {"out/report.json": null}` वाले टास्क के लिए उदाहरण:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

केवल `status` (`"success"`) आवश्यक है। पथ `cwd` के भीतर नया, रिलेटिव और बिना लिंक का होना चाहिए (पुरानी फ़ाइल मौजूद हो तो टास्क शुरू नहीं होगा)। सीमा 64 KiB, अधिकतम 128 सीमित संख्यात्मक `metrics` और 128 बूलियन `checks` (सभी `true`)। गलत या अघोषित फ़ील्ड होने पर `invalid_result` मिलता है और निर्भर टास्क रुक जाते हैं। सहेजा गया स्नैपशॉट केवल `run --results` या `summary --results` पर ही वापस मिलता है।

## अपना प्लान लिखें

UTF-8 JSON फ़ाइल बनाएँ (या stdin के लिए `-` दें) और पहले पूर्व-आवश्यक टास्क लिखें:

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

- **निष्पादन (`argv`, `cwd`, `env`):** `argv` सीधे एक्ज़ीक्यूटेबल को एरे के रूप में चलाता है (स्क्रिप्ट्स के लिए इंटरप्रेटर स्पष्ट लिखें)। `stdin` बंद रहता है। `env` स्ट्रिंग मान लेता है; `TEMP`, `TMP`, `TMPDIR` हर टास्क के लिए अलग `t-ID/tmp` पर सेट होकर बाद में साफ़ कर दिए जाते हैं (`temp_retained:true` बची फ़ाइलों का संकेत देता है)।
- **डिपेंडेंसी और मानव निर्णय:** केवल `succeeded` से ही आगे के `after` टास्क चलते हैं (अन्यथा `blocked`)। `decision_exit` (जैसे `42`) से `needs_input` मिलता है; निर्णय के बाद स्वीकृत चरण नई बैच ID में चलाएँ।
- **क्षमता और मेमोरी:** प्रति बैच 1–256 टास्क, डिफ़ॉल्ट `parallel` 2 (अधिकतम 32), डिफ़ॉल्ट बैच मेमोरी 4096 MiB (प्रति टास्क डिफ़ॉल्ट 2048 MiB तक)। Windows Job Objects पूरे प्रोसेस ट्री की मेमोरी सीमित करते हैं; `memory_limit_hit:true` एक डायग्नोस्टिक संकेत है।
- **टाइमआउट और सफ़ाई:** डिफ़ॉल्ट `timeout` 86,400 सेकंड। रूट प्रोसेस बंद होने, टाइमआउट या कैंसल होने पर Windows सभी चाइल्ड प्रोसेस समाप्त कर देता है।
- **आर्टिफ़ैक्ट्स और लॉग्स:** `artifacts` में `cwd` के भीतर रिलेटिव पथ दें (`null` गैर-खाली फ़ाइल के लिए, या लोअरकेस SHA-256)। लॉग सीमा डिफ़ॉल्ट 16 MiB प्रति स्ट्रीम है; `log_overflow: "truncate"` शुरुआत और अंतिम 64 KiB रखकर पाइप खाली करता रहता है (`stdout_log`, `stdout_bytes`, `stdout_truncated` और `stderr_*` के साथ), जबकि `"terminate"` सीमा पार होने पर `log_limit` के साथ टास्क रोक देता है।
- **डिस्क सुरक्षा:** हर सेकंड के लगभग फ्री स्पेस जांचा जाता है; `reserve_mb` (डिफ़ॉल्ट 256 MiB) से कम होने पर प्रभावित टास्क रुक जाते हैं।

## क्रैश रिकवरी और सुरक्षा

हर बैच का सुपरवाइज़र Win32 इवेंट भेजने से **पहले** SQLite में स्टेट कमिट करता है, और क्लाइंट हर 2 सेकंड में लोकल जाँच भी करता है। `ltr --home` स्टेट फ़ोल्डर दिखाता है (`LTR_HOME` से बदला जा सकता है); लॉग्स `b-BATCH/t-ID/` में मिलते हैं।

1. टर्मिनल बंद हो गया? `ltr recover BATCH` चलाएँ, और काम जारी हो तो `ltr wait_any BATCH` या `ltr run BATCH` से जुड़ें।
2. सुपरवाइज़र बंद होने पर Windows सारे चाइल्ड प्रोसेस हटा देता है और अधूरे टास्क `interrupted` हो जाते हैं। `cleanup_error` या `owner_unverified` दिखने पर दोबारा चलाने से पहले प्रोसेस और आउटपुट की जांच करें।
3. `received` पहली रीड और `consumed` `collect` की पुष्टि दिखाता है। स्टेट डेटाबेस हटाने पर डुप्लिकेट सुरक्षा भी हट जाती है।

> **सुरक्षा सीमा:** टास्क आपके यूज़र अकाउंट के अधिकार और एनवायरनमेंट के साथ चलते हैं। Job Objects संसाधन और प्रोसेस सफ़ाई संभालते हैं, लेकिन वे अविश्वसनीय कोड के लिए सुरक्षा सैंडबॉक्स नहीं हैं। प्लान में पासवर्ड/की न रखें और लॉग्स को अविश्वसनीय डेटा मानें।

## जाँच, अपडेट और अनइंस्टॉल

पहले सक्रिय बैच पूरे या कैंसल करें, फिर सोर्स फ़ोल्डर से इनमें से **एक** कमांड चलाएँ (कस्टम पथ होने पर वही `--root` जोड़ें):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

अनइंस्टॉल करने से मैनेज्ड फ़ाइलें, `PATH` एंट्री और स्किल लिंक हट जाते हैं, जबकि स्टेट डेटा और मार्कर सुरक्षित रहते हैं। इसके बाद टर्मिनल और Codex रीस्टार्ट करें। Windows पर टेस्ट चलाने के लिए:

```powershell
python -B -m unittest -v test_runner test_install
```

[समस्या रिपोर्ट करें या उपयोग साझा करें](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
