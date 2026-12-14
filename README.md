# ركن هادئ: دليل التركيب

هذا المشروع يصنع كل يوم شورت كرتوني من مقطع صوتي (أو من فكرة)، ويرفعه على يوتيوب.
كل شي يشتغل مجانًا على GitHub. الشي الوحيد اللي ممكن تدفع فيه هو رصيد Claude API (٥ دولار تكفي فترة طويلة)، وتقدر تستغني عنه بالنموذج المجاني.

**كيف يمشي:**

1. تضيف مقطع صوت من التطبيق.
2. Groq يفرّغه نص.
3. تراجع النص.
4. Claude يقسّم القصة مشاهد.
5. المحرّك يرسم الكرتون.
6. توافق.
7. ينرفع على يوتيوب.

تحتاج تسوي الخطوات هذي **مرة وحدة بس**، وكلها تنفع من الجوال. خذ وقتك فيها، تقريبًا ساعة.

---

## ١. حساب GitHub والمستودعين

1. سجّل في [github.com](https://github.com) لو ما عندك حساب.
2. أنشئ مستودع اسمه **`rukn`** وخلّه **Private** (خاص). هذا فيه المحرّك وبياناتك.
3. أنشئ مستودع ثاني اسمه **`rukn-app`** وخلّه **Public** (عام). هذا فيه التطبيق بس، وما فيه أي أسرار.
4. ارفع الملفات للمستودعين. لو Claude متصل بحسابك في GitHub، يرفعها لك هو مباشرة.

## ٢. المفاتيح المجانية

**Groq (التفريغ، والنموذج المجاني):**

- ادخل [console.groq.com](https://console.groq.com) وسجّل. ما يحتاج بطاقة.
- اختر **API Keys** ← **Create API Key**، وانسخ المفتاح.

**Claude (اختياري، لجودة أعلى في المشاهد):**

- ادخل [console.anthropic.com](https://console.anthropic.com) ← **Billing**، واشحن ٥ دولار.
- بعدها **API Keys** ← **Create Key**، وانسخ المفتاح.
- لو ما حطيت مفتاح Claude، المحرّك يستخدم النموذج المجاني تلقائي.

**الإشعارات (ntfy):**

- نزّل تطبيق **ntfy** من المتجر. مجاني وبدون حساب.
- اضغط **+** واكتب اسم قناة سري ما أحد يخمّنه، مثل `rukn-ahmad-83kq7`. هذا الاسم هو `NTFY_TOPIC`.

## ٣. يوتيوب (مرة وحدة)

1. ادخل [console.cloud.google.com](https://console.cloud.google.com) وأنشئ مشروع جديد.
2. **APIs & Services** ← **Library**، ودوّر على **YouTube Data API v3** وفعّله.
3. **OAuth consent screen** ← اختر **External**، واكتب اسم التطبيق وإيميلك.
   - في **Test users** أضف إيميل حساب يوتيوب حقك.
   - بعدها اضغط **Publish app** عشان يصير **In production**. كذا تسجيل الدخول ما ينتهي كل أسبوع. جوجل بتقول إن التطبيق "غير موثّق"، وهذا عادي لأنه لك أنت بس.
4. **Credentials** ← **Create credentials** ← **OAuth client ID**:
   - النوع: **Web application**.
   - في **Authorized redirect URIs** أضف: `https://developers.google.com/oauthplayground`
   - انسخ **Client ID** و **Client secret**.
5. افتح [developers.google.com/oauthplayground](https://developers.google.com/oauthplayground):
   - اضغط ⚙️ فوق، وفعّل **Use your own OAuth credentials**، والصق الـ Client ID والـ Secret.
   - في خانة **Input your own scopes** اكتب: `https://www.googleapis.com/auth/youtube.upload` واضغط **Authorize APIs**.
   - سجّل بحساب قناتك. لو طلع لك "غير موثّق": **Advanced** ← **Go to…**.
   - اضغط **Exchange authorization code for tokens**، وانسخ **Refresh token**.

> **مهم:** لين يراجع يوتيوب مشروعك، أي فيديو ينرفع من الـ API يكون **خاص**. يجيك إشعار، وتحوّله لعلني من تطبيق YouTube Studio بضغطة. ولو تبي الرفع العلني التلقائي، قدّم على مراجعة يوتيوب من [هنا](https://support.google.com/youtube/contact/yt_api_form).

## ٤. حط الأسرار في GitHub

في مستودع `rukn`: **Settings** ← **Secrets and variables** ← **Actions** ← **New repository secret**. أضف كل واحد منها:

| الاسم | القيمة |
|---|---|
| `GROQ_API_KEY` | مفتاح Groq |
| `ANTHROPIC_API_KEY` | مفتاح Claude (اختياري) |
| `YT_CLIENT_ID` | Client ID |
| `YT_CLIENT_SECRET` | Client secret |
| `YT_REFRESH_TOKEN` | Refresh token |
| `NTFY_TOPIC` | اسم قناة الإشعارات |

وفي نفس الصفحة، تبويب **Variables**، أضف `APP_URL` = رابط التطبيق من الخطوة ٥ (مثل `https://اسمك.github.io/rukn-app/`).

## ٥. شغّل التطبيق

1. في مستودع `rukn-app`: **Settings** ← **Pages** ← **Deploy from a branch** ← `main` و `/ (root)` ← **Save**.
2. بعد دقيقة يصير التطبيق على `https://اسمك.github.io/rukn-app/`.
3. افتحه من الجوال:
   - **أندرويد (كروم):** القائمة ⋮ ← **تثبيت التطبيق**.
   - **آيفون (سفاري):** زر المشاركة ← **إضافة إلى الشاشة الرئيسية**.

## ٦. مفتاح التطبيق (Token)

1. في GitHub: صورتك ← **Settings** ← **Developer settings** ← **Personal access tokens** ← **Fine-grained tokens** ← **Generate new token**.
2. **Repository access**: اختر **Only select repositories** ← `rukn`.
3. **Permissions** ← **Repository permissions**:
   - **Contents**: Read and write
   - **Actions**: Read and write
4. خلّ مدة الانتهاء طويلة (سنة)، وانسخ المفتاح.
5. افتح التطبيق، واكتب: اسم حسابك، و`rukn`، والمفتاح، واسم قناة ntfy.

المفتاح ينحفظ في جوالك بس.

## ٧. جرّب

1. في التطبيق: **أضف مقطع**، وارفع صوت، وأضف للقائمة.
2. بعد ٢ إلى ٤ دقايق يجيك إشعار "النص جاهز للمراجعة". راجعه واعتمده.
3. في الرئيسية اضغط **جهّز حلقة اليوم الحين**. بعد دقايق تجيك الحلقة للمراجعة.
4. عدّل اللي تبيه (مثل "خلّ الحرامي يطيح")، وسجّل صوتك لو تبي، وبعدها **النشر**.

بعد كذا، كل يوم في الموعد اللي تحدده من الإعدادات، يجهّز الحلقة لحاله ويرسل لك إشعار.

---

## أسئلة

- **كم يكلف؟** GitHub مجاني (المستودع الخاص يعطيك ٢٠٠٠ دقيقة بالشهر، والحلقة تاخذ تقريبًا ٥). Groq مجاني. ntfy مجاني. Claude Haiku أقل من سنت للحلقة.
- **التعديل ياخذ دقايق، ليش؟** لأن ما فيه سيرفر شغّال طول الوقت. كل طلب يشغّل GitHub من جديد ويعيد رسم الحلقة.
- **صار خطأ؟** يجيك إشعار فيه السبب. وتقدر تشوف السجل الكامل من **Actions** في مستودع `rukn`.
- **أبدّل النموذج؟** من الإعدادات في التطبيق: Claude Haiku، أو Claude Sonnet، أو مجاني.
- **وين الفيديوهات؟** في فرع اسمه `media` داخل مستودعك. ينحفظ فيه آخر ٢٠ حلقة بس، عشان ما يكبر المستودع.

## للمطوّرين

- `engine/render.py`: يحوّل خطة المشاهد (JSON) والنص والصوت لفيديو.
- `engine/draw.py`: الشخصيات والخلفيات والأدوات.
- `engine/planner.py`: البرومبتات وتنظيف خطة المشاهد.
- `engine/main.py`: الأوامر (process, render, edit, publish, prepare…).
- `engine/tick.py`: الجدولة كل ساعة، بالمكتبة القياسية بس.
- `tests/run_sample.py`: يرسم الحلقة التجريبية محليًا.
