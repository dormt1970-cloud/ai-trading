"use client";
import { useState } from "react";
import { useT } from "@/lib/i18n";
import { send, useLive } from "@/lib/live";

export function LoginPage() {
  const { t, toggle } = useT();
  const { checkAdmin } = useLive();
  const [err, setErr] = useState(0), [busy, setBusy] = useState(false);
  return <main className="min-h-dvh grid place-items-center p-4">
    <form className="panel p-6 w-full max-w-sm" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true);
      const code = await send("/api/auth/login", "POST", { password: new FormData(e.currentTarget).get("password") });
      setBusy(false);
      if (code === 200) await checkAdmin(); else setErr(code || 1);
    }}>
      <div className="flex justify-between items-center mb-4"><h1 className="text-2xl font-semibold">AI Trading</h1><button type="button" className="btn" onClick={toggle}>{t("lang")}</button></div>
      <label htmlFor="password" className="block mb-1">{t("password")}</label>
      <input id="password" name="password" type="password" autoComplete="current-password" required className="field" />
      <p className="text-dim mt-2">{t("login_note")}</p>
      <p role="alert" className="text-down min-h-6 my-2">{err ? t(err === 401 ? "e401" : err === 429 ? "e429" : err === 503 ? "e503" : "eother") : ""}</p>
      <button className="btn w-full !bg-ice text-bg" disabled={busy}>{t("login")}</button>
    </form>
  </main>;
}
