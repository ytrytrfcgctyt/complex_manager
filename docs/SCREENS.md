# خريطة الشاشات: التصميم ← الكود

| ملف التصميم (design/) | الشاشة في التطبيق | الملف |
|---|---|---|
| Start | البدء ونمط الاتصال | `app/ui/views/auth_views.py :: start` |
| Login / MLogin | تسجيل الدخول | `auth_views.login` |
| Offline | انقطاع الإنترنت | `auth_views.offline` |
| Main / Sidebar | لوحة التحكم + القائمة الجانبية | `core_views.dashboard`, `app/ui/app.py :: sidebar` |
| Mobile / MUnits / MContracts / MFinance / MCollect / MMore | شاشات الجوال | `mobile_views.py` |
| Units | الوحدات | `core_views.units` |
| Tenants | المستأجرون | `core_views.tenants` |
| Contracts | العقود والإخلاء/التجديد | `core_views.contracts` |
| Contract | معالج عقد جديد (4 خطوات) | `contract_wizard.py` |
| Calendar | تقويم الحجز | `core_views.calendar` |
| Finance | المالية والصندوق | `money_views.finance` |
| Voucher | السند (طباعة/PDF/واتساب) | `money_views.voucher` |
| Payroll | الرواتب | `money_views.payroll` |
| Reports | التقارير | `money_views.reports` |
| Owners | الملاك وتوزيع الأرباح | `money_views.owners` |
| Maintenance | الصيانة | `money_views.maintenance` |
| Notifications / Broadcast | الإشعارات (Broadcast = لوحة المطوّر: `server/license/admin_cli.php announce`) | `admin_views.notifications` |
| Settings | العملات/الضرائب/الفئات/الخصائص | `admin_views._finance_tab` |
| Branding | العلامة التجارية والطباعة | `admin_views._branding_tab` |
| Users | المستخدمون والصلاحيات | `admin_views._users_tab` |
| Backup | النسخ الاحتياطي | `admin_views._backup_tab` |
| License | الترخيص والدعم والتحديثات | `admin_views._license_tab` |

الألوان والمسافات كلها في `app/ui/tokens.py` (مأخوذة من التصميم). الخط: ضع `Vazirmatn-Regular.ttf` في `assets/fonts/` ليُستعمل تلقائياً.

## غير منفّذ بعد (يظهر في الواجهة معطّلاً أو بتنبيه صريح)
- التحديث الصامت التلقائي، جلسة الدعم عن بُعد (RustDesk)، Push (FCM).
- رفع الشعار يعتمد FilePicker وقد يحتاج ضبطاً حسب إصدار Flet.
- تصدير Excel حالياً CSV (utf-8-sig) يفتحه Excel مباشرة.
- الطباعة عبر صفحة HTML تُفتح في المتصفح ثم «طباعة / حفظ PDF».
