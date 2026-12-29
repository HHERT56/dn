# dn-cli

أداة سطر أوامر (`dn`) موحّدة على Linux (Ubuntu / Debian / Kali) لإدارة التحميلات مع عزل الجلسات، الفحص التلقائي، حفظ الأجزاء المحمّلة عند الإلغاء، واستئناف الفيديوهات بنفس الدقة المختارة سابقاً.

## المزايا
- **دمج الصورة والصوت معاً للفيديوهات:** عند اختيار دقة أو رقم صيغة (ID)، يتم دمجها تلقائياً مع أفضل صوت (`+ba`) وإخراج ملف `mp4`.
- **حفظ الدقة عند استئناف الفيديو:** عند إلغاء تحميل فيديو وإعادة تشغيله أو استئنافه، لا يسألك عن الدقة مجدداً بل يُكمل على نفس الدقة المحفوظة.
- **حفظ الأجزاء المحمّلة وفحصها لجميع الملفات:** حفظ حالة التحميل المؤقتة عند الإلغاء (`Ctrl+C`) مع `--continue` و`--check-integrity=true` لفحص الجزء المحمّل واستكمال الناقص فقط (في الفيديو، الملفات المباشرة، التورنت، المجلدات، و`git`).
- **Spotify مباشر وملفات مواقع وبحث ذكي (3.4.0):** `dn spotify "<رابط>"` ينزّل الصوت مباشرة من Spotify عبر zotify/librespot بحسابك (بدون يوتيوب)، `dn config site` يحفظ كوكيز وجودة ومجلداً لكل موقع، و`dn-cn` يبحث بمرادفات AniList عند فشل البحث الحرفي.
- **بروكسي تلقائي وجلسات موثقة:** `dn "<رابط>"` و`dn --fresh "<رابط>"` والجلسات التفاعلية لمواقع PornHub/ThisVid (والمواقع المماثلة) تفحص الوصول المباشر، وإذا كان محجوباً يجلب قوائم بروكسي عامة، يتحقق من HTTP ثم من استخراج `yt-dlp --simulate`، يخزّن البروكسي الناجح مؤقتاً، ثم يبدأ التنزيل مباشرة دون أسئلة.
- **تثبيت مرن في `install.sh`:** لا يتوقف التثبيت بسبب أخطاء مفاتيح GPG في مستودعات `apt` الخارجية، مع دعم تنزيل `yt-dlp` عبر `curl` أو `wget`.
- **تحديث تلقائي لـ `dn list`:** حذف الجلسة تلقائياً فور اكتمال التحميل.
- **تحميل فيديو مفرد وصوت وملفات متنوعة:** أوامر جديدة `dn video` لفيديو واحد من أي موقع يدعمه yt-dlp، و`dn audio` لاستخراج الصوت MP3، و`dn file` لتحميل روابط بأي نوع ملف مع الاستئناف.
- **أمر واحد فقط (`dn`):** كل المزايا أوامر فرعية تحت `dn` (`dn video`، `dn audio`، `dn file`، `dn site`، `dn drm`، `dn udemy`، `dn cn`، `dn sr`، `dn update`، ...). المكوّنات الداخلية (`dn-proxy`، `dn-drm`، `dn-udemy`، `dn-sr`، `dn-cn`، `dn-coure`) تُثبَّت في `/usr/local/share/dn-cli/bin/` ولا تظهر كأوامر منفصلة في PATH.
- **اكتشاف تلقائي لأي موقع + بحث Cinemana بالاسم:** `dn "<رابط>"` يكتشف نوع الرابط وحده (فيديو من أي موقع يدعمه yt-dlp بما فيها Pornhub/ThisVid/TikTok/Instagram، أو Cinemana، أو ملف مباشر، أو موقع غير معروف عبر yt-dlp ثم التحميل المباشر كبديل)، و`dn "<اسم أنمي>"` يبحث في Cinemana بالاسم مباشرة.
- **دعم Widevine DRM عبر `dn drm`:** المحرّك الداخلي `dn-drm` يعمل مع `yt-dlp` (تنزيل الصيغ المشفّرة عبر `--allow-unplayable-formats`، استخراج PSSH/KID من MP4/MPD/HLS، الحصول على المفاتيح عبر `pywidevine` بـ CDM ‏`.wvd`، ثم فك التشفير بـ `ffmpeg` أو `mp4decrypt` والدمج النهائي).

## التثبيت
```bash
unzip -o dn-cli-repo-v3.zip
cd dn-cli
chmod +x install.sh bin/dn
./install.sh
```
- **المتطلبات:** Linux (Ubuntu/Debian/Kali) أو WSL على Windows، و`bash` و`sudo`، و`python3` (3.10+) مع `python3-venv`، و`git`، و`ffmpeg`، و`aria2`/`curl`/`wget`، و`ca-certificates`. المثبّت ينصّب الناقص عبر `apt` تلقائياً.
- **الإنترنت والحسابات:** اتصال إنترنت عادي؛ تنزيل Spotify المباشر يحتاج حساب Spotify خاص بك ومتصفحاً لإكمال OAuth أول مرة؛ المواقع المحجوبة مثل PornHub/ThisVid يجلب لها `dn` بروكسياً تلقائياً ويتحقق من الجلسة (أو استخدم بروكسيك عبر `dn config site set <domain> proxy ...`)؛ المحتوى الخاص يحتاج كوكيز المتصفح.
- **بدون تثبيت نظامي:** من داخل مجلد المستودع يعمل `bin/dn` مباشرة بعد تثبيت الاعتماديات؛ `./install.sh` يثبّت الأمر `dn` في `/usr/local/bin` والمكوّنات في `/usr/local/share/dn-cli/` وبيئات Python في `~/.local/share/dn-cli/`.

## اختيار ملفات المجلد
يمكنك اختيار نطاق واستثناء ملفات محددة بسهولة:
- `1-6 !4` أو `1-6 -4` (من 1 إلى 6 باستثناء 4)
- `1-6 !2-3` (من 1 إلى 6 باستثناء 2 و 3)
- `all !4,5` (الكل باستثناء 4 و 5)
- `!4` أو `-4` (الكل باستثناء 4)

## تحميل فيديو مفرد وصوت وملفات متنوعة (3.1.0)
لم يعد الأمر محصوراً بتحميل الدورات الكاملة؛ يمكنك الآن تحميل فيديو واحد أو استخراج صوته أو تنزيل أي نوع ملفات:

```bash
# فيديو واحد من أي موقع يدعمه yt-dlp (رابط مباشر، منصات فيديو، ...)
dn video "https://example.com/watch/123"
dn video "https://example.com/watch/123" -f "bv*[height<=1080]+ba/b"   # صيغة محددة
dn video "https://example.com/watch/123" 720                            # اختصار الدقة

# الصوت فقط (MP3) من فيديو مفرد
dn audio "https://example.com/watch/123"

# تحميل ملفات بأي نوع (مستندات PDF، صور، أرشيفات، صوت، بيانات...)
dn file "https://example.com/report.pdf" "https://example.com/archive.zip"
dn file "https://example.com/file.bin" -o ~/Downloads/files
```

- **`dn video`**: يمرّر الرابط إلى `yt-dlp` مع `--no-playlist` (فيديو واحد فقط) ويحفظ الجلسة للاستكمال. في الطرفية التفاعلية يعرض قائمة الدقات كما في `dn`، ويمكن تمرير الصيغة كوسيط ثانٍ أو عبر `-f/--format` أو رقم دقة مثل `720`.
- **`dn audio`**: يستخرج الصوت بصيغة MP3 بجودة عالية (`-x --audio-format mp3 --audio-quality 0`) مع حفظ البيانات الوصفية.
- **`dn file`**: يحمّل رابطاً أو أكثر بأي امتداد (وليس فيديو فقط) عبر `aria2c` مع `--continue` و`--check-integrity`، ويتحول تلقائياً إلى `curl` ثم `wget` عند غياب `aria2c`. الخيار `-o/--out` يحدد مجلد الإخراج (الافتراضي `~/Downloads`). يقبل عدة روابط في أمر واحد ويعيد رمز خروج غير صفري عند فشل أي ملف.

> **ملاحظة:** تعمل هذه الأوامر مع المحتوى المسموح بتحميله (روابط مباشرة، مواد مرخّصة، ملفات تملكها). لا تتضمن أي تجاوز للحماية أو DRM.

## تحميل ذكي وأتمتة دفعات (3.2.0)
أضيفت أوامر جديدة توسّع `dn` مع الحفاظ على كل المزايا السابقة، دون حذف أي أمر أو خيار:

```bash
# تحميل فوري بدون أسئلة مع اكتشاف تلقائي للنوع (ملف/فيديو/صوت/موقع/git/تورنت)
dn get "https://example.com/report.pdf" -o ~/Downloads/reports --json
dn get "https://www.youtube.com/watch?v=..." --dry-run
dn get "https://www.youtube.com/watch?v=..." --mode video --format 720 --subs --sub-langs en

# دفعات ضخمة من الروابط أو من ملف (سطر لكل رابط، مع دعم تعليقات # وتعطيل التكرار)
dn batch "https://example.com/a.zip" "https://example.com/b.zip" -o ~/Downloads/queue
printf 'https://example.com/a.txt\tfile\n# comment\n' > urls.tsv
dn batch -i urls.tsv -o ~/Downloads/queue --seen ~/.config/aria2/seen.txt --report report.json --json
dn batch -i urls.tsv --fail-fast --dry-run

# عرض معلومات الرابط دون تحميل (yt-dlp للميديا، HEAD/Range للملفات)
dn info "https://example.com/file.bin"
dn info "https://www.youtube.com/watch?v=..." --json

# إعدادات دائمة في ~/.config/aria2/dn.conf
dn config show
dn config set out_dir ~/Videos
dn config set retries 5
dn config set connections 16
dn config set cookies_file ~/cookies.txt
dn config get out_dir
dn config unset proxy
dn config path

# فحص الجاهزية: الأدوات، الإعدادات، صلاحيات مجلد الإخراج، والإنترنت
dn doctor
dn doctor --no-network --json
```

### خيارات جديدة مشتركة
- `--dry-run/-n`: يخطط العملية ويعرض الوضع المحسوم دون تحميل.
- `--json/-j`: إخراج JSON نظيف على stdout (السجلات تذهب إلى stderr) في `get` و`batch` و`info` و`config` و`doctor`، ومعظم أوضاع `video`/`audio` المتقدمة.
- `--retries N` و`--proxy URL` و`--cookies FILE` و`--cookies-from-browser B`: تحكم موحد بكل الطلبات.
- `--seen FILE`: ملف روابط منجزة (سطر لكل رابط) لتخطي المكرر تلقائياً وتسجيل الناجح فقط.
- `--download-archive FILE` و`--playlist/--no-playlist` و`--subs/--no-subs` و`--sub-langs`: تمرير متقدم إلى yt-dlp.
- مواضع الإعدادات: متغيرات البيئة (`DN_OUT_DIR`, `DN_RETRIES`, `DN_CONNECTIONS`, `DN_FORMAT`, `DN_PROXY`, ...) تتجاوز قيم الملف، والملف يتجاوز الافتراضيات.
- رموز الخروج: `0` نجاح، `1` فشل جزئي أو فشل عنصر، `2` خطأ استخدام/إعداد، `130` إيقاف مؤقت.
- بعد سحب هذه النسخة شغّل `./install.sh` مرة واحدة لتحديث `/usr/local/bin/dn` وإزالة النسخ القديمة المنفصلة.

## سجل التعديلات (Repair log — 3.1.0)

### إصلاحات
- **`dn` — جلسات فارغة عالقة:** عند فشل تحميل مجلد/موقع قبل حفظ أي ملف (مثل رابط مجلد بلا ملفات قابلة للتحميل)، كانت الأداة تُنشئ جلسة لا تحتوي إلا على `meta` وتبقى في `dn list` للأبد. أصبحت الآن تُنظّف أي جلسة بلا بيانات محفوظة لكل الأنواع (`folder`، `site`، `git`، `torrent`، `direct`...)، وليس `udemy`/`yt` فقط، مع إزالة `latest_session` المرتبط.
- **`dn` — الحفاظ على رمز الخروج:** أوامر `site` و`video` و`audio` و`file` صارت تُعيد رمز خروج `dn` الفعلي بدل إرجاع `0` دائماً.
- **`dn cn` (المكوّن الداخلي `dn-cn`) — `--search --json`:** كان الأمر يطبع نتائج البحث بصيغة JSON ثم يُخرج `choose a result with --pick N` ويعيد الرمز `2` (خطأ استخدام) خلافاً للتوثيق. الآن `--search` بدون `--pick` يُنهي بنجاح (`0`) بعد طباعة النتائج، بينما يبقى التنبيه والرمز `2` عند تمرير اسم فقط في وضع غير تفاعلي.
- **`dn file` — الفشل الجزئي:** يعيد الرمز `1` إذا فشل أي ملف من الروابط المتعددة، ويستأنف/يتخطى الملفات الموجودة.

### إضافات
- `dn video <url> [format]` — فيديو مفرد من أي موقع يدعمه yt-dlp.
- `dn audio <url>` — استخراج MP3 من فيديو مفرد.
- `dn file <url>... [-o DIR]` — تحميل ملفات بأي نوع، متعدد الروابط، مع استئناف.
- تحديث شاشة المساعدة `dn --help` والدليل.

### توحيد الأوامر تحت `dn` (3.1.1)
- **أمر واحد فقط:** `install.sh` يثبّت الآن `dn` وحده في `/usr/local/bin/dn`، والمكوّنات الداخلية (`dn-drm`، `dn-udemy`، `dn-sr`، `dn-cn`، `dn-coure`) في `/usr/local/share/dn-cli/bin/`، ويحذف الأوامر المنفصلة القديمة من `/usr/local/bin` و`~/.local/bin`.
- **اكتشاف المكوّنات الداخلية:** `dn` يبحث عنها في مجلد السكربت ثم `DN_LIBEXEC_DIR` ثم `/usr/local/share/dn-cli/bin` ثم `~/.local/share/dn-cli/bin` ثم `/usr/local/bin` ثم PATH.
- **`dn drm`:** يمرّر أي خيارات (مثل `--inspect`، `--cookies`، `--login`، `--keys-only`) إلى المكوّن الداخلي `dn-drm`، ويدعم `dn drm "<url>" [format]` عبر الجلسة مع تمرير الصيغة.
- **رموز الخروج:** `dn --fresh` و`dn drm` صارا يُعيدان رمز خروج العملية الفعلي.
- **الاختبارات:** 82 اختبار وحدة، منها اختبارات Bash جديدة: `dn --help`، `dn --fresh` لمجلد فارغ، التحميل المباشر الافتراضي، `dn file` متعدد الأنواع، فشل جزئي، `dn video`/`dn audio`، `dn site`، تمرير خيارات `dn drm` وجلسته، واكتشاف المكوّنات من `/usr/share` نسبيًا (libexec)، وتثبيت أمر واحد فقط.
- **توسعة الأتمتة (3.2.0):** اختبارات إضافية لـ `dn get` (نجاح/تخطي/تجربة جافة/فشل/JSON)، `dn batch` (ملف إدخال/تعطيل تكرار/تقرير/فشل جزئي)، `dn info` (ملف HTTP/خطأ/JSON)، `dn config` (حفظ/قراءة/حذف/صلاحيات 0600/تحقق)، `dn doctor --no-network --json`، خيارات الوسائط عبر yt-dlp وهمي، و`dn file -i/-n`.

### الاختبار (3 دورات تشغيل)
- **الدورة 1:** التحقق من إصلاح الجلسة الفارغة + `dn list` + `dn --help` + `dn lang`.
- **الدورة 2:** `dn file` لعدة أنواع ملفات (txt/bin/pdf/mp4) ومقارنة البايتات + إعادة التشغيل للاستئناف.
- **الدورة 3:** `dn video` و`dn audio` عبر خادم HTTP محلي + `dn cn --search --json` + `dn sr --plan-only --json` + 65 اختبار وحدة ناجحة.

## تحميل DRM (Widevine) عبر `dn drm`
`dn` يكتشف تلقائياً روابط YouTube/Udemy المحمية بـ DRM ويشغّل المحرّك الداخلي `dn-drm`، وكل الخيارات متاحة عبر `dn drm`:

```bash
dn drm "https://example.com/watch/123"
dn drm "https://example.com/watch/123" 1080
dn drm --inspect "https://example.com/watch/123"
dn drm "https://example.com/watch/123" --license-url "https://example.com/widevine/license"
```

## تحميل دروس Abwaab عبر `dn drm`
`dn` يكتشف روابط دروس `abwaab.com` تلقائياً ويوجّهها إلى `dn-drm`، الذي يحلّ الدرس عبر بوابة Abwaab، يجلب بيانات VdoCipher (manifest + license) بكوكيز جلستك، ثم ينزّل ويفك تشفير Widevine:

```bash
# 1) سجّل الدخول إلى abwaab.com في Firefox (أو حدّد متصفحاً آخر)
# 2) نزّل الدرس مباشرة (يُكتشف المتصفح والكوكيز تلقائياً)
dn drm "https://abwaab.com/ar-IQ/program/2718/subject/9918/topic/76476/list/lesson/380738"
dn drm --inspect "https://abwaab.com/ar-IQ/.../lesson/380738"
```

- **الكوكيز:** المحرّك الداخلي `dn-drm` يقرأ كوكي `access-token` و`tokens` من ملف كوكيز Netscape (`--cookies`) أو من متصفح (`--cookies-from-browser firefox`، ويكتشف Firefox/Chrome تلقائياً بما فيها Snap). يجدّد `access-token` تلقائياً عبر `security/refresh-token` عند انتهائه.
- **البديل الآلي للدخول:** `dn drm --login --login-email you@example.com --login-password '...'` (يتطلب `pip install playwright && python -m playwright install chromium`؛ يحفظ الكوكيز في `~/.config/aria2/abwaab-cookies.txt`).
- **ملف CDM:** لا بد من ملف `.wvd` واحد داخل `~/.config/aria2/cdm/` لفك تشفير Widevine، كما في متطلبات DRM أدناه.
- يتطلب اشتراكاً فعّالاً في الحساب للدروس المدفوعة (يعيد gateway `is_user_authorized` و`lesson_url`).

### متطلبات DRM
1. **ملف CDM بصيغة `.wvd`:** ضع ملف جهاز Widevine داخل `~/.config/aria2/cdm/` (ملف واحد)، أو حدّد مساره في `~/.config/aria2/drm.json` عبر المفتاح `cdm` أو الخيار `--cdm` أو المتغير `DN_DRM_CDM`.
2. **مصدر الترخيص:** حدّد `license_url` في `drm.json` أو عبر `--license-url`، أو استخدم `--license-command` (التحدي `challenge` يدخل عبر stdin والترخيص يخرج عبر stdout). يمكن إضافة `license_headers` و`license_cookies`، و`services` لتخصيص الإعدادات لكل نطاق (انظر `config/drm.json.example`).
3. **بيئة Python:** يُنشئ `install.sh` البيئة تلقائياً في `~/.local/share/dn-cli/venv` مع `pywidevine`. لتجهيزها/تحديثها يدوياً: `dn update drm`.

### الإعداد
```bash
cp config/drm.json.example ~/.config/aria2/drm.json
chmod 600 ~/.config/aria2/drm.json
# عدّل license_url والـ headers حسب الموقع، وضع ملف .wvd في ~/.config/aria2/cdm/
```

### تحديث المكوّنات
```bash
dn update yt-dlp            # أحدث إصدار مستقر من yt-dlp إلى ~/.local/bin/yt-dlp
dn update yt-dlp nightly    # إصدار nightly من yt-dlp
dn update drm               # تحديث pywidevine في بيئة dn
dn update all               # تحديث yt-dlp ثم pywidevine
```

### خيارات `dn drm` المفيدة (تُمرَّر إلى المحرّك الداخلي `dn-drm`)
- `--key KID:KEY` (قابل للتكرار): مفتاح ثابت لفك التشفير دون ترخيص (مفيد مع `--decrypt-only`).
- `--decrypt-only <ملفات>`: فك تشفير ملفات محمّلة مسبقاً ثم دمجها.
- `--keys-only` و`--keys-out keys.txt`: استخراج المفاتيح وحفظها فقط.
- `--format "<selector>"` و`--cookies` و`--cookies-from-browser`: تمرير خيارات إلى `yt-dlp`.
- `--work-dir <مسار>`: إبقاء الملفات المشفّرة المؤقتة للاستئناف عند الفشل.

## تحميل دورات Udemy المدفوعة عبر `dn udemy`
محرّك مخصص (داخليًا `dn-udemy`) يتعامل مع Udemy عبر واجهة `api-2.0` بجلسة الحساب نفسه: يجلب المنهج كاملاً (أقسام ومحاضرات)، يحلّ روابط الوسائط الموقّعة لكل محاضرة، ينزّل الفيديو (HLS/MP4/DASH) والترجمات والمرفقات والموارد الإضافية والمقالات وبيانات الاختبارات، ويكمل تلقائياً عند الانقطاع. الدورات المدفوعة تعمل بحساب مسجّل/مشترى فيه (أو حساب مسجّل في الدورة) لأن الحماية هنا هي جلسة الحساب؛ وفيديوهات Widevine تُحوَّل إلى المحرّك الداخلي `dn-drm` لفك التشفير بملف CDM خاص بك.

### الاستخدام
```bash
dn udemy "https://www.udemy.com/course/<slug>/"
dn udemy "https://www.udemy.com/course/<slug>/" --list          # عرض الأقسام والمحاضرات فقط
dn udemy -o ~/Downloads "https://www.udemy.com/course/<slug>/" --cookies ~/cookies.txt
dn udemy --cookies-from-browser firefox "https://www.udemy.com/course/<slug>/"
dn udemy ... --start 5 --end 20 --limit 10                      # نطاق محدد
dn udemy ... --no-attachments                                   # تجاهل المرفقات
```
- **الكوكيز (مطلوبة):** صدّرها من متصفح مسجّل فيه الحساب المشتري للدورة. الأداة تصدّرها تلقائياً عند تمرير `--cookies-from-browser` (firefox/chrome/chromium/brave/edge)، أو يمكنك استخدام ملف Netscape عبر `--cookies`.
- **الناتج:** `~/Downloads/<اسم الدورة>/<رقم> - <القسم>/<رقم> - <المحاضرة> [<id>].mp4` مع ملفات `.vtt` للترجمات، مجلد `attachments/`، و`_curriculum.json` للمنهج الكامل.
- **الاستكمال:** ملف `.dn-udemy.archive` داخل مجلد الدورة؛ أعد تشغيل نفس الأمر ليكمل ما تبقّى فقط. `--start/--end/--limit` لتقسيم الدورة.
- **دورات Widevine DRM:** تحتاج ملف CDM بصيغة `.wvd` (في `~/.config/aria2/cdm/` أو عبر `--drm-cdm`) ورابط ترخيص عبر `--drm-license-url` أو داخل `config/drm.json` تحت `services` لنطاق `udemy.com` بمفتاح `license_url`:
```json
{
  "services": {
    "www.udemy.com": { "license_url": "https://www.udemy.com/<مسار-الترخيص>/" }
  }
}
```
- **أخطاء شائعة:** `403` تعني أن الحساب في الكوكيز غير مشترك بالدورة أو أن الجلسة/`cf_clearance` قديمة — أعد التصدير من متصفح مفتوح على الدورة. `Cloudflare blocked` تعني نقص كوكيز `cf_clearance`.
- **مسار `dn` التلقائي:** أمر `dn "<رابط دورة>"` يستخدم المحرّك الداخلي `dn-udemy` أولاً ثم يرجع تلقائياً إلى مسار `yt-dlp` القديم عند الفشل. و`dn udemy "<رابط>"` يشغّل المحرّك الجديد مباشرة ويقبل كل خياراته.
- **المسافات:** يمكن كتابة اسم الدورة أو الـ slug بدون علامات اقتباس: `dn udemy python bootcamp --list` يتحول تلقائياً إلى `python-bootcamp`.

## تحميل الأنمي والمسلسلات من Cinemana عبر `dn cn` (2.1.0)

أمر ينزّل الحلقات من Cinemana (`cinemana.shabakaty.com/video/ar/<id>`) بالبحث عن الاسم أو بالرابط المباشر، مع اختيار تفاعلي للحلقات والجودة، وجلسات محفوظة للاستكمال الآمن.

### الاستخدام
```bash
# البحث بالاسم ثم اختيار النتيجة والحلقات والجودة تفاعلياً
dn cn "Hotaru no Yomeiri"
dn cn "Hotaru no Yomeiri" --pick 1 --quality 1080 --episodes 1-5
dn cn "Hotaru no Yomeiri" --search --json          # عرض نتائج البحث كـ JSON بدون تنزيل

# رابط مباشر أو رقم الفيديو
dn cn "https://cinemana.shabakaty.com/video/ar/3146822?lastEpisodeVideoID=3146825" --list
dn cn "https://cinemana.shabakaty.com/video/ar/3146822" -q 720 -e 1 - 5
dn cn 3146822 --quality 1080 --episodes 1 2 3 -o ~/Downloads/Anime
dn cn 3146822 -q 480 --start 4 --count 6
dn cn 3146822 -q best -e all --subs

# الجلسات والاستكمال
dn cn --sessions
dn cn --resume latest
dn cn --resume cn-3146822-1080p-1a2b3c4d
```
- **البحث بالاسم:** يعرض النتائج (ID، النوع، السنة، التقييم، العنوان العربي/الإنجليزي). في الطرفية التفاعلية تظهر قائمة لاختيار رقم النتيجة، ثم سؤال لعدد الحلقات (`Enter`=الكل، رقم=أول N، أو نطاق مثل `1-5` / `1,3` / `last:2`)، ثم قائمة الجودات. استخدم `--pick N` و`-q` و`-e` أو `--yes` للتشغيل غير التفاعلي. الاسم الرقمي البحت يُعامل كرقم فيديو؛ أضف `--search` للبحث به كاسم.
- **الخيارات:** `--list` لعرض الحلقات والجودات، `-q/--quality` (`best`, `worst`, `1080`, `720`, `480`, `360`, `240`)، `-e/--episodes` (رقم، نطاق `1-5`، `1 2 3`، `all`، `first:N`، `last:N`)، `--start` و`--count`، `--subs` و`--sub-langs`، `--workers`، `--force`، `--fresh`، `--json`.
- **الجلسات:** تُحفظ تلقائياً في `~/.config/dn-cn/sessions` (أو `$DN_CN_SESSIONS_DIR` / `--session-dir`) بصيغة JSON بصلاحيات `0600` وكتابة ذرّية وقفل `flock` يمنع تشغيل جلستين لنفس العمل. إعادة تشغيل الأمر لنفس العمل والجودة والمجلد تستأنف الجلسة تلقائياً؛ `--fresh` يبدأ من جديد. `--sessions` يعرض الجلسات و`--json` يعطيها كـ JSON.
- **إيقاف آمن واستكمال:** `Ctrl+C` (أو `SIGTERM`) يوقف العاملين بهدوء، يغلق الملفات، يبقي أجزاء `.part`، يحفظ الجلسة ويخرج بالرمز `130` دون traceback. `--resume [ID|latest]` يكمل الحلقات الناقصة عبر Range ويعيد التحقق من الحجم النهائي. يستبدل الرابط الموقّع المنتهي تلقائياً عند `401/403/404/410`، ويتعامل مع `Content-Range` غير المتطابق و`416` و`IncompleteRead` والردود HTML/JSON، ويتحقق من المساحة الحرة قبل البدء. ملف نهائي ناقص يُحوَّل إلى `.part` ويُستكمل، والملف المكتمل يُتخطى.
- **رموز الخروج:** `0` نجاح، `1` فشل جزئي/لا نتائج، `2` خطأ استخدام أو قفل جلسة، `130` إيقاف مؤقت (قابل للاستكمال).

## أمر واحد لأي موقع + اكتشاف Cinemana بالاسم (3.3.0)

لم يعد الأمر يحتاج اختيار الموقع يدوياً؛ `dn` يكتشف الوجهة من الرابط أو الاسم:

```bash
# أي رابط: يكتشف الموقع تلقائياً ويحمّل (فيديو/ملف/مجلد/تورنت/git)
dn "https://www.pornhub.com/view_video.php?viewkey=..."   # محتوى مجاني/عام عبر yt-dlp
dn "https://thisvid.com/videos/..."                       # ThisVid عبر مستخرج yt-dlp المدمج
dn "https://www.tiktok.com/@user/video/1234567890"
dn "https://www.instagram.com/reel/XXXXXXXX/"
dn "https://example.com/watch/123"                        # موقع غير معروف: yt-dlp ثم تحميل مباشر
dn "https://example.com/report.pdf"                       # ملف مباشر عبر aria2c/curl/wget

# Cinemana: يكفي الاسم (بدون رابط) — يبحث ثم يعرض النتائج ويحمّل الحلقات
dn "Hotaru no Yomeiri"
dn "Hotaru no Yomeiri" --pick 1 -q 1080 -e 1-5
dn "Hotaru no Yomeiri" --search --json
dn "https://cinemana.shabakaty.com/video/ar/3146822"      # رابط Cinemana يُوجَّه تلقائياً إلى dn-cn
```

- **التوجيه التلقائي:** الروابط المعروفة (`pornhub.com`، `youporn.com`، `redtube.com`، `xnxx.com`، `xvideos.com`، `spankbang.com`، `eporner.com`، `xhamster.com`، `porn.com`، `thisvid.com`، إضافة إلى YouTube/TikTok/Instagram/X/Reddit/... ) تُوجَّه إلى `yt-dlp` (النسخة المثبتة تفهرس 1756 مستخرجاً لمواقع مختلفة)، وروابط Cinemana إلى `dn-cn`، وملفات الامتدادات المباشرة (mp4/mkv/mp3/zip/pdf/...) إلى التحميل المباشر، وأي رابط صفحة غير معروف يُجرَّب بـ `yt-dlp` أولاً ثم يتحول تلقائياً إلى التحميل المباشر عند الفشل.
- **بحث Cinemana بالاسم عبر `dn`:** أي وسيط أول ليس رابطاً (ولا ملفاً موجوداً) يُمرَّر إلى `dn-cn`؛ مثلاً `dn "Hotaru no Yomeiri"` يساوي `dn cn "Hotaru no Yomeiri"` ويقبل كل خيارات `dn-cn` (`--pick`، `-q`، `-e`، `--list`، `--search`، `--json`، `--sessions`، `--resume`). رقم الفيديو وحده يُعامل كذلك (مثال: `dn 3146822`).
- **تحسين البحث:** `dn-cn` يجرّب صيغاً إضافية للاستعلام (إزالة التشكيل، توحيد الألف/الياء/التاء المربوطة، إزالة الرموز) عند عدم وجود نتائج، ثم يرتّب النتائج حسب التطابق الكامل/البداية/التضمين/تداخل الكلمات مع العنوان.
- **أوضاع جديدة في `dn get` و`dn batch`:** `--mode web` (yt-dlp ثم التحميل المباشر) و`--mode cn` (تحميل Cinemana)، والوضع التلقائي `auto` يختار `web`/`cn` حسب الرابط. مثال: `dn batch -i urls.txt --mode web -o ~/Videos` أو `dn get "<رابط Cinemana>" --mode cn -q 720p`.
- **المحتوى المجاني/العام فقط:** هذه المسارات للأفلام والفيديوهات والصفحات العامة المتاحة دون تسجيل أو دفع؛ لا تتضمن أي كسر حماية أو دفع. (أوامر `dn drm` و`dn udemy` السابقة بقيت كما هي دون تغيير.)

## Spotify وملفات المواقع والبحث الذكي (3.4.0)

### دمج `dn get` داخل `dn`
```bash
dn "https://example.com/watch" --mode video -o ~/Videos   # الخيارات بعد الرابط
dn --mode video -o ~/Videos "https://example.com/watch"   # الخيارات قبل الرابط
dn "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT" --audio
```
أي رابط يذهب إلى وضع التحميل الفوري غير التفاعلي: `dn "<url>"` بلا خيارات يمرّ الآن عبر `dn get` (بما فيه جلب البروكسي التلقائي للمواقع المحجوبة)، وأي رابط معه خيارات معروفة يمرّ عبر `dn get` أيضاً. جلسة `dn` التفاعلية تبقى متاحة عبر `dn --fresh`. الخيارات المدعومة للدمج: `--video/--audio/--file/--direct/--site/--git/--torrent/-m/--mode/-f/--format/-o/--out/--audio-format/--playlist/--no-playlist/--subs/--sub-langs/--cookies/--cookies-from-browser/--proxy/--retries/--seen/--download-archive/--dry-run/-n/--json`.

### `dn spotify` — تنزيل مباشر من Spotify (بدون يوتيوب) أو فيديو من YouTube عند الطلب
```bash
dn spotify --install-backend                                                     # تثبيت/تحديث zotify في ~/.local/share/dn-cli/zotify-venv
dn spotify "https://open.spotify.com/track/0JP9xo3adEtGSdUEISiszL"               # صوت مباشر من Spotify (افتراضي)
dn spotify "https://open.spotify.com/album/..." --audio-format m4a -q 320         # AAC/M4A مباشر، جودة 320k
dn spotify "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M" --list     # قائمة عامة بدون تسجيل دخول
dn spotify "https://open.spotify.com/playlist/..." --video -q 1080 -o ~/Videos   # فيديو MP4 عبر YouTube
dn spotify "https://open.spotify.com/playlist/..." --source youtube              # إجبار مسار YouTube القديم
dn spotify "https://open.spotify.com/playlist/..." --source spotify              # إجبار Spotify المباشر (صوت فقط)
dn spotify "Rick Astley - Never Gonna Give You Up" --audio                       # بحث نصي عبر YouTube
dn update spotify                                                                # تحديث zotify
```
- **المسار الافتراضي:** أي رابط `track`/`album`/`playlist` من Spotify يُنزّل **مباشرة من Spotify** عبر `zotify`/`librespot` (مصدر الصوت هو Spotify نفسه، لا YouTube). أول تشغيل مباشر يحتاج تسجيل دخول OAuth: الأداة تلتقط رابط `accounts.spotify.com/authorize` كاملاً، تطبعه في سطر مستقل واضح، وتحاول فتحه في المتصفح تلقائياً عند وجود واجهة رسومية (`xdg-open`). أكمل الموافقة في المتصفح واترك الطرفية تنتظر انتهاء الـ callback؛ لا تضغط `Ctrl+C` قبل ذلك. تُحفظ بيانات الاعتماد في `~/.config/zotify/credentials.json` وتُستخدم تلقائياً لاحقاً. إن انتهت المهلة سيعيد zotify المحاولة برابط جديد.
- **الحساب والبديل التلقائي:** التنزيل المباشر للمسارات الكاملة يتطلب **Spotify Premium**؛ الحسابات المجانية قد تُسجّل الدخول بنجاح ثم يرفض Spotify مفاتيح الصوت (`Audio key error, code: 1`). في الوضع الافتراضي `--source auto` تنتقل الأداة **تلقائياً** إلى مسار YouTube عند فشل Spotify المباشر، فيكتمل التنزيل بدون أي أمر إضافي. استخدم `--source spotify` لمنع البديل، أو `--source youtube` لإجباره من البداية.
- **استكشاف الأخطاء:** إذا ظهر `Audio key error, code: 1` فالحساب غالباً Free أو غير مدعوم للبث الكامل. إذا توقف zotify عند `*.tmp` داخل مجلد الإخراج فالأداة تعزل التنزيل في مجلد مؤقت ثم تنقل الملفات، فلا يتأثر بمجلدات مثل `thunderbird.tmp`. `Login5 ... 111` كان مؤقتاً مع اعتماد محفوظ؛ إعادة التشغيل أو `rm ~/.config/zotify/credentials.json` لإعادة OAuth تحلّه إن تكرر.
- **التثبيت:** `install.sh` يحاول تثبيت zotify تلقائياً؛ إن فشل استخدم `dn spotify --install-backend`. يتطلب Python 3.10+ وgit وffmpeg. `dn doctor` يعرض حالة `spotify_direct`.
- **الصيغ والجودة:** `--audio-format mp3|aac|m4a|ogg|opus|vorbis|copy` (default `mp3`) و`-q auto|320|160|96|lossless`. المجلد عبر `-o DIR`، والملفات تُكتب بنمط `{artist} - {song_name}` تحت المجلد. `--proxy` يُمرَّر عبر `HTTP(S)_PROXY` لمحرك zotify.
- **الفيديو:** `--video` (أو `--source youtube`) يستخدم مطابقة YouTube القديمة لأن Spotify المباشر صوت فقط؛ `--source spotify` مع `--video` يعطي خطأ واضحاً. `--source auto` (الافتراضي) يختار المباشر لروابط Spotify، وYouTube للاستعلامات النصية أو عند طلب `--video`.
- `--list` يقرأ الميتاداتا العامة من embed دون حساب أو تسجيل دخول؛ `--count/-n` يعمل مع مسار YouTube فقط.
- يقبل `spotify:track:<id>` و`open.spotify.com`/`music.spotify.com`؛ `dn "https://open.spotify.com/..."` (بدون خيارات) و`dn get "<url>" --audio` و`dn batch --mode spotify` تستخدم المسار المباشر أيضاً.

### بروكسي PornHub وThisVid التلقائي (وعمودي لكل موقع)
```bash
# يكفي تمرير الرابط: dn يفحص الموقع، يجلب بروكسياً، يفحص الجلسة، ثم ينزّل
dn "https://www.pornhub.com/view_video.php?viewkey=..."
dn "https://thisvid.com/videos/..."

# بروكسي دائم لموقع معيّن (يتجاوز البروكسي التلقائي)
dn config site set pornhub.com proxy http://127.0.0.1:8080
dn config site set thisvid.com proxy http://127.0.0.1:8080

# أو لمرة واحدة عبر أمر get/الخيارات
dn get "https://www.pornhub.com/view_video.php?viewkey=..." --proxy http://127.0.0.1:8080
dn get "https://thisvid.com/videos/..." --proxy socks5://127.0.0.1:1080
```
- **الوضع التلقائي:** عند غياب بروكسي صريح (سطر الأوامر أو `DN_PROXY` أو site profile)، يستدعي `dn` المساعد `dn-proxy` في مساري `dn get`/الرابط المباشر و`dn --fresh`/الجلسة التفاعلية، بما في ذلك عرض قائمة الدقات (`yt-dlp -F`): يفحص الوصول المباشر أولاً، وعند الحجب يجلب قوائم HTTP/SOCKS5 من عدة مصادر، يختار مرشحين، يفحص استجابة HTTP، ثم يتحقق من الجلسة عبر `yt-dlp --simulate --print %(id)s`. البروكسي الناجح يُحفظ مؤقتاً لمدة 15 دقيقة في `~/.config/aria2/proxy_cache.json` ويُعاد فحصه قبل الاستخدام. يمكن تعطيل الميزة بـ `DN_AUTO_PROXY=0`.
- **إعادة المحاولة:** إذا فشل `yt-dlp` أثناء التنزيل على رابط فيديو/صوت عام، يعيد `dn` طلب بروكسي بديل (مع استبعاد السابق) ويجرّب مرتين. المواقع المعروفة المحجوبة تبدأ بالبروكسي التلقائي من أول محاولة.
- البروكسي هنا شرط شبكة/تجاوز حجب DNS أو الموقع، وليس علاقة له بحساب PornHub: إن فشل `getent hosts www.pornhub.com` فلن يحل الحساب أو الكوكيز المشكلة.
- بعد نجاح الوصول قد يطلب yt-dlp طبقة impersonation لبعض المواقع؛ ثبّت `python3 -m pip install --user curl_cffi` وأعد المحاولة. الحساب (إن استخدمته) يُمرَّر عبر `cookies_from_browser auto` أو `cookies_file`.
- ملفات المساعد: `bin/dn-proxy` ويُثبَّت في `/usr/local/share/dn-cli/bin/dn-proxy`؛ متغيرات مفيدة: `DN_AUTO_PROXY=0` للتعطيل، `DN_PROXY_CACHE` لتغيير مسار الكاش، و`DN_PROXY_SOURCES` لتجاوز مصادر القوائم.

### ملفات تعريف لكل موقع + كوكيز المتصفح
```bash
dn config site set youtube.com out_dir ~/Videos
dn config site set youtube.com format "bv*[height<=1080]+ba/b"
dn config site set youtube.com audio_format m4a
dn config site set youtube.com cookies_from_browser auto     # firefox|chrome|chromium|brave|edge|auto
dn config site set youtube.com cookies_file ~/cookies.txt
dn config site set youtube.com proxy http://127.0.0.1:8080
dn config site set youtube.com retries 5
dn config site show youtube.com
dn config site list --json
dn config site unset youtube.com proxy
dn config site path
```
- المفاتيح: `out_dir`, `format`, `audio_format`, `playlist`, `subs`, `cookies_file`, `cookies_from_browser`, `proxy`, `retries`.
- يُخزَّن في `~/.config/aria2/sites.json` بصلاحيات `0600` وكتابة ذرّية، ويُطابق النطاق والنطاقات الفرعية (`sub.youtube.com` يرث `youtube.com`). `auto` في الكوكيز يكتشف أول متصفح متاح له قاعدة كوكيز.
- الأولوية: خيارات سطر الأوامر > ملف الموقع > إعدادات `dn.conf`/البيئة > الافتراضيات (في `get`/`batch`/`video`/`audio`). جلسات `dn "<url>"` تطبق ملف الموقع.
- `dn doctor` يفحص الآن أيضاً المكوّنات (`dn-cn`, `dn-sr`, `dn-udemy`, `dn-drm`, `dn-proxy`), قواعد كوكيز المتصفح، صحة `sites.json`، وجاهزية Spotify/yt-dlp.

### بحث Cinemana الذكي
- `dn "قاتل الشياطين"` و`dn "الهجوم على العمالقة"` يفعّلان البحث الذكي افتراضياً: إن لم تظهر كل الكلمات المهمة في عناوين نتائج Cinemana، يُستعلم AniList GraphQL ويُعاد البحث بالعناوين الروماجي/الإنجليزية/المرادفات (مثل `Kimetsu no Yaiba` و`Shingeki no Kyojin`)، ثم تُدمج النتائج وتُرتّب حسب أفضل تطابق.
- لتعطيله: `--no-smart` أو `--nosmart`. لا يظهر خيار `--smart` في المساعدة لأن الافتراضي مفعّل.

## البحث عن الدورات المجانية عبر `dn sr` (3.0.0)

بعد فك الضغط على Linux شغّل `bash install.sh` مرة واحدة؛ الأمر العام الوحيد هو `dn` وكل مزايا البحث متاحة عبر `dn sr`. من داخل مجلد المشروع يعمل `bin/dn` مباشرة دون تثبيت. على Windows يمكن تشغيل البحث والتنزيل المباشر عبر `python bin/dn-sr` (المكوّن الداخلي). الأداة الرئيسية `dn` والمثبّت يتطلبان بيئة Bash مناسبة.

```bash
dn sr كورس بايثون مجاني --list-only
dn sr python bootcamp --list-only --no-web
dn sr python bootcamp --sites 30 --probe-limit 30 --top-sites 10 --list-only
dn sr "python" --format video --top 5
dn sr "deep learning" --deep --explain --list-only
dn sr "الفيزياء" --source yale --format audio
dn sr "web development" --format zip --auto
dn sr "https://www.udemy.com/course/the-web-developer-bootcamp/" --json
dn sr "python" --format webseed --list-only
dn sr "docker" --source github --list-only
dn sr "python" --tor --tor-port 9050 --list-only
```

### ماذا تحصل عليه؟

- البحث العادي يقرأ فهرس MIT OpenCourseWare وفهرس Open Yale Courses ويطابق العناوين مع قائمة مختارة من مناهج Microsoft ومشاريع تعليمية على GitHub مثل Hugging Face وDataTalksClub وThe Odin Project. كلمات عربية شائعة تتحول إلى مصطلحات إنجليزية للبحث. لغة المحتوى قد تكون الإنجليزية.
- رابط Udemy يُستخدم لاستخراج موضوع البحث فقط. النتائج بدائل مفتوحة وقد يختلف المدرّس والمنهج. لا تُرسل بيانات حساب ولا تتحقق الأداة من سعر صفحة Udemy.
- عند ظهور FREE تفحّصت الأداة بداية أول ملف من المصدر المفتوح دون تسجيل دخول وتحققت من نوع البيانات. لا يضمن ذلك اكتمال كل الدروس أو سلامة المحتوى أو مجانية الشهادة والخدمات الخارجية. أثناء التنزيل المباشر تفحص كل ملف على حدة. لا تُشغّل ملفات مجهولة.
- يعرض كل سطر الناشر والنقاط ونوع المحتوى وعدد الملفات. رقم أكبر للنقاط يعني تطابقًا أفضل حسب خوارزمية البحث. تظهر السنوات والإصدارات المختلفة منفصلة. يجمع البحث النسخ المتطابقة بالعنوان بعد تجاهل بعض علامات الدقة والترميز. استخدم `--all-versions` لعرضها. تُدمج نفس بصمة التورنت دائمًا.
- في القائمة أدخل رقمًا أو `a` للأول أو `q` للخروج. `--auto` يختار نتيجة مجانية ذات تطابق قوي وقد ينزّل عدة غيغابايت. يحفظ التنزيل المباشر في مجلد جديد داخل مجلد العمل. الملفات غير المكتملة تحتفظ بامتداد `.part`. يعرض JSON رابط أول ملف ورابط صفحة المصدر، والحجم الإجمالي صفر إذا تعذّر تحديده.

### اختيار طريقة التنزيل

- `--format video` ينزّل ملفات MP4 المتاحة من MIT أو Internet Archive. `--format audio` ينزّل محاضرات MP3 من Yale. `--format zip` ينزّل مواد أو كودًا وقد لا يتضمن الفيديو. الخيار الافتراضي يفضّل الفيديو عند توفره للدورة نفسها. هذه الطرق تعمل عبر HTTPS بلا حاجة إلى مشاركين في تورنت.
- `--format webseed` يبحث عن ملف تورنت من Internet Archive مرتبط بفيديو من MIT. يفحص وجود خادم HTTPS ضمن قائمة Web Seeds ويقارن حجم فيديو تجريبي بحجمه في ملف التورنت. قد يضم الأرشيف صيغًا إضافية. عند الاختيار يحفظ ملف التورنت ويشغّل aria2c إن توفر خارج وضع Tor. يستطيع العميل استخدام الخادم والمشاركين معًا. لا ضمان لاكتمال كل القطع. راجع [مواصفة BEP 19](https://www.bittorrent.org/beps/bep_0019.html).
- `--include-unverified` يضيف فهارس التورنت العامة إلى البحث العادي عند عدم حصر المصدر أو الصيغة. مثال للاطلاع فقط، `dn sr "python" --include-unverified --list-only --max-queries 2`. اختيار `--source tpb` أو `solid` أو `1337x` يفعّل الفهرس المحدد صراحة. تُستبعد النتائج التي يظهر عليها اسم Udemy والبصمات المرتبطة بها. قد تفلت أسماء غير واضحة. لا يمكن التحقق من السعر أو الحقوق أو سلامة هذه الملفات. تعرض الأداة عدد المشاركين المعلن وتمنع اختيارها عبر `--auto`. لا تعني قيمة صفر استحالة التنزيل، ولا تضمن قيمة موجبة اكتماله.
- `--tor` اختياري. يتطلب خدمة Tor محلية ومكتبة `python3 -m pip install 'requests[socks]'` في بيئة Python المستخدمة. يمرّر طلبات HTTPS وحل أسماء النطاقات عبر SOCKS5h، ويتوقف عند تعذر الاتصال. لا يشغّل عميل تورنت في هذا الوضع. فتح ملف تورنت خارجيًا قد يكشف عنوان الشبكة. لا يضمن Tor سلامة الملفات.

### بقية الخيارات

- `--source mit|yale|microsoft|github` يحصر مصدر المواد المفتوحة.
- `--deep` و`--ultra` يرفعان عدد الدورات التي تُفحص روابطها من 16 إلى 40 أو 80 وطلبات البحث المحسنة للتورنت من 8 إلى 24 أو 50 دون إيقاف مبكر. `--max-queries N` يحدد الحد لكل مسار من 1 إلى 150.
- `--plan-only` يبني خطة توسيع الاستعلامات دون اتصال. يختار محرّك التورنت عبارات متنوعة من أكثر من 100 احتمال. تستخدم الفهارس المفتوحة مطابقة محلية للموضوع. `--candidates-count` يضبط عدد الاحتمالات. `--workers` يضبط التوازي.
- `--sort score|seeds|size` للترتيب، و`--min-seeds` لتصفية التورنت فقط، و`--top` لعدد النتائج. تتوفر أيضًا `--show-candidates` و`--explain` و`--json` و`--no-early-stop` و`--no-cache` و`--debug`.
- **طبقة البحث على الويب:** افتراضياً يبحث `dn sr` أيضاً في 10 محركات بحث (Bing، Seznam، Quark، Daum، Naver، Marginalia، DuckDuckGo، Brave، Mojeek، Google) ويكتشف المواقع القابلة للتنزيل من كتالوج من 467 موقعاً عبر استعلامات `site:<domain>`. الخيارات: `--no-web` لتعطيل الطبقة، `--engines a,b` لحصر المحركات، `--sites N` لعدد مواقع الكتالوج المفحوصة، `--probe-limit N` (افتراضي 240) و`--top-sites N` (افتراضي 25). يعرض `--json` كائن `web` يتضمن المحركات التي استجابت، عدد المواقع المفهرسة، والمواقع القابلة للتنزيل.
- **قبول المسافات:** كل الأوامر الفرعية تحت `dn` (`dn sr`، `dn udemy`، `dn cn`، `dn drm`) تقبل المسافات بدون علامات اقتباس في الاستعلامات والروابط.
- **الأوامر الداخلية:** `dn-sr` و`dn-coure` و`dn-udemy` و`dn-cn` و`dn-drm` لم تعد تُثبَّت كأوامر مستقلة؛ تضعها `install.sh` في `/usr/local/share/dn-cli/bin/` ويستدعيها `dn` وحده. المكوّن القديم `dn-coure` يبقى بديلاً داخلياً احتياطياً للبحث.

