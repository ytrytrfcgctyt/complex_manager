# النشر

## 1) خادم المطوّر المركزي (ترخيص + إشعارات) — مرة واحدة
```
cd server/license
php admin_cli.php keygen            # يطبع public_key و secret_key
cp config.sample.php config.php     # ضع secret_key وDSN
php admin_cli.php license perpetual "اسم الزبون"       # مفتاح تفعيل دائم
php admin_cli.php license subscription "زبون" 1796000000   # اشتراك حتى timestamp
php admin_cli.php announce warning "صيانة الجمعة" "Maintenance Friday"
```
على التطبيق: `CM_LICENSE_URL` و`CM_LICENSE_PUBKEY` (المفتاح العام). بدون المفتاح العام يعمل التطبيق بوضع التطوير بلا ترخيص.

## 2) استضافة الزبون (النمط المستضاف)
انسخ `server/hosted` إلى الاستضافة، أنشئ `config.php` من العيّنة (DSN لـ MySQL، مفتاح عميل طويل، رمز تثبيت)، افتح `install.php?token=...` وأنشئ المدير ثم احذف `install.php`. HTTPS إلزامي.

## 3) بناء التطبيق
```
pip install -r requirements.txt
python main.py                 # تشغيل
flet pack main.py --name ComplexManager --icon assets/app.ico --add-data "assets:assets" "app/i18n:app/i18n" --hidden-import argon2 --product-name "Complex Manager" --file-description "Complex Manager Desktop Application" --product-version 1.0.1 --file-version 1.0.1.0   # ويندوز (بعد تثبيت requirements.txt)
flet build apk                 # أندرويد
```
عند دفع وسم إصدار بصيغة `v*`، يبني GitHub Actions تطبيق Windows ويرفع `ComplexManager.exe` وملف `SHA256SUMS.txt` إلى صفحة Releases. يتطلب ذلك تفعيل Actions وصلاحية `contents: write` لسير العمل.

قبل إصدار نسخة تجارية، اضبط `CM_LICENSE_URL` و`CM_LICENSE_PUBKEY` في `app/config.py` على خادم الترخيص الحقيقي ومفتاحه العام. عند ترك المفتاح فارغاً يعمل التطبيق بلا تحقق ترخيص.
