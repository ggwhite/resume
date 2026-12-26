#!/usr/bin/env python3
"""Regenerate the link-preview images (og:image), public/og.{en,zh-tw}.png.

    npm run og

Draws one 1200x630 card per language with Chromium (Playwright). The words are the hero's own:
keep them in step with site.hero in src/data/.
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "node_modules/@fontsource-variable"
CARDS = {
    "en": ("White Chang", "Senior Backend Engineer", "Go · Java · Lua · Taipei, Taiwan",
           ["~15 years of backend engineering", "8 platforms containerized, no rollback", "go-masker, 130+ GitHub stars"]),
    "zh-tw": ("張育誠", "資深後端工程師", "Go · Java · Lua · 台灣台北",
              ["約 15 年後端開發", "8 個平台搬進容器，沒有 rollback", "開源 go-masker：GitHub 130+ stars"]),
}
CSS = f"""
@font-face {{ font-family: D; font-weight: 200 800; src: url('file://{FONTS}/bricolage-grotesque/files/bricolage-grotesque-latin-wght-normal.woff2'); }}
@font-face {{ font-family: M; font-weight: 100 800; src: url('file://{FONTS}/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2'); }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ width: 1200px; height: 630px; padding: 64px 84px; color: #f4f1ea; font-family: D, 'PingFang TC', sans-serif;
  display: flex; flex-direction: column; justify-content: space-between;
  background: radial-gradient(760px 480px at 92% 8%, rgba(100,102,255,.4), transparent 70%), radial-gradient(700px 460px at 4% 100%, rgba(255,77,158,.26), transparent 70%), #07070c; }}
h1 {{ width: fit-content; font-size: 118px; line-height: 1.05; font-weight: 800; background: linear-gradient(90deg, #6f71ff, #ff4d9e 55%, #ffb84d); -webkit-background-clip: text; color: transparent; }}
h2 {{ margin-top: 6px; font-size: 52px; font-weight: 700; }}
p {{ margin-top: 18px; font: 500 27px M, 'PingFang TC', monospace; color: #b8b5c3; }}
ul {{ padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 14px; }}
li {{ padding: 12px 22px; border: 1.5px solid rgba(244,241,234,.3); border-radius: 99px; font-size: 25px; font-weight: 600; background: rgba(16,15,24,.7); }}
"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.goto((ROOT / "index.html").as_uri())  # a file:// page may load the file:// fonts
        for locale, (name, role, line, chips) in CARDS.items():
            items = "".join(f"<li>{c}</li>" for c in chips)
            page.set_content(f"<style>{CSS}</style><div><h1>{name}</h1><h2>{role}</h2><p>{line}</p></div><ul>{items}</ul>")
            page.evaluate("document.fonts.ready")
            out = ROOT / "public" / f"og.{locale}.png"
            page.screenshot(path=str(out))
            print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} kB")
        browser.close()


if __name__ == "__main__":
    main()
