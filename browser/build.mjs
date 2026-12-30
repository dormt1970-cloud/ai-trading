// Builds the page into ../docs, which GitHub Pages serves. Run `npm run build` in ../frontend first (for the CSS).
import { build } from "esbuild";
import fs from "node:fs";
import path from "node:path";
const here = import.meta.dirname, F = path.join(here, "../frontend"), B = path.join(here, "../backend"), out = path.join(here, "../docs");
await build({ entryPoints: [here + "/main.tsx"], bundle: true, format: "esm", target: "es2022", jsx: "automatic", outfile: out + "/app.js", minify: true, legalComments: "eof", nodePaths: [F + "/node_modules"], define: { "process.env.NODE_ENV": '"production"', "process.env.NEXT_PUBLIC_WS_URL": '"x"' },
  plugins: [{ name: "swap", setup(b) {
    for (const [f, to] of [[/^next\/link$/, "link.tsx"], [/^next\/navigation$/, "nav.tsx"], [/\.\/Login$/, "login.tsx"]]) b.onResolve({ filter: f }, () => ({ path: path.join(here, to) }));
    b.onResolve({ filter: /^@\// }, (a) => b.resolve("./" + a.path.slice(2), { resolveDir: F, kind: a.kind }));
  } }] });
const css = F + "/.next/static/chunks/";
fs.writeFileSync(out + "/app.css", fs.readdirSync(css).filter((f) => f.endsWith(".css")).map((f) => fs.readFileSync(css + f, "utf8")).join("\n").replace(/@font-face\s*{[^}]*}/g, ""));
const py = { "bot.py": here + "/bot.py", "execution_stats.py": B + "/execution/stats.py", "market/__init__.py": B + "/market/__init__.py" };
for (const f of ["market/base.py", "market/universe.py", "risk/__init__.py", "strategies/__init__.py", "strategies/books.py", "strategies/wyckoff.py", "strategies/swing.py"]) py[f] = B + "/" + f;
fs.writeFileSync(out + "/python.json", JSON.stringify(Object.fromEntries(Object.entries(py).map(([k, v]) => [k, fs.readFileSync(v, "utf8")]))));
for (const f of ["index.html", "worker.js"]) fs.copyFileSync(path.join(here, f), path.join(out, f));
fs.writeFileSync(out + "/.nojekyll", "");
