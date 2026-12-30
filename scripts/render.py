"""Assemble local UI resources with the Python standard library."""

import argparse
import json
from pathlib import Path
import re
import shutil


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
XTERM = ROOT / "third_party" / "xterm"
CSS = ("base.css", "home.css", "controls.css", "gpu.css", "term.css", "live.css", "appearance.css", "activity.css")
JS = ("core.js", "gpu.js", "term.js", "activity.js", "work.js")


def render(destination):
    styles = "\n".join((UI / name).read_text(encoding="utf-8") for name in CSS)
    scripts = "\n;\n".join((UI / name).read_text(encoding="utf-8") for name in JS)
    icons = json.loads((UI / "icons.json").read_text(encoding="utf-8"))
    if not isinstance(icons, dict) or not icons or not all(isinstance(v, str) for v in icons.values()):
        raise ValueError("Expected SVG strings in ui/icons.json")
    icon_set = json.dumps(icons, ensure_ascii=False, separators=(",", ":"))
    logo = json.dumps((UI / "logo.svg").read_text(encoding="utf-8").strip())
    branding = (UI / "workspace-brand.js").read_text(encoding="utf-8").replace("__UC_LOGO__", logo)
    script = f"'use strict';\nconst ICON_SET={icon_set};\nconst UC_LOGO={logo};\n{scripts}\n;UC.init();"
    script = re.sub(r"</script", lambda match: match[0].replace("/", r"\/"),
                    script, flags=re.IGNORECASE)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Unify Coding</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/terminal.css">
<style>{styles}</style>
</head>
<body>
<div id="uc">
  <aside id="rail"></aside>
  <header id="tools"></header>
  <div id="workarea"><p style="margin:48px">正在读取工作区…</p></div>
  <div id="rooms" hidden></div>
  <footer id="status"></footer>
</div>
<div id="mask" hidden>
  <section id="modal" tabindex="-1" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
    <div class="uc-modal-head">
      <span id="modalTitle"></span>
      <button id="dismiss" class="iconbtn" aria-label="关闭"></button>
    </div>
    <div id="modalBody" class="uc-modal-body"></div>
  </section>
</div>
<div id="uc-toast" role="status" hidden></div>
<script src="/terminal.js"></script>
<script nonce="__UC_NONCE__">{script}</script>
</body>
</html>
"""
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "index.html").write_text(html, encoding="utf-8")
    (destination / "workspace-brand.js").write_text(branding, encoding="utf-8")
    for suffix in ("js", "css"):
        shutil.copyfile(XTERM / f"xterm.{suffix}", destination / f"terminal.{suffix}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT / "build")
    render(parser.parse_args().directory)
