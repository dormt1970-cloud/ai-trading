# AI Trading: מבחן דמו של 30 יום

בוט קריפטו שסוחר **בכסף וירטואלי בלבד**, על המחירים הציבוריים האמיתיים של Bybit. לא צריך חשבון Bybit ולא מפתח API, ואין בקוד שום אפשרות לשלוח פקודה לבורסה.

## הגרסה שרצת בתוך הדף (חינם, גם מהאייפון)

https://dormt1970-cloud.github.io/ai-trading/

הבוט פועל בתוך הדפדפן, על עשרה חוזים במקביל, **כל עוד הדף פתוח**. אותם מנועי Wyckoff ו-Swing, אותם כללי סיכון, בלי מנוע חדשות. החשבון הווירטואלי נשמר בדפדפן הזה בלבד. בפתיחה מחדש הדף בודק בנרות האמיתיים אם סטופ נפגע בינתיים. המחירים נקראים מ-Bybit, ואם היא לא זמינה מהדפדפן, מ-OKX.

הקוד נמצא ב-`browser/`, והדף הבנוי ב-`docs/`. לבנייה: `npm run build` ב-`frontend/`, ואז `npm install && npm run build` ב-`browser/`.

## הפעלה על מחשב או שרת

1. התקן [Docker Desktop](https://www.docker.com/products/docker-desktop/), פתח אותו וחכה שיסיים לעלות.
2. חלץ את קובץ ה-ZIP ופתח חלון פקודות (Terminal או PowerShell) בתוך התיקייה `ai-trading`.
3. צור את קובץ ההגדרות:
   - Windows: `copy .env.example .env` ואז `notepad .env`
   - Mac: `cp .env.example .env` ואז `open -e .env`
4. כתוב סיסמה אחרי `ADMIN_PASSWORD=` (לפחות 8 תווים) וסיסמה אחרת אחרי `POSTGRES_PASSWORD=` (אותיות באנגלית וספרות בלבד). שמור.
5. הרץ:

   ```
   docker compose up --build -d
   ```

   הפעם הראשונה לוקחת כמה דקות.
6. פתח http://localhost:3000

## להתחיל את המבחן

1. היכנס עם הסיסמה שבחרת.
2. חכה עד שתיבות Wyckoff, ‏Swing וחדשות מציגות חוזים שנבדקו (עד כמה דקות).
3. לחץ **הפעלה**. השעון של 30 הימים מתחיל בלחיצה הראשונה.

המחשב חייב להישאר דלוק, ער ומחובר לאינטרנט. אם הוא נכבה, הבוט ממשיך כשהוא חוזר, בודק בנרות האמיתיים אם הסטופ נפגע בינתיים, ורושם כמה זמן היה כבוי. לתוצאה אמינה עדיף שרת.

## התקנה על שרת (פועל גם כשהמחשב כבוי)

1. פתח שרת Ubuntu אצל ספק ענן, עם 2GB זיכרון לפחות. בחר אזור מחוץ לארצות הברית, כי Bybit חוסמת משם.
2. פתח בחומת האש של הספק את הפורטים 22, ‏80 ו-443 בלבד.
3. בחלון הפקודות של השרת, כמשתמש root, הדבק:

   ```
   apt-get update && apt-get install -y git && git clone https://github.com/dormt1970-cloud/ai-trading && cd ai-trading && bash server-setup.sh
   ```

4. בסוף יודפסו כתובת האתר והסיסמה. שמור את הסיסמה.

## לבדוק שהמחירים באמת מגיעים מ-Bybit

```
docker compose exec api python -m market.check
```

אמורות להופיע רשימת עשרת החוזים עם הציון, המרווח והעומק, ואחריה `candles ok` ו-`WebSocket ok`.

בהפעלה הראשונה רשימת החוזים באתר מופיעה אחרי סריקה של עד כדקה.

## פקודות שימושיות

| מה | פקודה |
|---|---|
| עצירה | `docker compose down` |
| הפעלה מחדש | `docker compose up -d` |
| מבחן חדש מאפס (מוחק הכול!) | `docker compose down -v` ואז `docker compose up -d` |
| גיבוי | `docker compose exec -T db pg_dump -U trader trading > backup.sql` |
| לוגים | `docker compose logs --tail 50 api engine web` |

## מהאייפון, באותה רשת Wi-Fi

שנה בקובץ `.env` ל-`BIND=0.0.0.0`, הרץ `docker compose up -d`, וגלוש ל-`http://כתובת-ה-IP-של-המחשב:3000`. עשה זאת רק ברשת ביתית, כי החיבור עוד לא מוצפן.

## תקלות

- **"No connection to Bybit"**: הודעת השגיאה מופיעה מתחת לשורה העליונה. HTTP 403 פירושו חסימה לפי מדינה או עומס פניות.
- **"port is already allocated"**: תוכנה אחרת משתמשת בפורט 3000 או 8000. סגור אותה.
- **שינית את POSTGRES_PASSWORD אחרי ההפעלה הראשונה**: בסיס הנתונים זוכר את הסיסמה הישנה. החזר אותה.

## בדיקות למפתחים

`backend/tests` כולל בדיקות יחידה ובדיקת מערכת מול PostgreSQL. `fake_bybit.py` הוא תחליף מקומי לבורסה עם מחירים מומצאים. כשהוא בשימוש, האתר מציג פס אזהרה צהוב.

```
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql+asyncpg://USER:PASS@localhost:5432/test python -m pytest   # דורש גם בסיס נתונים בשם test_unit
```
