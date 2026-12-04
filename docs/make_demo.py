"""Build docs/demo.gif from two real mcp-ship-check reports (before and after a fix).

usage: python docs/make_demo.py before.txt after.txt docs/demo.gif "<fix caption>"
Needs Pillow and DejaVu Sans Mono. PASS lines are collapsed into a count; nothing is invented.
"""
import re
import sys
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
BG, FG, DIM = (22, 24, 29), (220, 223, 228), (120, 126, 138)
COL = {"PASS": (110, 200, 120), "WARN": (232, 190, 80), "FAIL": (235, 100, 100), "INFO": (110, 170, 220)}
W, H, PAD, LH, SIZE = 880, 300, 22, 24, 15


def condense(path):
    lines = open(path).read().splitlines()
    out, passes, i = [], 0, 0
    while i < len(lines):
        m = re.match(r"^(PASS|WARN|FAIL)\s+(.*)", lines[i])
        if m:
            if m.group(1) == "PASS":
                passes += 1
            else:
                out.append((m.group(1), m.group(2)))
                if i + 1 < len(lines) and lines[i + 1].startswith("      ") and not lines[i + 1].strip().startswith("fix:"):
                    out.append(("", (lambda t: t if len(t) <= 78 else t[:77] + "…")(lines[i + 1].strip())))
        elif lines[i].startswith("score"):
            score = lines[i]
        i += 1
    return passes, out, score


def frame(rows, f, fb):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for r, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse((PAD + r * 22, 12, PAD + r * 22 + 12, 24), fill=c)
    y = 42
    for kind, text in rows:
        if kind == "cmd":
            d.text((PAD, y), "$ ", font=fb, fill=COL["PASS"]); d.text((PAD + 22, y), text, font=f, fill=FG)
        elif kind == "note":
            d.text((PAD, y), text, font=f, fill=DIM)
        elif kind in COL:
            d.text((PAD, y), kind, font=fb, fill=COL[kind]); d.text((PAD + 62, y), text, font=f, fill=FG)
        elif kind == "score":
            d.text((PAD, y), text, font=fb, fill=COL["PASS"] if "grade A" in text else COL["WARN"])
        else:
            d.text((PAD + 62, y), text, font=f, fill=DIM)
        y += LH
    return im


def scene(cmd, passes, results, score, f, fb):
    frames = []
    for n in range(0, len(cmd) + 1, 3):
        frames.append((frame([("cmd", cmd[:n] + "▌")], f, fb), 60))
    base = [("cmd", cmd)]
    frames.append((frame(base, f, fb), 250))
    rows = list(base)
    rows.append(("PASS", f"{passes} checks passed"))
    frames.append((frame(rows, f, fb), 400))
    for kind, text in results:
        rows.append((kind, text))
        frames.append((frame(rows, f, fb), 350 if kind else 450))
    rows.append(("", ""))
    rows.append(("score", score))
    frames.append((frame(rows, f, fb), 2600))
    return frames, rows


def main(before, after, out, caption):
    f, fb = ImageFont.truetype(FONT, SIZE), ImageFont.truetype(BOLD, SIZE)
    p1, r1, s1 = condense(before)
    p2, r2, s2 = condense(after)
    a, _ = scene("mcp-ship-check versereel --live", p1, r1, s1, f, fb)
    b, _ = scene("mcp-ship-check versereel --live", p2, r2, s2, f, fb)
    mid = [(frame([("note", caption)], f, fb), 1800)]
    frames = a + mid + b
    imgs = [im.convert("P", palette=Image.ADAPTIVE, colors=32) for im, _ in frames]
    imgs[0].save(out, save_all=True, append_images=imgs[1:], duration=[d for _, d in frames], loop=0, optimize=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
