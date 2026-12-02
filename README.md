# Pul oqimi nazorati: Telegram moliya boti

Bitta shaxs (bot egasi) uchun Telegram ichidagi shaxsiy moliya boti: kirim, chiqim, balans, qarzlar, hisobotlar va «Ochish» ilovasi.
Bot interfeysi o‘zbek tilida, lotin yozuvida.

## ⚡ Tez start (Windows)

### Kirish: Telegram ID orqali (login-parol yo‘q)

Botdan faqat `.env` dagi **`ADMIN_ID`** ga yozilgan Telegram ID egasi foydalana oladi. Login va parol so‘ralmaydi. Boshqa odam botga yozsa, «⛔ Bu bot shaxsiy» javobini oladi.

**Telegram ID ni qanday bilish mumkin:**
1. `ADMIN_ID` ni bo‘sh qoldirib botni ishga tushiring.
2. Telegram'da botga `/start` yozing. Bot «Sizning Telegram ID: 123456789» deb javob beradi.
3. `.env` fayliga `ADMIN_ID=123456789` deb yozing va botni qayta ishga tushiring.

Bir nechta odamga ruxsat berish uchun ID'larni vergul bilan yozing: `ADMIN_ID=111,222`. Ular bitta umumiy hisobni ko‘radi.

### 🚀 Bitta buyruq bilan ishga tushirish (tavsiya etiladi)

PowerShell'ni oching va quyidagilarni yozing:

```powershell
cd C:\Users\User\Desktop\telegram_finance_bot
.\start.bat
```

Yoki papkadagi **`start.bat`** faylini sichqoncha bilan ikki marta bosing.

`start.bat` hammasini o‘zi qiladi:
1. Python kutubxonalari yetishmasa, ularni o‘rnatadi.
2. `.env` bo‘lmasa, uni yaratib Notepad'da ochadi. Siz `BOT_TOKEN=...` yozib saqlaysiz va `start.bat` ni qayta ishga tushirasiz.
3. `ADMIN_ID` yozilmagan bo‘lsa, shu haqda eslatadi.
4. Eski ishlab turgan bot va tunnelni to‘xtatadi, shuning uchun «port band» (10048) xatosi chiqmaydi.
5. `cloudflared.exe` bo‘lmasa, uni yuklab oladi va tunnelni ochadi.
6. Yangi `https://....trycloudflare.com` manzilini `.env` dagi `WEBAPP_URL` ga o‘zi yozadi.
7. Botni ishga tushiradi va «Ochish» tugmasini yangi manzilga o‘zi yangilaydi.

Botni to‘xtatish uchun shu oynada `Ctrl + C` bosing yoki oynani yoping. Tunnel ham bot bilan birga to‘xtaydi.

Keyin Telegram'da botga `/start` yozing. Menyu darhol chiqadi, pastki chapda esa **«Ochish»** tugmasi paydo bo‘ladi.

Agar «Ochish» eski manzilni ochsa (Error 1033), botga `/start` yozing.

### Qo‘lda o‘rnatish va ishga tushirish (ixtiyoriy)

Agar `start.bat` ishlatmasangiz, quyidagicha qiling:

```powershell
cd C:\Users\User\Desktop\telegram_finance_bot
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

`.env` ga `BOT_TOKEN` va `ADMIN_ID` ni yozing.

**1-oyna: tunnel.** Bu oynani yopmang:

```powershell
.\cloudflared.exe tunnel --url http://localhost:8080
```

Chiqqan `https://....trycloudflare.com` manzilini `.env` dagi `WEBAPP_URL=` qatoriga yozing.

**2-oyna: bot.**

```powershell
python -m bot.main
```

cloudflared har safar qayta ishga tushganda manzil o‘zgaradi. `start.bat` buni avtomatik hal qiladi.

### `.env` fayli namunasi

```
BOT_TOKEN=123456789:AA...sizning_tokeningiz
ADMIN_ID=123456789
DB_PATH=data/finance.db
TIMEZONE=Asia/Tashkent
DAILY_REPORT_TIME=22:00
ALLOW_NEGATIVE_BALANCE=false
WEBAPP_PORT=8080
WEBAPP_URL=https://....trycloudflare.com
```

Kompyuterda `DATABASE_URL` bo‘sh qoladi va ma’lumotlar `data/finance.db` faylida saqlanadi.

### Mac / Linux

Mac yoki Linux'da `.venv\Scripts\activate` o‘rniga `source .venv/bin/activate`, `copy` o‘rniga esa `cp` ishlatiladi. `python` o‘rniga `python3` yozish kerak bo‘lishi mumkin.

## ☁️ Railway'ga joylash (24/7, PostgreSQL bilan)

Railway'da bot kompyuteringiz o‘chiq bo‘lsa ham doim ishlaydi. Ma’lumotlar **PostgreSQL** bazasida saqlanadi, shuning uchun qayta deploy yoki qayta ishga tushirishda o‘chib ketmaydi. Cloudflared kerak emas: Railway o‘zi doimiy https manzil beradi.

**1. Kodni GitHub'ga joylang.** github.com'da yangi **private** repozitoriy yarating va loyiha fayllarini yuklang.
`.env` faylini, `data` papkasini va `cloudflared.exe` ni **yuklamang** (`.gitignore` ularni o‘zi chiqarib tashlaydi).

**2. Railway'da loyiha yarating.** [railway.com](https://railway.com) → **New Project** → **Deploy from GitHub repo** → repozitoriyni tanlang.

**3. PostgreSQL qo‘shing.** Loyiha ichida **+ Create** (yoki **New**) → **Database** → **PostgreSQL**.

**4. Bot servisiga o‘zgaruvchilarni yozing.** Bot servisi → **Variables** → quyidagilarni qo‘shing:

| O‘zgaruvchi | Qiymat |
|---|---|
| `BOT_TOKEN` | @BotFather bergan token |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (aynan shunday yozing, Railway o‘zi to‘ldiradi) |
| `ADMIN_ID` | sizning Telegram ID ingiz (bilmasangiz, avval bo‘sh qoldirib botga `/start` yozing) |
| `TIMEZONE` | `Asia/Tashkent` |
| `DAILY_REPORT_TIME` | `22:00` |

`WEBAPP_URL` va `WEBAPP_PORT` ni Railway'da **yozmang**, ular avtomatik olinadi.

**5. Ommaviy manzil oching («Ochish» ilovasi uchun).** Bot servisi → **Settings** → **Networking** → **Generate Domain**. Port so‘ralsa, Railway ko‘rsatgan portni tanlang (bot `PORT` o‘zgaruvchisini o‘zi o‘qiydi).

**6. Deploy.** Railway o‘zi `pip install -r requirements.txt` qiladi va `python -m bot.main` ni ishga tushiradi (`railway.json`). Loglarda `Baza: PostgreSQL` va `Telegram'ga ulandi` yozuvlari chiqishi kerak.

**7. Telegram'da** botga `/start` yozing. Menyu darhol chiqadi.

> ⚠️ Bot bir vaqtda faqat bitta joyda ishlashi kerak. Railway'da ishga tushgach, kompyuterdagi botni (`start.bat`) yopib qo‘ying. Aks holda Telegram «Conflict» xatosini beradi.

**Kompyuterdagi ma’lumotlarni Railway'ga ko‘chirish (ixtiyoriy).** Buni 6-qadamdan (birinchi deploydan) **oldin** qiling, chunki ko‘chirish faqat bo‘sh bazaga ishlaydi:
1. Railway → **Postgres** → **Variables** → `DATABASE_PUBLIC_URL` qiymatini nusxalang.
2. Kompyuterda loyiha papkasida:
   ```powershell
   pip install -r requirements.txt
   python manage.py copy-to-postgres "postgresql://...nusxalangan manzil..."
   ```
   Kirim-chiqimlar, qarzlar va tarix ID'lari bilan ko‘chiriladi.

**Zaxira nusxa:** Railway Postgres servisida **Backups** bo‘limi bo‘lsa, avtomatik zaxirani yoqing.

## Imkoniyatlar

**Start:** `/start` bosilganda menyu darhol chiqadi. Login-parol yo‘q: bot faqat `ADMIN_ID` dagi Telegram akkauntga javob beradi, boshqalar hech narsani ko‘ra olmaydi (ilova ham Telegram imzosi bo‘yicha ID ni tekshiradi).

**Menyu:**
- «Kirim qo‘shish»: summa, izoh. Balansga qo'shiladi va yangi balans ko'rsatiladi.
- «Chiqim qo‘shish»: 11 ta kategoriya (Gaz, Svet, Suv, Oziq-ovqat, Mashina, O‘zimga, Xotinimga, Onamga, Bolalarim o‘qishiga, Ehsonga, Boshqa), summa, izoh. Balansdan ayriladi. Balans yetmasa ogohlantiradi va rad etadi (sozlanadi).
- «Balans»: jami kirim, jami chiqim, qarz harakatlari va hozirgi qoldiq.
- «Hisobot»: kunlik, oy boshidan bugungacha, oy o'rtasigacha (1–15), to'liq oy yoki ixtiyoriy sana oralig'i uchun hisobot. Unda jami kirim, jami chiqim, sof o'zgarish, yakuniy balans, kategoriyalar kunlar bo'yicha va barcha operatsiyalar ro'yxati bor. «Hisobotni yuklash» tugmasi Excel (.xlsx) yoki PDF fayl yuboradi.
- **Kunlik hisobot:** har kuni soat 22:00 da (`DAILY_REPORT_TIME`, `TIMEZONE` bo‘yicha) bot o‘zi xabar va Excel fayl yuboradi: bugun qancha pul sarflandi, nimalarga (kategoriyalar va ulushi), har bir chiqim (vaqt, kategoriya, izoh, summa), bugungi kirim va kun oxiridagi balans. Bugun hech qanday operatsiya bo‘lmasa, faqat qisqa xabar keladi. Hisobot `ADMIN_ID` dagi chatga yuboriladi, bir kunda bir marta.
- «Qarzlarim»: «Qarz oldim», «Qarz berdim», «Qarz to‘lash» (qisman to'lov ham mumkin, qoldiqdan oshmaydi) va «Qarzlar ro‘yxati» (jamlanma, har bir qarzning to'lovlar tarixi). To‘liq to‘langan qarzlar ro‘yxatdan olib tashlanadi, lekin hisobotlarda (qancha bo‘lgani, qancha to‘langani) qoladi.

## Arxitektura

```
bot/
  main.py            ishga tushirish (python -m bot.main)
  app.py             dispatcher va routerlar tartibi
  config.py          .env / environment sozlamalari
  db.py              SQLite sxema, atomar tranzaksiyalar, o'zgarmaslik triggerlari
  texts.py           barcha tugma va matnlar, kategoriyalar
  keyboards.py       klaviaturalar
  render.py          Telegram uchun hisobot matnlari
  formatting.py      summa va sana kiritish/formatlash, xatolik matnlari
  middlewares.py     Telegram ID (ADMIN_ID) bo‘yicha ruxsat
  daily_report.py    har kuni 22:00 dagi Excel hisobot
  migrate.py         SQLite -> PostgreSQL ko‘chirish
  services/          biznes-logika (Telegramga bog'liq emas)
    auth.py          bot egasi va ADMIN_ID tekshiruvi
    ledger.py        ledger: kirim, chiqim, balans
    debts.py         qarzlar va to'lovlar
    periods.py       hisobot davrlari
    reports.py       hisobot hisob-kitoblari (bot, Excel va PDF uchun yagona manba)
  handlers/          Telegram dialoglari
  webapp/            «Ochish» ilovasi (aiohttp server + static/index.html)
  exports/           Excel (openpyxl) va PDF (reportlab + DejaVu shrifti)
manage.py            baza yaratish va SQLite -> PostgreSQL ko‘chirish
start.bat / start.ps1  Windows'da bitta buyruq bilan ishga tushirish
tests/               avtomatik testlar
```

### Ma'lumotlar modeli (SQLite yoki PostgreSQL)

| Jadval | Vazifasi |
|---|---|
| `users` | bot egasi yozuvi (operatsiyalar unga bog‘lanadi) |
| `operations` | ledger: yagona ID, sana-vaqt, turi, kategoriya, summa, `delta` (±), izoh, bog'langan qarz ID |
| `debts` | qarzlar: turi (olingan/berilgan), tomon, summa, to'langan qism, status, izoh |
| `audit_log` | har bir yozuvning audit tarixi (faqat qo'shiladi) |
| `kv` | xizmat ma’lumotlari (masalan, kunlik hisobot qaysi kuni yuborilgani) |

`DATABASE_URL` berilsa PostgreSQL, aks holda SQLite ishlatiladi. Kod ikkalasida bir xil ishlaydi, o‘zgarmaslik triggerlari va atomar tranzaksiyalar ikkala bazada ham bor.

**Muhim qoidalar:**
- Balans saqlanmaydi, har safar `operations.delta` yig'indisidan hisoblanadi. Shuning uchun balansni har doim operatsiyalar tarixidan tekshirish mumkin.
- `operations` va `audit_log` yozuvlarini o'zgartirish yoki o'chirish DB triggerlari bilan taqiqlangan, ya'ni izsiz tahrir qilib bo'lmaydi.
- Har bir yozish `BEGIN IMMEDIATE` tranzaksiyasi ichida bajariladi. Masalan, qarz to'lovi, ledger yozuvi va qarz qoldig'i bitta tranzaksiyada yoziladi.
- `client_key` (UNIQUE) bitta operatsiya ikki marta yozilib ketishining oldini oladi (tugmani qayta bosish yoki update qayta kelishi).
- Har bir bo‘lim faqat tizimga kirgan foydalanuvchi uchun ishlaydi (`RoleFilter`).
- Avvalgi versiyadagi (filiallar bo‘lgan) baza ham ishlaydi: eski login-parol va filial yozuvlari ishlatilmaydi, ularning yozuvlari hech qayerda ko‘rsatilmaydi.

## O'rnatish

Talab: Python 3.10+.

```bash
cd telegram_finance_bot
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 1. Bot tokeni

1. Telegram'da [@BotFather](https://t.me/BotFather) → `/newbot` orqali bot yarating va tokenni oling.
2. `.env.example` faylidan nusxa oling va tokenni yozing:

```bash
cp .env.example .env
# .env ichida:  BOT_TOKEN=123456789:AA....
```

`.env` fayli `.gitignore` ichida turibdi. Tokenni kodga yoki gitga yozmang. Server'da `.env` o'rniga environment o'zgaruvchilaridan ham foydalanish mumkin (`export BOT_TOKEN=...`).

Boshqa sozlamalar:

| O'zgaruvchi | Default | Tavsif |
|---|---|---|
| `DB_PATH` | `data/finance.db` | baza fayli |
| `TIMEZONE` | `Asia/Tashkent` | sana-vaqt shu zona bo'yicha yoziladi |
| `ALLOW_NEGATIVE_BALANCE` | `false` | `true` bo'lsa, balans yetmaganda ham chiqim/qarz berish/qarz to'lash qabul qilinadi (ogohlantirish bilan) |

### 2. ADMIN_ID

`.env` ga o‘zingizning Telegram ID ingizni yozing: `ADMIN_ID=123456789` (qanday bilish README boshida yozilgan). Login-parol kerak emas.

### 3. Ishga tushirish

```bash
python -m bot.main
```

Telegram'da botga `/start` yozing.

Server'da doimiy ishlatish uchun (systemd misoli):

```ini
# /etc/systemd/system/finance-bot.service
[Service]
WorkingDirectory=/opt/telegram_finance_bot
EnvironmentFile=/opt/telegram_finance_bot/.env
ExecStart=/opt/telegram_finance_bot/.venv/bin/python -m bot.main
Restart=always
[Install]
WantedBy=multi-user.target
```

Zaxira nusxa: `data/finance.db` faylini muntazam nusxalab turing. Bot ishlab turganda `sqlite3 data/finance.db ".backup backup.db"` buyrug'i bilan olish mumkin.

## Ilova («Ochish» tugmasi)

Tizimga kirgach, chatning pastki chap burchagida **«Ochish»** tugmasi va «📱 Ilovani ochish» tugmasi chiqadi. Ular Telegram ichida to‘lov ilovalaridagiga o‘xshash ekranni ochadi. Unda quyidagilar bor:
- **Kirim:** ilovaning o‘zidan kirim qo‘shish, botdagi tartibda: summa, keyin izoh, keyin tasdiqlash va chek. Ikki marta bosilsa ham bir marta yoziladi.
- **O‘tkazma (+):** ilovaning o‘zidan chiqim qilish: turi (11 ta kategoriya), summa va izoh kiritiladi, tasdiqlashdan keyin chek chiqadi. Qoidalar botdagi bilan bir xil: balans yetmasa rad etiladi, ikki marta bosilsa ham bir marta yoziladi.
- **Asosiy:** joriy balans, oy bo‘yicha kirim, chiqim va qoldiq, kunlik chiqimlar grafigi, kategoriyalar, so‘nggi operatsiyalar.
- **Tarix:** barcha operatsiyalar kunlar bo‘yicha guruhlangan, filtr bilan (kirim, chiqim, qarz). Operatsiyani bossangiz, chek ko‘rinishidagi tafsilot ochiladi.
- **Qarzlar:** ochiq qarzlar va to‘lov jarayoni.

Oyni ‹ › tugmalari bilan almashtirasiz. Yorug‘ va qorong‘i mavzu bor. Ilovadan faqat chiqim qilish mumkin, boshqa ma’lumotlar faqat ko‘rsatiladi. Server har bir so‘rovni Telegram imzosi bo‘yicha tekshiradi va faqat tizimga kirgan foydalanuvchiga ma’lumot beradi.

**Sozlash.** Telegram faqat **HTTPS** manzilni ochadi. Bot ishga tushganda ilova serveri `WEBAPP_PORT` (default 8080) portida ishlaydi. Unga ommaviy https manzil kerak bo‘ladi:

- **Kompyuterda sinash uchun (bepul):** [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) ni o‘rnating va ikkinchi terminalda quyidagini ishga tushiring:
  ```
  cloudflared tunnel --url http://localhost:8080
  ```
  U `https://....trycloudflare.com` manzilini chiqaradi. Uni `.env` faylidagi `WEBAPP_URL=` qatoriga yozing va botni qayta ishga tushiring. Bu manzil har safar o‘zgaradi, shuning uchun har gal yangilashingiz kerak.
- **Doimiy ishlatish uchun:** serverda domen va HTTPS (masalan, nginx + Let's Encrypt) sozlang va `WEBAPP_URL=https://sizning-domen.uz` deb yozing.

`start.bat` bilan ishga tushirsangiz, `WEBAPP_URL` va «Ochish» tugmasi o‘zi yangilanadi. Qo‘lda ishga tushirganda botga `/start` yozsangiz kifoya.

## Testlar

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Testlar SQLite'da ishlaydi. PostgreSQL'da ham tekshirish uchun bo‘sh test bazasini bering (u har testda tozalanadi):
`TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/finbot_test python -m pytest -q`

- `tests/test_services.py`: summa parsing, ADMIN_ID tekshiruvi, balans, manfiy balans siyosati, takroriy yozuvdan himoya, o'zgarmaslik, qarzlar (qisman/to'liq to'lov, ortiqcha to'lov), hisobotlar, eski bazaga moslik, Excel/PDF summalari hisobot bilan mosligi.
- `tests/test_bot_flows.py`: Telegram'siz, soxta session orqali haqiqiy dialoglar. Ular ID bo‘yicha ruxsat (begona odam rad etiladi), kirim/chiqim, qarzlar, hisobot, Excel/PDF va kunlik hisobotni tekshiradi.

### Qo'lda tekshirish (Telegram'da)

1. Rahbar: «Kirim qo‘shish» → `10 000 000` → izoh. Yangi balans 10 000 000 so'm bo'lishi kerak.
2. «Chiqim qo‘shish» → «Onamga» → `20 000 000` kiriting. «Balansingiz yetarli emas» degan ogohlantirish chiqadi. Keyin `500 000` → izoh. Balans 9 500 000 so'm bo'ladi.
3. «Qarzlarim» → «Qarz oldim» → `5 000 000` → `Alisher` → «Izohsiz». Ro'yxatda «Alisherdan 5 000 000 so‘m qarz» chiqadi.
4. «Qarz to‘lash» → qarzni tanlang → `6 000 000` (rad etiladi) → `2 000 000`. Status «Qisman to‘langan», qoldiq 3 000 000 so'm.
5. «Hisobot» → «Hisobotni yuklash» → Excel/PDF → davr. Fayl keladi va undagi summalar bot ichidagi hisobot bilan bir xil bo'ladi.

## Kengaytirish

- Yangi kategoriya qo'shish uchun `bot/texts.py` dagi lug'atlarga qator qo'shing.
- Yangi bo'lim  uchun `bot/handlers/` ga router qo'shib, `bot/app.py` da ulang.
- Biznes-logika `services/` da Telegram'dan alohida turibdi, shuning uchun uni boshqa interfeysdan ham ishlatish mumkin.
