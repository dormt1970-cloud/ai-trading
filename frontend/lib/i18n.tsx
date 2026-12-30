"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const en = {
  b_fast: "Quick demonstration", fast_note: "Easy rules, only to show the bot at work. Says nothing about your method.", r_time_exit: "An hour passed",
  browser_only: "The bot runs only while this page is open.", live_word: "live", equity_browser: "Paper money on real prices. This account trades when Wyckoff and Swing agree.", books_browser: "Four paper accounts of 1,000 USDT each, trading side by side. The quick demonstration trades most.", gate_browser: "Wyckoff and Swing must agree. Then the risk check decides size, or refuses. News cannot be read from inside a page.",
  paper: "Paper money", equity: "Account value", equity_note: "Paper money on real prices. Specified rule: all three engines agree.", open_now: "Open now", pf: "Profit factor", expect: "Average per trade", fees: "Fees", few: "Fewer than 30 closed trades. Too few to say whether the rule works.",
  test: "30-day test", test_wait: "Not started. Press Start and the clock begins.", test_day: "Day", test_of: "of", test_off: "Bot offline so far", test_done: "The test period is over. No new trades open; positions that are still open are managed to the end.", hours: "h",
  books: "What each engine adds", books_note: "Four paper accounts of 1,000 USDT each. Only the first follows your rule. The others are for comparison, because full agreement is rare.",
  b_strict: "All three agree", b_no_news: "Wyckoff and Swing", b_wyckoff: "Wyckoff only", b_swing: "Swing only", account: "Account", all: "All",
  side: "Side", entry: "Entry", now: "Now", size: "Size", lev: "Leverage", stopc: "Stop", result: "Result", exit: "Exit", waiting_fill: "Waiting for fill at", opened: "Opened", closed: "Closed", why: "Why it closed", at_entry: "Engines at entry",
  r_stop_loss: "Stop loss", r_trailing_stop: "Trailing stop", r_structure_change: "Structure changed", r_emergency: "Emergency stop", r_stop_while_offline: "Stop, while the bot was off",
  by_symbol: "By contract", by_market: "By 4H market", unknown: "Unknown",
  sources: "Sources", src_ok: "Working", src_bad: "Not answering", official: "Official", trust: "Reliability", market_wide: "Whole market", rules_note: "Fixed rules read the headlines, without AI. A direction needs two independent sources or an official one.", news_wait: "No headlines yet. The first read takes about a minute.", stories: "Stories that counted",
  n_relevant: "Fresh news about this coin or the market", n_one_sided: "The news points one way", n_strong: "Strong enough", n_confirmed: "Two sources, or an official one", closed_news: "Headlines from the last 24 hours", active: "Active", risk_ok: "Checks every order", agree: "agrees on its own. A trade in the main account needs all three.",
  s_running_note: "Trading with paper money.", s_paused_note: "No new trades. Open positions stay protected.", confirm_em: "This closes every paper position now.",
  closed_swing: "Closed 4H, 1H, 15M and 5M candles", 
  s_trend_4h_LONG: "4H: rising trend, or a change to one", s_trend_4h_SHORT: "4H: falling trend, or a change to one", s_structure_1h_LONG: "1H: higher highs and higher lows", s_structure_1h_SHORT: "1H: lower highs and lower lows", s_room_LONG: "1H: room before the next resistance", s_room_SHORT: "1H: room before the next support", s_breakout_LONG: "15M: closed above resistance", s_breakout_SHORT: "15M: closed below support", s_retest_LONG: "15M: retested the level and held above", s_retest_SHORT: "15M: retested the level and held below", s_timing_LONG: "5M: push up, not too far from the level", s_timing_SHORT: "5M: push down, not too far from the level",
  level: "Broken level", target: "Next obstacle",
  f_bull: "Rising", f_bear: "Falling", f_turning_bull: "Turning up", f_turning_bear: "Turning down", f_mixed: "Mixed",
  top10_note: "Chosen by turnover, spread, movement, order-book depth and data quality. A newcomer must win clearly in two scans in a row.",
  depth: "Depth (0.1%)", closed_only: "Closed 1H candles only", rules: "Rules", checked: "Contracts checked", not_checked: "Not analysed yet", unreliable: "Data not reliable, so no direction", unreliable_short: "No reliable data",
  d_LONG: "Long", d_SHORT: "Short", d_NONE: "No signal", toward: "Closest to", no_range: "No trading range found.",
  support: "Support", resistance: "Resistance", invalid: "Setup fails beyond", pick: "Select a contract to see its rules",
  c_trend_LONG: "Decline before the range", c_trend_SHORT: "Advance before the range", c_range_LONG: "Accumulation range", c_range_SHORT: "Distribution range", c_false_break_LONG: "Spring below support", c_false_break_SHORT: "Upthrust above resistance", c_reentry_LONG: "Close back inside the range", c_reentry_SHORT: "Close back inside the range", c_volume_LONG: "Volume confirms the spring", c_volume_SHORT: "Volume confirms the upthrust", c_retest_LONG: "Quiet retest that holds", c_retest_SHORT: "Quiet retest that fails to rise", c_strength_LONG: "Sign of strength", c_strength_SHORT: "Sign of weakness", c_fresh_LONG: "Signal is recent and still holds", c_fresh_SHORT: "Signal is recent and still holds",
  e_false_break_LONG: "Spring", e_false_break_SHORT: "Upthrust", e_retest: "Retest", e_strength_LONG: "SOS", e_strength_SHORT: "SOW",
  dashboard: "Dashboard", positions: "Positions", market: "Market analysis", news: "News", history: "Trade history", settings: "Settings",
  short_dashboard: "Home", short_positions: "Positions", short_market: "Market", short_news: "News", short_history: "History", short_settings: "Settings",
  demo: "Paper money only", simulated: "TEST DATA: these prices are invented and do not come from Bybit.",
  lost: "The server is not answering. Values on screen may be old.", loading: "Connecting to the server…",
  feed_test: "Test feed", feed_live: "Bybit live", feed_stale: "Bybit data delayed", feed_connecting: "Connecting to Bybit", feed_down: "No connection to Bybit",
  pnl: "Profit and loss", ret: "Return", winrate: "Win rate", drawdown: "Drawdown", trades: "Trades", 
  top10: "Top 10 contracts",
  symbol: "Contract", price: "Price", change: "24h", turnover: "Turnover 24h", spread: "Spread (bps)", funding: "Funding", score: "Score", range: "Range 24h", waiting: "Waiting for market data",
  gate: "What a trade needs", gate_note: "All three engines must agree on one direction. Then the risk check decides size, or refuses.",
  wyckoff: "Wyckoff", swing: "Swing", newsE: "News", risk: "Risk check", not_built: "Not built yet", 
  bot: "Bot", start: "Start", pause: "Pause", stop: "Stop", emergency: "Emergency stop", clear_emergency: "Clear emergency",
  s_running: "Running", s_paused: "Paused", s_stopped: "Stopped", s_emergency: "Emergency stop", s_offline: "Bot process offline", pending: "Waiting for the bot to confirm",
  
  login: "Log in", logout: "Log out", password: "Admin password", login_note: "The password you set as ADMIN_PASSWORD in the .env file.", cancel: "Cancel",
  e401: "Wrong password.", e429: "Too many attempts. Wait a minute.", e503: "Set ADMIN_PASSWORD (8 characters or more) in .env and restart.", eother: "The server did not accept this. Try again.",
  events: "Events and errors", events_none: "No events yet.",
  positions_empty: "No open positions", positions_note: "Pending orders and positions appear here as soon as a paper account opens one.",
 
  history_empty: "No trades recorded", history_note: "Each closed paper trade is listed with its costs and reasons.",
  chart: "Price chart", chart_err: "The chart could not load. It will retry.",
  risk_title: "Risk limits", risk_note: "You can lower these values. The server refuses anything above the maximum.", max: "max",
  risk_per_trade_usdt: "Risk per trade (USDT)", max_open_positions: "Open positions", max_leverage: "Leverage (x)", max_margin_pct: "Margin per position (% of capital)",
  save: "Save", saved: "Saved.", api_title: "Bybit API", api_note: "Not needed. The test runs on Bybit's public prices, without an account. A Demo key would only be needed later, to send orders to Bybit's own Demo.", lang: "עברית",
};
type Key = keyof typeof en;
const he: Record<Key, string> = {
  b_fast: "הדגמה מהירה", fast_note: "תנאים קלים, רק כדי לראות את הבוט פועל. לא מלמד כלום על השיטה שלך.", r_time_exit: "עברה שעה",
  browser_only: "הבוט רץ רק כל עוד הדף הזה פתוח.", live_word: "בזמן אמת", equity_browser: "כסף וירטואלי על מחירים אמיתיים. החשבון הזה סוחר כש-Wyckoff ו-Swing מסכימים.", books_browser: "ארבעה חשבונות וירטואליים של 1,000 USDT שסוחרים במקביל. ההדגמה המהירה סוחרת הכי הרבה.", gate_browser: "Wyckoff ו-Swing חייבים להסכים. אחר כך בדיקת הסיכון קובעת גודל, או מסרבת. חדשות אי אפשר לקרוא מתוך דף.",
  paper: "כסף וירטואלי", equity: "שווי החשבון", equity_note: "כסף וירטואלי על מחירים אמיתיים. לפי הכלל שהגדרת: הסכמה של שלושת המנועים.", open_now: "פתוחות עכשיו", pf: "Profit factor", expect: "ממוצע לעסקה", fees: "עמלות", few: "פחות מ-30 עסקאות סגורות. מעט מדי כדי לדעת אם הכלל עובד.",
  test: "מבחן 30 יום", test_wait: "עוד לא התחיל. השעון מתחיל בלחיצה על הפעלה.", test_day: "יום", test_of: "מתוך", test_off: "זמן שהבוט היה כבוי", test_done: "תקופת המבחן הסתיימה. לא נפתחות עסקאות חדשות, ופוזיציות פתוחות מנוהלות עד הסוף.", hours: "שעות",
  books: "מה כל מנוע מוסיף", books_note: "ארבעה חשבונות וירטואליים של 1,000 USDT. רק הראשון פועל לפי הכלל שלך. האחרים להשוואה, כי הסכמה מלאה היא נדירה.",
  b_strict: "שלושתם מסכימים", b_no_news: "Wyckoff ו-Swing", b_wyckoff: "רק Wyckoff", b_swing: "רק Swing", account: "חשבון", all: "הכול",
  side: "כיוון", entry: "כניסה", now: "עכשיו", size: "גודל", lev: "מינוף", stopc: "סטופ", result: "תוצאה", exit: "יציאה", waiting_fill: "ממתין למילוי במחיר", opened: "נפתחה", closed: "נסגרה", why: "סיבת הסגירה", at_entry: "המנועים בכניסה",
  r_stop_loss: "Stop Loss", r_trailing_stop: "Trailing Stop", r_structure_change: "שינוי מבנה", r_emergency: "עצירת חירום", r_stop_while_offline: "סטופ, בזמן שהבוט היה כבוי",
  by_symbol: "לפי חוזה", by_market: "לפי מצב השוק ב-4H", unknown: "לא ידוע",
  sources: "מקורות", src_ok: "עובד", src_bad: "לא עונה", official: "רשמי", trust: "אמינות", market_wide: "כל השוק", rules_note: "הכותרות נקראות לפי כללים קבועים, בלי AI. לכיוון נדרשים שני מקורות בלתי תלויים או מקור רשמי.", news_wait: "עוד אין כותרות. הקריאה הראשונה לוקחת כדקה.", stories: "הידיעות שנספרו",
  n_relevant: "חדשות טריות על המטבע או על השוק", n_one_sided: "החדשות מצביעות לכיוון אחד", n_strong: "חזק מספיק", n_confirmed: "שני מקורות, או מקור רשמי", closed_news: "כותרות מ-24 השעות האחרונות", active: "פעיל", risk_ok: "בודק כל פקודה", agree: "מאשר. בחשבון הראשי נדרשים שלושת המנועים.",
  s_running_note: "סוחר בכסף וירטואלי.", s_paused_note: "אין עסקאות חדשות. פוזיציות פתוחות נשארות מוגנות.", confirm_em: "הפעולה סוגרת עכשיו את כל הפוזיציות הווירטואליות.",
  closed_swing: "נרות סגורים של 4H,‏ 1H,‏ 15M ו-5M", 
  s_trend_4h_LONG: "4H: מגמה עולה, או שינוי למגמה כזאת", s_trend_4h_SHORT: "4H: מגמה יורדת, או שינוי למגמה כזאת", s_structure_1h_LONG: "1H: שיאים ושפלים עולים", s_structure_1h_SHORT: "1H: שיאים ושפלים יורדים", s_room_LONG: "1H: יש מקום עד ההתנגדות הבאה", s_room_SHORT: "1H: יש מקום עד התמיכה הבאה", s_breakout_LONG: "15M: סגירה מעל התנגדות", s_breakout_SHORT: "15M: סגירה מתחת לתמיכה", s_retest_LONG: "15M: חזר לרמה והחזיק מעליה", s_retest_SHORT: "15M: חזר לרמה והחזיק מתחתיה", s_timing_LONG: "5M: דחיפה למעלה, לא רחוק מהרמה", s_timing_SHORT: "5M: דחיפה למטה, לא רחוק מהרמה",
  level: "הרמה שנפרצה", target: "המכשול הבא",
  f_bull: "עולה", f_bear: "יורד", f_turning_bull: "מתהפך למעלה", f_turning_bear: "מתהפך למטה", f_mixed: "מעורב",
  top10_note: "נבחרו לפי מחזור, מרווח, תנועה, עומק ספר הפקודות ואיכות הנתונים. מטבע חדש נכנס רק אם ניצח בבירור בשתי סריקות רצופות.",
  depth: "עומק (0.1%)", closed_only: "רק נרות סגורים של שעה", rules: "תנאים", checked: "חוזים שנבדקו", not_checked: "עוד לא נותח", unreliable: "הנתונים לא אמינים, לכן אין כיוון", unreliable_short: "אין נתונים אמינים",
  d_LONG: "Long", d_SHORT: "Short", d_NONE: "אין איתות", toward: "הכי קרוב ל-", no_range: "לא נמצא טווח מסחר.",
  support: "תמיכה", resistance: "התנגדות", invalid: "התבנית נכשלת מעבר ל-", pick: "בחר חוזה כדי לראות את התנאים שלו",
  c_trend_LONG: "ירידה לפני הטווח", c_trend_SHORT: "עלייה לפני הטווח", c_range_LONG: "טווח צבירה", c_range_SHORT: "טווח פיזור", c_false_break_LONG: "Spring מתחת לתמיכה", c_false_break_SHORT: "Upthrust מעל ההתנגדות", c_reentry_LONG: "סגירה חזרה בתוך הטווח", c_reentry_SHORT: "סגירה חזרה בתוך הטווח", c_volume_LONG: "נפח מאשר את ה-Spring", c_volume_SHORT: "נפח מאשר את ה-Upthrust", c_retest_LONG: "Retest שקט שמחזיק", c_retest_SHORT: "Retest שקט שלא מצליח לעלות", c_strength_LONG: "Sign of Strength", c_strength_SHORT: "Sign of Weakness", c_fresh_LONG: "האיתות טרי ועדיין מחזיק", c_fresh_SHORT: "האיתות טרי ועדיין מחזיק",
  e_false_break_LONG: "Spring", e_false_break_SHORT: "Upthrust", e_retest: "Retest", e_strength_LONG: "SOS", e_strength_SHORT: "SOW",
  dashboard: "לוח בקרה", positions: "פוזיציות", market: "ניתוח שוק", news: "חדשות", history: "היסטוריית עסקאות", settings: "הגדרות",
  short_dashboard: "ראשי", short_positions: "פוזיציות", short_market: "שוק", short_news: "חדשות", short_history: "היסטוריה", short_settings: "הגדרות",
  demo: "כסף וירטואלי בלבד", simulated: "נתוני בדיקה: המחירים האלה מומצאים ולא מגיעים מ-Bybit.",
  lost: "השרת לא עונה. ייתכן שהערכים על המסך ישנים.", loading: "מתחבר לשרת…",
  feed_test: "מקור בדיקה", feed_live: "Bybit בזמן אמת", feed_stale: "עיכוב בנתוני Bybit", feed_connecting: "מתחבר ל-Bybit", feed_down: "אין חיבור ל-Bybit",
  pnl: "רווח והפסד", ret: "תשואה", winrate: "אחוז הצלחה", drawdown: "ירידה מהשיא", trades: "עסקאות", 
  top10: "עשרת החוזים המובילים",
  symbol: "חוזה", price: "מחיר", change: "24 שעות", turnover: "מחזור 24 שעות", spread: "מרווח (bps)", funding: "Funding", score: "ציון", range: "טווח 24 שעות", waiting: "ממתין לנתוני שוק",
  gate: "מה צריך כדי לפתוח עסקה", gate_note: "שלושת המנועים חייבים להסכים על אותו כיוון. אחר כך בדיקת הסיכון קובעת גודל, או מסרבת.",
  wyckoff: "Wyckoff", swing: "Swing", newsE: "חדשות", risk: "בדיקת סיכון", not_built: "עוד לא נבנה", 
  bot: "הבוט", start: "הפעלה", pause: "השהיה", stop: "עצירה", emergency: "עצירת חירום", clear_emergency: "ביטול מצב חירום",
  s_running: "פועל", s_paused: "מושהה", s_stopped: "עצור", s_emergency: "עצירת חירום", s_offline: "תהליך הבוט לא פעיל", pending: "ממתין לאישור מהבוט",
  
  login: "כניסה", logout: "יציאה", password: "סיסמת מנהל", login_note: "הסיסמה שהגדרת בשורה ADMIN_PASSWORD בקובץ ‎.env.", cancel: "ביטול",
  e401: "הסיסמה שגויה.", e429: "יותר מדי ניסיונות. חכה דקה.", e503: "הגדר ADMIN_PASSWORD באורך 8 תווים לפחות בקובץ ‎.env והפעל מחדש.", eother: "השרת לא קיבל את הפעולה. נסה שוב.",
  events: "אירועים ושגיאות", events_none: "עוד אין אירועים.",
  positions_empty: "אין פוזיציות פתוחות", positions_note: "פקודות ממתינות ופוזיציות יופיעו כאן ברגע שחשבון וירטואלי יפתח אותן.",
 
  history_empty: "אין עסקאות רשומות", history_note: "כל עסקה וירטואלית שנסגרה תופיע כאן עם העלויות והסיבות שלה.",
  chart: "גרף מחיר", chart_err: "הגרף לא נטען. ייעשה ניסיון נוסף.",
  risk_title: "מגבלות סיכון", risk_note: "אפשר להוריד את הערכים. השרת דוחה כל ערך מעל המקסימום.", max: "מקסימום",
  risk_per_trade_usdt: "סיכון לעסקה (USDT)", max_open_positions: "פוזיציות פתוחות", max_leverage: "מינוף (x)", max_margin_pct: "Margin לפוזיציה (% מההון)",
  save: "שמירה", saved: "נשמר.", api_title: "חיבור API ל-Bybit", api_note: "לא נדרש. המבחן פועל על המחירים הציבוריים של Bybit, בלי חשבון. מפתח דמו יידרש רק אם בהמשך נרצה לשלוח פקודות לדמו של Bybit.", lang: "English",
};
const Ctx = createContext<{ t: (k: Key) => string; he: boolean; toggle: () => void }>(null!);
export const useT = () => useContext(Ctx);

export function LangProvider({ children }: { children: ReactNode }) {
  const [isHe, set] = useState(false);
  useEffect(() => { try { set(localStorage.getItem("lang") === "he"); } catch {} }, []);
  useEffect(() => { document.documentElement.lang = isHe ? "he" : "en"; document.documentElement.dir = isHe ? "rtl" : "ltr"; }, [isHe]);
  const toggle = () => { try { localStorage.setItem("lang", isHe ? "en" : "he"); } catch {} set(!isHe); };
  return <Ctx.Provider value={{ t: (k) => (isHe ? he : en)[k], he: isHe, toggle }}>{children}</Ctx.Provider>;
}
export type { Key };
