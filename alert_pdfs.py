"""CDSCO monthly "Drug Alert" lists (PDF tables, 2013 on) as one record per failed sample.

The PDF text (pdftotext -layout, or tesseract for scans) is in data/text/<tag>/<num_id>.txt.gz (tools/pdf_text.py).
The functions are pure; main() reads the files and writes the rows of the lists before 2019 (no JSON for them), one file
per list month (GitHub Actions: text.yml, job "tables"):
  python alert_pdfs.py data/nsq-pdf
"""
import bisect
import gzip
import itertools
import json
import re
import sys
from pathlib import Path

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_MONTH = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"


def is_monthly_list(title):
    """A monthly list of samples (NSQ / spurious), not a single-product, device or diagnostic alert."""
    if re.search(r"devices? alert|diagnostic|\bivd\b|in-vitro|alert on|alert_|availability|theft", title, re.I):
        return False
    if not re.search(rf"\b(?:{_MONTH})\b|\bmonth\b", title, re.I):
        return False
    return bool(re.search(r"\balerts?\b|^list of (?:drugs|spurious)|^nsq\b", title, re.I))


def list_month(title, release):
    """'YYYY-MM' the list is for: the title's month (and year), else the month before the release."""
    y, m = int(release[:4]), int(release[5:7])
    mm = re.search(rf"\b({_MONTH})\b", title, re.I)
    if not mm:
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
        return f"{y:04d}-{m:02d}"
    month = MONTHS[mm.group(1)[:3].lower()]
    yy = re.search(r"\b(20\d\d)\b", title[mm.end():]) or re.search(r"\b(20\d\d)\b", title)
    year = int(yy.group(1)) if yy else (y if month <= m else y - 1)
    return f"{year:04d}-{month:02d}"


# A row starts with its serial number in the first column: "1.", " 2 ", "3)", "21.." (then two spaces, or "." and a space).
_SERIAL = re.compile(r"^( {0,12})(\d{1,3})(?:[.)]\.?(?: +|$)| {2,}|$)")
_SECTION = re.compile(r"^\s*[A-H][.)]\s+(.{0,120}?\b(?:laborator|labs?\b).*)$", re.I)
_TITLE = re.compile(r"for the month of|alert for the month|quality\s*/\s*spurious|^\s*annexure\s*$|^\s*page\s*\d+(\s*of\s*\d+)?\s*$"
                    r"|^\s*\d+\s*\|\s*p\s*a\s*g\s*e", re.I)
_END = re.compile(r"^\s{0,4}(?:note\s*[:\-]|n\.\s?b\.|not of standard quality \(nsq\) drugs|the drugs that fail)", re.I)
_ANCHOR = re.compile(r"^\s{0,8}(?:S\.?\s?No|S\.?\s?N\b|Sl\.?|Sr\.?|S\.)(?!\w)", re.I)
# Words of the table headers; a header line holds only these words or pieces of them ("Manufactu", "ring Date").
_HEADER_WORDS = ("serial number name drugs medical devices cosmetics product vaccine batch date manufacturing manufactured "
                 "manufacturer expiry reasons failure with report reported form drawn from sample received declared result "
                 "cdsco laboratory laboratories state zone remarks firms reply response sales outlets address details mfg nsq and for the")
# Inside the "Batch No./Date of Manufacture/Date of Expiry/Manufactured By" cell.
_MARKS = [
    ("batch_no", r"batch\s*no\b\.?|b\.\s?no\b\.?|b\.no\b\.?|batch\b"),
    ("manufacturing_date", r"d\s?/\s?mfg\b\.?|mfg\.?\s*dt\b\.?|mfgdt\b|d\s?/\s?m\b|mfg\.?\s*date\b|date of mfg\b\.?|m\s?/\s?d\b"
                           r"|mfd\.?\s*(?:dt|date)\b\.?"),
    ("expiry_date", r"d\s?/\s?exp\b\.?|exp\.?\s*dt\b\.?|expdt\b|d\s?/\s?e\b|exp\.?\s*date\b|date of exp\w*\b\.?|e\s?/\s?d\b"),
    ("manufactured_by", r"mfd\.?\s*by\b\.?|mfg\.?\s*by\b\.?|manufactured\s*by\b|mfd\.?\s*&\s*mkt\.?\s*by\b|mkd\.?\s*by\b"),
]
_MARK = re.compile("|".join(f"(?P<{k}>(?<![A-Za-z]){p})" for k, p in _MARKS), re.I)


def _ws(s):
    return re.sub(r"\s+", " ", s).strip()


def _serial(line):
    m = _SERIAL.match(line)
    return int(m.group(2)) if m else None


def _header_like(line):
    words = re.findall(r"[A-Za-z]{3,}", line)
    return (not re.search(r"\d", line.replace("13", "").replace("34", ""))
            and all(w.lower() in _HEADER_WORDS for w in words))


def _is_header(lines, i):
    if not _ANCHOR.match(lines[i]) or _serial(lines[i]) is not None:
        return False
    near = " ".join(lines[max(0, i - 4):i + 5]).lower()
    return bool(re.search(r"name|product|vaccine", near) and re.search(r"batch|b\.\s?no", near))


def _classify(text):
    """[(page, kind, line)], kind: header, section, end, body, blank. Title and footer lines are dropped."""
    pages = [p.split("\n") for p in text.replace("\xa0", " ").replace("\r", "").split("\f")]
    has_header = any(_is_header(ls, i) for ls in pages for i in range(len(ls)))
    out, in_table = [], not has_header
    for pn, ls in enumerate(pages):
        ls = [l.rstrip() for l in ls]
        kinds = [None] * len(ls)
        for i, l in enumerate(ls):
            if kinds[i] is None and _is_header(ls, i):
                kinds[i] = "header"
                j = i - 1
                while j >= 0 and i - j <= 5 and (not ls[j].strip() or _header_like(ls[j])):
                    kinds[j] = "header" if ls[j].strip() else kinds[j]
                    j -= 1
                j = i + 1
                while j < len(ls) and j - i <= 8 and (not ls[j].strip() or _header_like(ls[j])):
                    kinds[j] = "header" if ls[j].strip() else "blank"
                    j += 1
        last = max((i for i, l in enumerate(ls) if l.strip()), default=-1)
        for i, l in enumerate(ls):
            kind = kinds[i]
            if _SECTION.match(l) and not _MARK.search(l):
                kind, in_table = "section", True
            elif kind == "header":
                in_table = True
            elif not l.strip():
                kind = "blank"
            elif _TITLE.search(l) or (i == last and re.fullmatch(r"\s{13,}-?\s*\d{1,3}\s*-?", l)):
                continue
            elif _END.match(l) or (re.match(r"[A-Za-z(]", l) and "  " not in l and len(l.split()) >= 6):
                kind, in_table = "end", False
            elif in_table:
                kind = "body"
            else:
                continue
            out.append((pn, kind, l))
    return out


def _cuts(lines):
    """x where each column after the first starts. Two signs: a run of x blank in nearly all lines of the page
    (a gutter), or a left edge: many words start at x, often after a wide gap, and few words run across x."""
    lines = [l for l in lines if l.strip()]
    if not lines:
        return []
    n, width = len(lines), max(map(len, lines))
    occ, starts, gapped, cross = ([0] * (width + 1) for _ in range(4))
    for l in lines:
        for m in re.finditer(r"\S+", l):
            a, b = m.span()
            for x in range(a, b):
                occ[x] += 1
            for x in range(a + 1, b):
                cross[x] += 1
            starts[a] += 1
            gapped[a] += a < 2 or l[a - 2:a] == "  "
    lo = min(len(l) - len(l.lstrip()) for l in lines)
    runs, x = [], lo
    while x < width:                                  # gutters: a few lines may run over one
        if occ[x] > n // 20:
            x += 1
            continue
        a = x
        while x < width and occ[x] <= n // 20:
            x += 1
        if x < width:
            runs.append((a, x))
    cuts = {}
    for k, (a, x) in enumerate(runs):
        # one x wide, a line runs over it and a gutter follows soon: the ragged end of the text on the left
        if not (x - a == 1 and occ[a] and k + 1 < len(runs) and runs[k + 1][0] - x <= 4):
            cuts[x] = starts[x]
    for x in range(lo + 1, width):                    # left edges of left-aligned columns
        if starts[x] >= max(3, n // 10) and gapped[x] * 3 >= starts[x] and cross[x] * 4 <= starts[x]:
            cuts[x] = starts[x] + n
    out = []
    for x in sorted(cuts):                            # two cuts a few characters apart: keep the stronger
        if out and x - out[-1] <= 2:
            if cuts[x] > cuts[out[-1]]:
                out[-1] = x
        else:
            out.append(x)
    return out


def _cells(line, cuts):
    """The words of a line by column: a word goes to the column that holds its middle."""
    cells = [[] for _ in range(len(cuts) + 1)]
    for m in re.finditer(r"\S+", line):
        cells[bisect.bisect_right(cuts, (m.start() + m.end() - 1) / 2)].append(m.group())
    return cells


def _role(head):
    h = re.sub(r"[^a-z/.]", "", head.lower())
    for role, pat in [("combined", r"(?:batch|b\.no).*(?:expir|d/e|manufactur|mfg)"), ("batch", r"batch|b\.no"),
                      ("mfr", r"manufactured|manufacturer|mfdby|mfgby"), ("exp", r"expir|^exp"), ("mfg", r"manufa|mfg"),
                      ("reason", r"reason|result|nsq"), ("reported", r"drawn|from|report|declar|receiv|sample|laborator"),
                      ("name", r"name|product|vaccine|drug|medic|cosmet"), ("other", r"remark|reply|respon|outlet|sales"),
                      ("serial", r"^s|sl|sr|no")]:
        if re.search(pat, h):
            return role
    return None


def _header_layout(head, cuts):
    """(cuts, roles) of a page with a table header. A column that holds two header labels of different roles is
    split where the second label starts (tight tables); a column with no named header text joins the column on its left."""
    # chunks: words one space apart; "Name of Drugs Batch No." is two chunks (the batch label starts one), and
    # so is "Manufactur Expiry" when a chunk of another line starts where "Expiry" starts
    chunks = [(i, c) for i, l in enumerate(head) for c in re.finditer(r"\S+(?: (?!batch\b|b\.\s?no\b)\S+)*", l, re.I)]
    starts, words = {c.start() for _, c in chunks}, []
    for i, c in chunks:
        for w in re.finditer(r"\S+", c.group()):
            if not w.start() or c.start() + w.start() in starts:
                key = (i, c.start() + w.start())
            words.append((c.start() + w.start(), c.start() + w.end(), key, w.group()))
    edges, cols, split, left = [-1] + cuts + [10 ** 6], [], False, set()
    for a, b in zip(edges, edges[1:]):
        labels, inside = [], [w for w in words if a <= (w[0] + w[1] - 1) / 2 < b]
        keys = {w[2] for w in inside}
        for key in dict.fromkeys(w[2] for w in inside):     # a label: one chunk, or chunks of lines that overlap
            ws = [w for w in inside if w[2] == key]
            new = [min(w[0] for w in ws), max(w[1] for w in ws), ws]
            for g in [g for g in labels if g[0] < new[1] and new[0] < g[1]]:
                labels.remove(g)
                new = [min(g[0], new[0]), max(g[1], new[1]), g[2] + new[2]]
            labels.append(new)
        for g in list(labels):                  # "Manufactu Expiry" / "ring Date Date": two labels one space apart
            xs = [[w[0] for w in g[2] if re.match(p, w[3], re.I)] for p in (r"manufa|mfg", r"exp")]
            if all(xs) and min(xs[1]) > min(xs[0]) + 2 and not any(re.match(r"batch|b\.", w[3], re.I) for w in g[2]):
                x = min(xs[1])
                labels.remove(g)
                labels += [[g[0], x, [w for w in g[2] if w[0] < x]], [x, g[1], [w for w in g[2] if w[0] >= x]]]
        named = [(g[0], _role(" ".join(w[3] for w in sorted(g[2], key=lambda w: (w[2][0], w[0]))))) for g in sorted(labels)]
        # the serial number comes first and the name next: "No." of "Batch No." or "(Name of Laboratory)" alone are not
        named = [(x, r) for x, r in named if r and (r != "serial" or not cols)
                 and (r != "name" or all(c in (None, "serial", "name") for _, c in cols))]
        if cols and named and keys & left and all(r == cols[-1][1] for _, r in named):
            left, split = left | keys, False    # one header label over two columns of the body ("Drawn By (From"): one
            continue
        if not named and cols:
            left |= keys
            if split:                           # the last label on the left runs over the cut: it names this column
                cols[-1], split = (max(a, 0), cols[-1][1]), False
            continue                            # no header text: part of the column on the left
        left = keys
        parts = [(max(a, 0), named[0][1] if named else None)]
        for x, r in named[1:]:
            if r != parts[-1][1]:
                parts.append((x, r))
        cols, split = cols + parts, len(parts) > 1
    if len(cols) > 1 and cols[0][1] is None:   # no header text above the first column: part of the second
        cols = [(cols[0][0], cols[1][1])] + cols[2:]
    return [x for x, _ in cols[1:]], [r for _, r in cols]


def _fit(tcuts, cuts):
    """The header page's cuts placed on a page without a header: (error per cut, cuts) or None. Pages differ in
    shift and scale and may show a gutter more or less: match the cuts in order (all of the shorter list; with as many
    cuts, else all but one), fit the shift and scale, keep matched cuts of the page and place the missing ones."""
    n = min(len(tcuts), len(cuts))
    if n < 3:                                         # two points fit any shift and scale
        return None
    for m in (n, n - 1) if len(cuts) == len(tcuts) else (n,):    # as many cuts: one may be missing, one more
        best = None
        for ti in itertools.combinations(range(len(tcuts)), m):
            for ci in itertools.combinations(range(len(cuts)), m):
                xs, ys = [tcuts[i] for i in ti], [cuts[j] for j in ci]
                mx, my = sum(xs) / m, sum(ys) / m
                k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sum((x - mx) ** 2 for x in xs) or 1)
                err = sum((my + k * (x - mx) - y) ** 2 for x, y in zip(xs, ys)) / m
                if 0.7 < k < 1.4 and (best is None or err < best[0]):
                    best = (err, dict(zip(ti, ci)), k, mx, my)
        if best and best[0] <= 9 and m >= 3:
            err, match, k, mx, my = best
            return (err, [cuts[match[i]] if i in match else round(my + k * (t - mx)) for i, t in enumerate(tcuts)])
        if best and best[0] <= 30 and m == len(cuts) == len(tcuts):
            return (best[0], cuts)                    # as many cuts, a little out of line: the page's own
    if len(cuts) == len(tcuts):
        return (9, cuts)                              # as many cuts: the page's own
    placed = _match(tcuts, cuts)
    return placed and (9, placed)


def _match(tcuts, cuts, tol=3):
    """_fit when the page both misses cuts and has others: the shift and scale that two pairs of near cuts give
    and that matches most cuts (within tol); matched cuts of the page are kept, the others placed."""
    best = None
    near = [(i, j) for i, t in enumerate(tcuts) for j, x in enumerate(cuts) if abs(x - t) <= 25]
    for (i1, j1), (i2, j2) in itertools.combinations(near, 2):
        if i2 <= i1 or j2 <= j1 or not 0.7 < (k := (cuts[j2] - cuts[j1]) / (tcuts[i2] - tcuts[i1])) < 1.4:
            continue
        c, match = cuts[j1] - k * tcuts[i1], {}
        for i, t in enumerate(tcuts):
            j = min(range(len(cuts)), key=lambda j: abs(cuts[j] - k * t - c))
            if abs(cuts[j] - k * t - c) <= tol and j not in match.values():
                match[i] = j
        score = (len(match), -sum(abs(cuts[j] - k * tcuts[i] - c) for i, j in match.items()))
        if best is None or score > best[0]:
            best = (score, k, c, match)
    if best is None or best[0][0] < max(3, 0.7 * min(len(tcuts), len(cuts))):
        return None
    _, k, c, match = best
    return [cuts[match[i]] if i in match else round(k * t + c) for i, t in enumerate(tcuts)]


def _join(parts, glue=" ", tight=r"[-/]\n"):
    """Text pieces (lines of a cell, cells) joined with glue; with a space, none where `tight` matches the last
    character of the text so far, a newline and the first character of the next piece ("Sector-" + "6A")."""
    out = ""
    for p in (_ws(p) for p in parts):
        if p:
            out += (glue if out and not (glue == " " and re.search(tight, out[-1] + "\n" + p[0])) else "") + p
    return out or None


def _anchor(roles, lines, cuts):
    """Roles of a page without a header in the combined layout: the column with most batch-cell labels is the
    batch cell, the columns between it and the serial number hold the name, the rest follow the header page."""
    if "combined" not in roles[1:]:
        return None
    count = [0] * (len(cuts) + 1)
    for l in lines:
        for m in _MARK.finditer(l):
            count[bisect.bisect_right(cuts, m.start())] += 1
    cb = max(range(len(count)), key=count.__getitem__)
    if cb == 0 or not count[cb]:
        return None
    tail = roles[roles.index("combined") + 1:]
    return [roles[0]] + ["name"] * (cb - 1) + ["combined"] + (tail + [None] * len(count))[:len(count) - cb - 1]


def _combined(text):
    """batch, dates and maker from 'B. No.: X Mfg dt: 03/12 Exp dt: 02/14 Mfd by: M/s ...', or from
    'F551C201, MAR/2012, FEB/2015, M/s ...' and 'H-54 JUL/2010 JUN/2015' (no labels, 2013)."""
    out = {}
    marks = list(_MARK.finditer(text))
    date = r"(?:\d{1,2}|[A-Za-z]{3,9})\s*[/.\-]\s*\d{2,5}"
    m = not marks and re.match(rf"\s*(\S[^,]*?)(?:,\s*|\s+)({date})[,.]?\s+({date})[,.]?\s*(.*)$", text)
    if m:
        return {k: v or None for k, v in zip(["batch_no", "manufacturing_date", "expiry_date", "manufactured_by"], m.groups())}
    for i, m in enumerate(marks):
        value = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        value = re.sub(r"^[\s:.\-–—]+|[\s,;]+$", "", value)
        if value:
            out[m.lastgroup] = out[m.lastgroup] + "; " + value if m.lastgroup in out else value
    last = marks[-1].lastgroup if marks else None     # "E/D - Sep/2014, M/s. Vardhaman Pharma, ...": no maker label
    if last in ("manufacturing_date", "expiry_date") and last in out and "manufactured_by" not in out:
        parts = re.split(r"[\s,;]*(?=(?<![A-Za-z])M\s?/\s?s)", out[last], maxsplit=1, flags=re.I)
        if len(parts) == 2 and parts[0]:
            out[last], out["manufactured_by"] = parts
    return out


def parse_alert_text(text):
    """One dict per sample row of a monthly alert list (the text of its PDF, pages split by form feeds)."""
    items = _classify(text)
    cuts, roles = _layout(items)
    # tables: the body lines between section headings and end notes (a header repeated on a new page does not split)
    tables, section = [[None, []]], None
    for pn, kind, l in items:
        if kind == "section":
            m = re.search(r"\(([^()]*labor[^()]*)\)", l, re.I)
            section = _ws(m.group(1) if m else _SECTION.match(l).group(1))
        if kind in ("section", "end"):
            tables.append([section, []])
        elif kind in ("body", "blank"):
            tables[-1][1].append((pn, l))
    rows = []
    for section, lines in tables:
        serials = _chain([(i, v) for i, (pn, l) in enumerate(lines) for v in [_serial(l)] if v is not None])
        if not serials:
            continue
        at = [i for i, _ in serials]
        if any(l.strip() for _, l in lines[:at[0]]):     # text above the first serial: rows are centred on it
            bounds = _centred_bounds(lines, at)
        else:
            bounds = at + [len(lines)]
        for k, (i, v) in enumerate(serials):
            rows.append({"serial": v, "section": section, "lines": lines[bounds[k]:bounds[k + 1]], "at": i - bounds[k]})
    return [_fields(r, cuts, roles) for r in rows]


def _layout(items):
    """Column cuts and roles of each page ({page: cuts}, {page: roles}); a page with no roles keeps only raw text."""
    body = {}
    for pn, kind, l in items:
        if kind == "body":
            body.setdefault(pn, []).append(l)
    cuts = {pn: _cuts(ls) for pn, ls in body.items()}
    # columns: from the header of the page, else those of the last header page placed on this page
    # (the header page's cuts, or those of the last page placed, whichever fits better: pages near each other differ less)
    roles, ref, last, head = {}, None, None, []
    for pn, kind, l in items + [(None, "end", "")]:
        if kind == "header":
            head.append(l)
            continue
        if head and pn in cuts:
            c, r = _header_layout(head, cuts[pn])
            if sum(x not in (None, "serial") for x in r) >= 3:
                cuts[pn], roles[pn], ref, last = c, r, (c, r), None
        head = []
        if pn in cuts and pn not in roles and ref:
            roles[pn] = _anchor(ref[1], body[pn], cuts[pn])
            fits = [f for t in (ref[0], last) if t and roles[pn] is None for f in [_fit(t, cuts[pn])] if f]
            if fits:
                cuts[pn] = last = min(fits)[1]
                roles[pn] = ref[1]
    return cuts, roles


def _chain(cands):
    """The (line, serial number) pairs that start rows: the longest chain in which each number is 1 to 15 more than
    the one before, or 1 again. A number at the start of a wrapped line ("50)" of "(Snedic-50)") stays out."""
    best = []                                   # per pair: (chain length, -numbers skipped, previous pair)
    for k, (_, v) in enumerate(cands):
        best.append(max([(1, 0, -1)] + [(best[j][0] + 1, best[j][1] - max(0, v - u - 1), j)
                                         for j, (_, u) in enumerate(cands[:k]) if u < v <= u + 15 or v == 1]))
    k, out = max(range(len(best)), key=lambda k: best[k][:2], default=-1), []
    while k >= 0:
        out.append(cands[k])
        k = best[k][2]
    return out[::-1]


def _centred_bounds(lines, at):
    """Row limits when the text of each row is centred on its serial number: between two serial numbers, the cut
    that leaves each row's text most even above and below its serial number."""
    filled = [i for i, (_, l) in enumerate(lines) if l.strip()]
    # a row starts on a line with a batch label ("B. No.") when most rows have one, else after a blank line
    labels = {i for i, (_, l) in enumerate(lines) if re.search(r"(?<![A-Za-z])(?:batch\s*no|b\.\s?no)\b", l, re.I)}
    blanks = {i for i in filled if i and not lines[i - 1][1].strip()}
    gaps = [range(at[k] + 1, at[k + 1] + 1) for k in range(len(at) - 1)]
    for marks in (labels, blanks):
        if sum(any(i in marks for i in g) for g in gaps) >= 0.8 * len(gaps):
            gaps = [[i for i in g if i in marks] or g for g in gaps]
            break

    def cost(k, a, b):
        lo, hi = bisect.bisect_left(filled, a), bisect.bisect_left(filled, b) - 1
        return abs((at[k] - filled[lo]) - (filled[hi] - at[k])) if lo <= hi else 0

    best = {0: (0, [0])}
    for k, ends in enumerate(gaps + [[len(lines)]]):
        best = {b: min((c + cost(k, a, b), path + [b]) for a, (c, path) in best.items()) for b in ends}
    return best[len(lines)][1]


def _fields(row, cuts, roles):
    """The record of one row: its lines split into columns, the columns read by their roles."""
    by_role, by_col = {}, {}
    for k, (pn, l) in enumerate(row["lines"]):
        if not l.strip():
            continue
        for i, cell in enumerate(_cells(l, cuts[pn])):
            by_col.setdefault(i, []).append(" ".join(cell))
        if k == row["at"]:                      # the serial number is not part of any field
            l = " " * _SERIAL.match(l).end() + l[_SERIAL.match(l).end():]
        r = roles.get(pn)
        cells = _cells(l, cuts[pn]) if r else []
        if "combined" in (r or [])[1:]:         # a batch-cell label ("B. No.", "Mfg dt") that starts left of its column
            cb = r.index("combined")
            text = " ".join(cells[cb - 1] + cells[cb])
            m = next((m for m in _MARK.finditer(text) if m.start() == 0 or text[m.start() - 1] == " "), None)
            if m and m.start() < len(" ".join(cells[cb - 1])):
                j = text[:m.start()].count(" ")
                cells[cb], cells[cb - 1] = cells[cb - 1][j:] + cells[cb], cells[cb - 1][:j]
        for i, cell in enumerate(cells):
            by_role.setdefault(r[i], []).append((k, i, " ".join(cell)))

    def get(role, tight=r"[-/]\n"):            # line by line: a cut inside one field splits its lines, not the field
        lines = {}
        for k, _, t in sorted(by_role.get(role, [])):
            lines[k] = lines.get(k, "") + " " + t
        return _join(lines.values(), " ", tight)

    out = {"serial": row["serial"], "section": row["section"]}
    out["product_name"] = get("name")
    if "combined" in by_role:
        out.update(dict.fromkeys(["batch_no", "manufacturing_date", "expiry_date", "manufactured_by"]))
        out.update(_combined(get("combined") or ""))
    else:
        out["batch_no"] = _join([t for _, _, t in sorted(by_role.get("batch", []))], "")
        out["manufacturing_date"] = get("mfg", tight=r"[-/]\n|\d\n\d")       # "11/202" + "3" (a wrapped date)
        out["expiry_date"] = get("exp", tight=r"[-/]\n|\d\n\d")
        mfr = get("mfr")
        out["manufactured_by"] = _MARK.sub("", mfr, count=1).lstrip(" :.-–") if mfr and _MARK.match(mfr) else mfr
    out["nsq_result"] = get("reason")
    cols = {}                                   # "Drawn By" and "From" are two fields: column by column
    for k, i, t in sorted(by_role.get("reported", []), key=lambda x: (x[1], x[0])):
        cols.setdefault(i, []).append(t)
    out["reported_by"] = _join([_join(v) or "" for v in cols.values()], " | ")
    out["raw"] = " | ".join(_join(v) or "" for _, v in sorted(by_col.items()))
    return out


def check(rows):
    """Completeness of one document: the serial numbers of each section are 1..N, none missing or repeated."""
    out = {"rows": len(rows), "complete": bool(rows), "missing": [], "repeats": []}
    for section in dict.fromkeys(r["section"] for r in rows):
        serials = [r["serial"] for r in rows if r["section"] == section]
        out["missing"] += [n for n in range(1, max(serials) + 1) if n not in serials]
        out["repeats"] += sorted({n for n in serials if serials.count(n) > 1})
    out["complete"] = bool(rows) and not out["missing"] and not out["repeats"]
    return out


FIRST_JSON = "2019-01"    # from this month the JSON viewer gives the rows (data/nsq/); the PDF rows are kept for before it


def jsonl(rec):
    """One JSON line, as crawl.jsonl (U+2028, U+2029, U+0085 escaped, so that every reader sees one record a line)."""
    return (json.dumps(rec, ensure_ascii=False, sort_keys=True).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            .replace("\x85", "\\u0085") + "\n")


def main():
    """python alert_pdfs.py OUT_DIR: OUT_DIR/<YYYY-MM>.jsonl with the rows of the monthly lists before FIRST_JSON (one file
    per list month; a revised list goes into the file of its month too), and a table per year (all years) on stdout."""
    if len(sys.argv) != 2:
        sys.exit("usage: python alert_pdfs.py OUT_DIR")
    data = Path(__file__).resolve().parent / "data"
    files = {f["num_id"]: f for f in (json.loads(l) for l in open(data / "files.jsonl", encoding="utf-8") if l.strip())}
    years, failed, months = {}, [], {}
    for line in open(data / "documents" / "Notifications--Alerts.jsonl", encoding="utf-8"):
        d = json.loads(line) if line.strip() else {"title": ""}
        if not is_monthly_list(d["title"]):
            continue
        month = list_month(d["title"], d["release"])
        year = years.setdefault(month[:4], {"lists": 0, "with text": 0, "rows": 0, "complete": 0})
        year["lists"] += 1
        f = files.get(d["num_id"])
        path = f and data / "text" / f["tag"] / f"{d['num_id']}.txt.gz"
        meta = path and path.with_name(f"{d['num_id']}.json")
        meta = json.loads(meta.read_text()) if path and path.exists() and meta.exists() else {"error": "no text"}
        text = "" if "error" in meta else gzip.decompress(path.read_bytes()).decode("utf-8")
        if not text.strip():
            continue
        rows = parse_alert_text(text)
        c = check(rows)
        year["with text"] += 1
        year["rows"] += c["rows"]
        year["complete"] += c["complete"]
        if not c["complete"]:
            failed.append(f"{d['num_id']} {month} rows {c['rows']} missing {c['missing'][:10]} repeats {c['repeats'][:10]}")
        if month < FIRST_JSON:
            months.setdefault(month, [])
            for n, r in enumerate(rows, 1):             # the place in the list is the id (the list has no other)
                months[month].append({"id": f"nsqpdf-{d['num_id']}-{n:04d}", "kind": "nsq_pdf", "num_id": d["num_id"],
                                      "month": month, "list_title": d["title"], "ocr": bool(meta.get("ocr")),
                                      "list_complete": c["complete"], **r})
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for month, rows in months.items():
        (out / f"{month}.jsonl").write_text("".join(map(jsonl, sorted(rows, key=lambda r: r["id"]))), encoding="utf-8")
    cols = ["lists", "with text", "rows", "complete"]
    print("year  " + "  ".join(f"{c:>9}" for c in cols))
    for y in sorted(years):
        print(f"{y}  " + "  ".join(f"{years[y][c]:>9}" for c in cols))
    print("total " + "  ".join(f"{sum(v[c] for v in years.values()):>9}" for c in cols))
    print(f"\nwritten: {sum(map(len, months.values()))} rows of {len(months)} months before {FIRST_JSON} to {out}")
    print(f"\nnot complete ({len(failed)}): num_id, list month, serial numbers missing or repeated")
    print("\n".join(failed))


if __name__ == "__main__":
    main()
