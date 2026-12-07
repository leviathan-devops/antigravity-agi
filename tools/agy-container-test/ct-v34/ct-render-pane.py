#!/usr/bin/env python3
"""ct-render-pane: render a `tmux capture-pane -p -e` capture (ANSI colours kept) to a real PNG.
usage: ct-render-pane.py <capture.ansi> <out.png>     prints: PNG <w>x<h> <bytes> <sha256>
Needs only python3 (stdlib) and ImageMagick `convert` with DejaVu Sans Mono. Exits non-zero with a NAMED reason, never a fake image."""
import hashlib, os, re, subprocess, sys, unicodedata
src, out = sys.argv[1], sys.argv[2]
CW, CH, FS, PAD = 10, 20, 16.6, 14          # 16.6 px DejaVu Sans Mono has a 10.0 px advance: columns stay on the grid
DFG, DBG = (212, 212, 212), (28, 28, 28)
BASE16 = [(0,0,0),(205,49,49),(13,188,121),(229,229,16),(36,114,200),(188,63,188),(17,168,205),(229,229,229),
          (102,102,102),(241,76,76),(35,209,139),(245,245,67),(59,142,234),(214,112,214),(41,184,219),(255,255,255)]
def c256(n):
    if n < 16: return BASE16[n]
    if n < 232:
        n -= 16; lv = [0,95,135,175,215,255]; return (lv[n//36], lv[(n//6)%6], lv[n%6])
    g = 8 + (n-232)*10; return (g,g,g)
def hx(c): return "#%02x%02x%02x" % c
try: raw = open(src, encoding="utf-8", errors="replace").read()
except OSError as e: sys.exit("CT_RENDER_NO_INPUT: %s" % e)
lines = raw.split("\n")
while lines and lines[-1].strip() == "": lines.pop()
if not lines: sys.exit("CT_RENDER_EMPTY_PANE: the capture holds no text")
TOK = re.compile(r"(\x1b\[[0-9;:]*m)|(\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b.)")
def width(ch):
    if unicodedata.combining(ch): return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
grid = []                                                   # rows of [(char, fg, bg, bold)] with one entry per column
for line in lines:
    fg, bg, bold, rev, dim = DFG, DBG, False, False, False; row = []; pos = 0
    for m in TOK.finditer(line):
        text = line[pos:m.start()]; pos = m.end()
        for ch in text:
            w = width(ch)
            if w == 0: continue
            f, b = (bg, fg) if rev else (fg, bg)
            if dim: f = tuple(int(c * 0.6) for c in f)
            row.append((ch, f, b, bold))
            if w == 2: row.append((" ", f, b, bold))
        if m.group(1):                                       # SGR
            ps = [p for p in re.split(r"[;:]", m.group(1)[2:-1]) if p != ""] or ["0"]; i = 0
            while i < len(ps):
                n = int(ps[i]) if ps[i].isdigit() else 0
                if n == 0: fg, bg, bold, rev, dim = DFG, DBG, False, False, False
                elif n == 1: bold = True
                elif n == 2: dim = True
                elif n == 22: bold, dim = False, False
                elif n == 7: rev = True
                elif n == 27: rev = False
                elif 30 <= n <= 37: fg = BASE16[n-30]
                elif 90 <= n <= 97: fg = BASE16[n-90+8]
                elif 40 <= n <= 47: bg = BASE16[n-40]
                elif 100 <= n <= 107: bg = BASE16[n-100+8]
                elif n == 39: fg = DFG
                elif n == 49: bg = DBG
                elif n in (38, 48) and i+1 < len(ps):
                    col = None
                    if ps[i+1] == "5" and i+2 < len(ps): col = c256(int(ps[i+2])); i += 2
                    elif ps[i+1] == "2" and i+4 < len(ps): col = (int(ps[i+2]), int(ps[i+3]), int(ps[i+4])); i += 4
                    if col is not None:
                        if n == 38: fg = col
                        else: bg = col
                i += 1
    for ch in line[pos:]:
        w = width(ch)
        if w == 0: continue
        f, b = (bg, fg) if rev else (fg, bg)
        if dim: f = tuple(int(c * 0.6) for c in f)
        row.append((ch, f, b, bold))
        if w == 2: row.append((" ", f, b, bold))
    grid.append(row)
cols = max(len(r) for r in grid); W = max(640, cols*CW + 2*PAD); H = max(120, len(grid)*CH + 2*PAD)
def runs(row):
    res = []; i = 0
    while i < len(row):
        j = i
        while j < len(row) and row[j][1:] == row[i][1:]: j += 1
        res.append((i, "".join(c[0] for c in row[i:j]), row[i][1], row[i][2], row[i][3])); i = j
    return res
def esc(t): return t.replace("\\", "\\\\").replace("%", "%%")
ops = []
for r, row in enumerate(grid):
    y = PAD + r*CH
    for col, text, f, b, bold in runs(row):
        x = PAD + col*CW
        if b != DBG: ops += ["-fill", hx(b), "-draw", "rectangle %d,%d %d,%d" % (x, y, x+len(text)*CW-1, y+CH-1)]
        if text.strip() == "": continue
        # ImageMagick -annotate drops leading whitespace and its advance drifts over a long run: place each WORD at its own column
        for m in re.finditer(r"\S+", text):
            wx = x + m.start() * CW; wt = m.group(0)
            if wt.startswith("@"): wt = " " + wt; wx -= CW      # a leading @ would be read as a file by convert
            ops += ["-font", "DejaVu-Sans-Mono-Bold" if bold else "DejaVu-Sans-Mono", "-fill", hx(f), "-annotate", "+%d+%d" % (wx, y + 1), esc(wt)]
base = ["convert", "-size", "%dx%d" % (W, H), "xc:%s" % hx(DBG), "-pointsize", str(FS), "-gravity", "NorthWest"]
# one pass when it fits comfortably in the argument limit, else several passes onto the same file
CHUNK = 4000; first = True; k = 0
while k < len(ops) or first:
    part = ops[k:k+CHUNK]
    # never split between an option and its value: ops are emitted in pairs/triples, so cut at an option boundary
    while part and len(ops) > k+len(part) and not ops[k+len(part)].startswith("-"): part.pop()
    cmd = (base if first else ["convert", out, "-pointsize", str(FS), "-gravity", "NorthWest"]) + part + ["PNG24:" + out]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0: sys.exit("CT_RENDER_CONVERT_FAILED(exit %d): %s" % (p.returncode, (p.stderr or p.stdout)[:300]))
    first = False; k += max(len(part), 1)
    if not part: break
data = open(out, "rb").read()
if data[:8] != b"\x89PNG\r\n\x1a\n": sys.exit("CT_RENDER_NOT_A_PNG: output does not carry the PNG magic")
print("PNG %dx%d %d %s" % (W, H, len(data), hashlib.sha256(data).hexdigest()))
