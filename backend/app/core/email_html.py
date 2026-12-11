"""The HTML look of every OpalPOS email, made from its plain-text body (which is sent alongside).

Emails are written as plain text with a few conventions, and this turns them into the app's theme:
- a paragraph that is only an indented link ("  https://...") becomes a button;
- a line ending in ":" followed by indented lines ("  1. ...") becomes a titled list;
- a line ending in ":" followed by "- Label: value" lines becomes a details card;
- "Your ... code: 123456" in the subject shows the code large at the top;
- other links become clickable. Everything else is escaped.

Inline styles and tables only: that is what Gmail, Outlook and phone mail apps all render.
"""

import html
import re
from datetime import UTC, datetime

from app.core.config import get_settings

NAVY = "#1d2144"
ACCENT = "#3056d3"
ACCENT_2 = "#4f74f0"
TEXT = "#475069"
MUTED = "#8a93a8"
PAGE = "#f3f5fb"
LINE = "#e6e9f2"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

URL = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)]")
CODE_IN_SUBJECT = re.compile(r"code:\s*([0-9]{6})\b", re.IGNORECASE)


def _button_label(url: str) -> str:
    if "/set-password" in url:
        return "Set your password"
    if "/reset-password" in url or "/forgot-password" in url:
        return "Reset your password"
    if "/settings/plan" in url:
        return "Choose a plan"
    if "/support" in url:
        return "View the reply"
    if "/admin" in url:
        return "Open OpalPOS Admin"
    if url.rstrip("/").endswith("/login") or "://app." not in url and "localhost" not in url:
        return "Log in to OpalPOS"
    return "Open OpalPOS"


def _inline(text: str) -> str:
    """Escape a line and make its links clickable."""
    out, last = [], 0
    for match in URL.finditer(text):
        out.append(html.escape(text[last : match.start()]))
        url = match.group(0)
        out.append(
            f'<a href="{html.escape(url, quote=True)}" style="color:{ACCENT};text-decoration:underline;">'
            f"{html.escape(url)}</a>"
        )
        last = match.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def _button(url: str) -> str:
    href = html.escape(url, quote=True)
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:8px 0 22px;">'
        f'<tr><td style="border-radius:12px;background:{ACCENT};">'
        f'<a href="{href}" style="display:inline-block;padding:13px 26px;font-family:{FONT};font-size:15px;'
        f'font-weight:600;color:#ffffff;text-decoration:none;border-radius:12px;">{_button_label(url)}</a>'
        "</td></tr></table>"
    )


def _list(title: str, items: list[str]) -> str:
    rows = []
    for item in items:
        text = item.strip()
        number = re.match(r"^(\d+)\.\s+(.*)$", text)
        if number:
            badge = (
                f'<td width="28" valign="top" style="padding:6px 0;"><div style="width:22px;height:22px;'
                f"border-radius:11px;background:#e9eefc;color:{ACCENT};font-size:12px;font-weight:700;"
                f'line-height:22px;text-align:center;">{number.group(1)}</div></td>'
            )
            text = number.group(2)
        else:
            badge = '<td width="28"></td>'
        rows.append(
            f'<tr>{badge}<td style="padding:7px 0;font-family:{FONT};font-size:14px;line-height:1.5;'
            f'color:{TEXT};">{_inline(text)}</td></tr>'
        )
    return (
        f'<div style="margin:6px 0 20px;padding:16px 18px;border:1px solid {LINE};border-radius:14px;'
        f'background:#fafbfe;"><p style="margin:0 0 6px;font-family:{FONT};font-size:13px;font-weight:700;'
        f'letter-spacing:.02em;color:{NAVY};">{_inline(title)}</p>'
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">{"".join(rows)}'
        "</table></div>"
    )


def _details(title: str, rows: list[str]) -> str:
    cells = []
    for row in rows:
        label, _, value = row.strip()[2:].partition(": ")
        cells.append(
            f'<tr><td style="padding:9px 0;border-top:1px solid {LINE};font-family:{FONT};font-size:13px;'
            f'color:{MUTED};width:38%;vertical-align:top;">{html.escape(label)}</td>'
            f'<td style="padding:9px 0;border-top:1px solid {LINE};font-family:{FONT};font-size:14px;'
            f'font-weight:600;color:{NAVY};word-break:break-word;">{_inline(value)}</td></tr>'
        )
    return (
        f'<div style="margin:6px 0 20px;padding:14px 18px 6px;border:1px solid {LINE};border-radius:14px;">'
        f'<p style="margin:0 0 8px;font-family:{FONT};font-size:13px;font-weight:700;color:{NAVY};">'
        f"{_inline(title)}</p>"
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">{"".join(cells)}'
        "</table></div>"
    )


def _paragraph(lines: list[str]) -> str:
    return (
        f'<p style="margin:0 0 16px;font-family:{FONT};font-size:15px;line-height:1.6;color:{TEXT};">'
        + "<br>".join(_inline(line.strip()) for line in lines)
        + "</p>"
    )


def _block(lines: list[str]) -> str:
    if len(lines) == 1 and lines[0].startswith("  ") and URL.fullmatch(lines[0].strip()):
        return _button(lines[0].strip())
    if (
        len(lines) > 1
        and lines[0].rstrip().endswith(":")
        and all(line.startswith("- ") and ": " in line for line in lines[1:])
    ):
        return _details(lines[0].rstrip(":"), lines[1:])
    if (
        len(lines) > 1
        and lines[0].rstrip().endswith(":")
        and all(line.startswith("  ") for line in lines[1:])
    ):
        # Lines indented deeper belong to the item above ("     (you can also use ...)").
        items: list[str] = []
        for line in lines[1:]:
            if line.startswith("   ") and items:
                items[-1] += " " + line.strip()
            else:
                items.append(line)
        return _list(lines[0].rstrip(":"), items)
    return _paragraph(lines)


def _code_box(code: str) -> str:
    return (
        f'<div style="margin:4px 0 22px;padding:18px;border-radius:14px;background:#eef2ff;text-align:center;">'
        f'<div style="font-family:{FONT};font-size:12px;font-weight:600;color:{MUTED};letter-spacing:.08em;'
        f'text-transform:uppercase;">Your code</div>'
        f'<div style="margin-top:6px;font-family:Menlo,Consolas,monospace;font-size:32px;font-weight:700;'
        f'letter-spacing:.3em;color:{NAVY};user-select:all;-webkit-user-select:all;">{code}</div>'
        f'<div style="margin-top:6px;font-family:{FONT};font-size:12px;color:{MUTED};">'
        "Tap the code to select it, then copy.</div></div>"
    )


def render(subject: str, body: str) -> str:
    blocks: list[list[str]] = [[]]
    for line in body.replace("\r\n", "\n").split("\n"):
        if line.strip():
            blocks[-1].append(line)
        elif blocks[-1]:
            blocks.append([])
    parts = [_block(b) for b in blocks if b]
    code = CODE_IN_SUBJECT.search(subject)
    if code:
        # The code goes just before the first button (after the greeting and the explanation).
        first_button = next((i for i, part in enumerate(parts) if part.startswith("<table")), len(parts))
        parts.insert(first_button, _code_box(code.group(1)))
    content = "".join(parts)
    title = html.escape(subject)
    app = html.escape(get_settings().app_url, quote=True)
    year = datetime.now(UTC).year
    preheader = html.escape(" ".join(body.split())[:140])
    logo = (
        f'<td style="width:34px;height:34px;border-radius:10px;background:{ACCENT_2};'
        f"background-image:linear-gradient(135deg,{ACCENT_2},{ACCENT});text-align:center;"
        f'color:#ffffff;font-size:17px;line-height:34px;">&#9670;</td>'
        f'<td style="padding-left:10px;font-family:{FONT};font-size:19px;font-weight:700;color:#ffffff;">'
        f'Opal<span style="color:#8fa6ff;">POS</span></td>'
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{title}</title></head>
<body style="margin:0;padding:0;background:{PAGE};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{preheader}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{PAGE};">
<tr><td align="center" style="padding:28px 14px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px;">
<tr><td style="background:{NAVY};border-radius:18px 18px 0 0;padding:20px 28px;border-bottom:3px solid {ACCENT};">
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>{logo}</tr></table>
</td></tr>
<tr><td style="background:#ffffff;border-radius:0 0 18px 18px;padding:30px 28px 14px;border:1px solid {LINE};border-top:0;">
<h1 style="margin:0 0 18px;font-family:{FONT};font-size:21px;line-height:1.35;font-weight:700;color:{NAVY};">{title}</h1>
{content}
</td></tr>
<tr><td align="center" style="padding:22px 12px 0;font-family:{FONT};font-size:13px;line-height:1.6;">
<a href="{app}/login" style="color:{ACCENT};text-decoration:none;font-weight:600;">Log in</a>
<span style="color:{LINE};">&nbsp;&nbsp;|&nbsp;&nbsp;</span>
<a href="{app}/support" style="color:{ACCENT};text-decoration:none;font-weight:600;">Help &amp; support</a>
<span style="color:{LINE};">&nbsp;&nbsp;|&nbsp;&nbsp;</span>
<a href="{app}/forgot-password" style="color:{ACCENT};text-decoration:none;font-weight:600;">Forgot password</a>
</td></tr>
<tr><td align="center" style="padding:10px 12px 0;font-family:{FONT};font-size:12px;line-height:1.6;color:{MUTED};">
<strong style="color:{NAVY};">OpalPOS</strong> &middot; Point of sale for smoke &amp; vape shops<br>
You got this email because of your OpalPOS account. This mailbox isn't read, so please don't reply.<br>
&copy; {year} OpalPOS. All rights reserved.
</td></tr>
</table></td></tr></table>
</body></html>"""
