from html import escape
from pathlib import Path
import re
import shutil

import bleach
import markdown2

CSS = """
:root{color:#142d23;background:#eef4ef;font:15px/1.58 system-ui,sans-serif}
body{margin:0;padding:32px}main{max-width:980px;margin:auto;background:white;border:1px solid #c9d9d0;padding:36px;border-radius:18px}
header{border-bottom:2px solid #408065;padding-bottom:12px;margin-bottom:25px}h1{margin:0;font-size:2.1rem}h2{color:#235944;margin-top:1.8em}
a{color:#136344;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:.88rem;table-layout:fixed}
th,td{border:1px solid #bfd4c8;padding:8px;vertical-align:top;overflow-wrap:anywhere}th{background:#e3f1e8}
small{color:#52695d}section li{margin:.35em 0}strong{color:#204f3b}code{overflow-wrap:anywhere}
.confidence{display:inline-block;padding:1px 6px;border-radius:5px;font-weight:700;font-size:.8em}.high{background:#d6edda}.medium{background:#f5e8bd}.low{background:#f6dbd5}
.metrics{margin:24px 0;padding:0 14px 14px;border:1px solid #c9d9d0;border-radius:8px}.metric-track{margin:4px 0;height:7px;background:#e5eee8;border-radius:4px;overflow:hidden}.metric-value{display:block;background:#529767;height:100%}.metric-value.negative{background:#a35e4c}
@media(max-width:600px){body{padding:12px}main{padding:16px}}@media print{body{padding:0;background:white}main{border:0;padding:0;border-radius:0}h2{break-after:avoid}tr{break-inside:avoid}thead{display:table-header-group}}
"""
TAGS = {
    "a", "blockquote", "br", "code", "em", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
    "li", "ol", "p", "pre", "strong", "table", "tbody", "td", "th", "thead", "tr", "ul",
}


def report_html(report: dict) -> str:
    body = bleach.clean(markdown2.markdown(report["report_content"], extras=["tables"]), tags=TAGS,
                        attributes={"a": ["href", "title"]}, protocols={"http", "https"}, strip=True)
    body = re.sub(r"<strong>(High|Medium|Low)</strong>", lambda match: f'<span class="confidence {match[1].lower()}">{match[1]}</span>', body)
    entries = []
    for source in report.get("sources", []):
        number = int(source["id"])
        title = escape(source["title"])
        url = source.get("url", "")
        label = f'<a href="{escape(url, quote=True)}">{title}</a>' if url.startswith(("https://", "http://")) else title
        published = f' <small>{escape(source["date"])}</small>' if source.get("date") else ""
        entries.append(f'<li id="source-{number}">[{number}] {label}{published}</li>')
    source_list = f"<section><h2>Sources</h2><ol>{''.join(entries)}</ol></section>" if entries else ""
    charts = metric_html(report)
    topic = escape(report["topic"])
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">"""
        f"<title>{topic}</title><style>{CSS}</style></head><body><main>"
        f"<header><small>SIGNAL MARKET RESEARCH</small><h1>{topic}</h1></header>{body}{charts}{source_list}</main></body></html>"
    )


def metric_html(report: dict) -> str:
    groups = {}
    known = {int(item["id"]): item for item in report.get("sources", [])}
    for item in report.get("metrics", []):
        groups.setdefault((item["series"], item["unit"]), []).append(item)
    charts = []
    for (series, unit), points in groups.items():
        maximum = max(1, *(abs(point["value"]) for point in points))
        rows = []
        for point in points:
            amount = point["value"]
            links = []
            for number in point["source_ids"]:
                url = known.get(number, {}).get("url") or ""
                target = url if url.startswith(("https://", "http://")) else f"#source-{int(number)}"
                links.append(f'<a href="{escape(target, quote=True)}">[{int(number)}]</a>')
            width = 100 * abs(amount) / maximum
            direction = " negative" if amount < 0 else ""
            rows.append(f'<li>{escape(point["label"])}: {amount:g} {escape(unit)} {" ".join(links)}'
                        f'<div class="metric-track"><span class="metric-value{direction}" style="width:{width:.2f}%"></span></div></li>')
        charts.append(f'<section class="metrics"><h2>{escape(series)}</h2><ul>{"".join(rows)}</ul></section>')
    return "".join(charts)


def report_markdown(report: dict, brief: bool = False) -> str:
    if brief:
        text = report.get("executive_brief", "")
        if not text:
            match = re.search(r"(?im)^#{1,6}\s+Executive Summary\s*$([\s\S]*?)(?=^#{1,6}\s|\Z)", report["report_content"])
            text = match[1].strip() if match else report["report_content"].split("\n\n", 3)[-1][:1200]
        text = f"# {report['topic']}\n\n## Executive brief\n\n{text}"
    else:
        text = report["report_content"]
    if report.get("sources"):
        items = [f"- [{source['id']}] {source['title']}" + (f" — {source['url']}" if source.get("url") else "")
                 for source in report["sources"]]
        text += "\n\n## Sources\n\n" + "\n".join(items)
    return text


def html_pdf(report: dict) -> bytes:
    from playwright.sync_api import sync_playwright

    paths = (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    )
    executable = next((str(path) for path in paths if path.is_file()), None) or shutil.which("chromium")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True)
        try:
            page = browser.new_page(java_script_enabled=False)
            page.route("**/*", lambda route: route.abort())
            page.set_content(report_html(report), wait_until="load", timeout=15_000)
            return page.pdf(format="A4", print_background=True, margin={"top": "16mm", "bottom": "17mm", "left": "14mm", "right": "14mm"})
        finally:
            browser.close()
