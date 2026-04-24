from __future__ import annotations

import html
import re
from pathlib import Path


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{
      --ink: #202124;
      --muted: #5f6368;
      --line: #dadce0;
      --paper: #ffffff;
      --wash: #f6f8fa;
      --accent: #0b6b5f;
      --accent-soft: #e4f2ef;
    }}
    body {{
      margin: 0;
      background: var(--wash);
      color: var(--ink);
      font-family: "Segoe UI", "Microsoft YaHei", "Noto Sans SC", Arial, sans-serif;
      line-height: 1.65;
    }}
    main {{
      max-width: 1040px;
      margin: 0 auto;
      padding: 40px 22px 72px;
      background: var(--paper);
      min-height: 100vh;
      box-shadow: 0 1px 18px rgba(32, 33, 36, 0.08);
    }}
    h1, h2, h3 {{
      font-family: "Aptos", "Segoe UI", sans-serif;
      letter-spacing: 0;
      line-height: 1.24;
    }}
    h1 {{ font-size: 30px; margin: 0 0 18px; }}
    h2 {{ font-size: 22px; margin: 34px 0 12px; border-top: 1px solid var(--line); padding-top: 22px; }}
    h3 {{ font-size: 17px; margin: 24px 0 8px; }}
    a {{ color: var(--accent); }}
    code {{
      background: var(--accent-soft);
      border-radius: 4px;
      padding: 2px 5px;
      font-family: "Cascadia Code", Consolas, monospace;
      font-size: 0.92em;
    }}
    pre {{
      background: #111827;
      color: #f9fafb;
      padding: 16px;
      overflow-x: auto;
      border-radius: 6px;
    }}
    pre code {{ background: transparent; color: inherit; padding: 0; }}
    blockquote {{
      margin: 18px 0;
      padding: 10px 18px;
      border-left: 4px solid var(--accent);
      color: var(--muted);
      background: var(--accent-soft);
    }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0 22px; font-size: 14px; display: block; overflow-x: auto; }}
    th, td {{ border: 1px solid var(--line); padding: 8px 10px; vertical-align: top; min-width: 110px; }}
    th {{ background: var(--wash); }}
    li {{ margin: 5px 0; }}
    p {{ margin: 10px 0; }}
    figure.evidence-figure, figure {{
      margin: 18px 0 22px;
    }}
    figure img {{
      display: block;
      max-width: 100%;
      height: auto;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
    }}
    figcaption, .table-caption {{
      color: var(--muted);
      font-size: 13px;
      line-height: 1.5;
      margin-top: 8px;
    }}
    .table-caption {{
      margin: 14px 0 8px;
      font-weight: 600;
      color: #3f4542;
    }}
  </style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def markdown_to_html(markdown: str, title: str = "AI Paper Agent") -> str:
    blocks = markdown.split("\n")
    output: list[str] = []
    in_list = False
    in_code = False
    code_lines: list[str] = []
    for line in blocks:
        if line.startswith("```"):
            if not in_code:
                in_code = True
                code_lines = []
            else:
                output.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
                in_code = False
            continue
        if in_code:
            code_lines.append(line)
            continue
        if line.startswith("- "):
            if not in_list:
                output.append("<ul>")
                in_list = True
            output.append("<li>" + _inline(line[2:]) + "</li>")
            continue
        if in_list:
            output.append("</ul>")
            in_list = False
        if not line.strip():
            continue
        if line.startswith("# "):
            output.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.startswith("## "):
            output.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("### "):
            output.append(f"<h3>{_inline(line[4:])}</h3>")
        elif _is_raw_html(line):
            output.append(line)
        elif line.startswith("![](") or line.startswith("!["):
            output.append(_image(line))
        elif line.startswith("> "):
            output.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
        else:
            output.append(f"<p>{_inline(line)}</p>")
    if in_list:
        output.append("</ul>")
    return HTML_TEMPLATE.format(title=html.escape(title), body="\n".join(output))


def write_html_from_markdown(markdown_path: Path, output_path: Path | None = None) -> Path:
    markdown = markdown_path.read_text(encoding="utf-8", errors="ignore")
    title = _first_title(markdown) or markdown_path.stem
    output = output_path or markdown_path.with_suffix(".html")
    output.write_text(markdown_to_html(markdown, title), encoding="utf-8")
    return output


def _inline(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escaped)
    return escaped


def _image(text: str) -> str:
    match = re.match(r"!\[(.*?)\]\(([^)]+)\)", text)
    if not match:
        return f"<p>{_inline(text)}</p>"
    alt = html.escape(match.group(1) or "figure")
    src = html.escape(match.group(2))
    return f'<figure><img src="{src}" alt="{alt}"><figcaption>{alt}</figcaption></figure>'


def _is_raw_html(line: str) -> bool:
    stripped = line.lstrip().lower()
    return stripped.startswith(("<table", "</table", "<tr", "</tr", "<td", "</td", "<th", "</th", "<figure", "</figure", "<img", "<figcaption", "</figcaption", "<p class="))


def _first_title(markdown: str) -> str:
    for line in markdown.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""
