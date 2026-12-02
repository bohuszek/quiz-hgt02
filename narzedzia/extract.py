# -*- coding: utf-8 -*-
"""Wyciąga pytania z arkuszy CKE (PDF) do questions.json + obrazki webp.
Użycie: extract.py <katalog_pdf> <katalog_wyjsciowy_app>
"""
import sys, os, re, json, hashlib, io
import pymupdf
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]
OCR = sys.argv[3] if len(sys.argv) > 3 else None   # katalog z wynikami OCR (JSON na stronę)
OCR_ZOOM = 3.0
IMG = os.path.join(OUT, "img")
os.makedirs(IMG, exist_ok=True)

MIES = {"styczen": ("01", "styczeń"), "maj": ("05", "maj"), "czerwiec": ("06", "czerwiec"),
        "sierpien": ("08", "sierpień"), "wrzesien": ("09", "wrzesień"), "pazdziernik": ("10", "październik")}
KWAL = {"t06": "T.06", "tg07": "TG.07", "hgt02": "HGT.02"}
ZOOM = 2.0
RE_HDR = re.compile(r"^\s*Zadanie\s+(\d+)\s*\.\s*(\(.*\))?\s*$")
# Klucz opracowany samodzielnie (CKE nie opublikowało klucza do arkusza przykładowego HGT.02).
# Pominięto zadania 24 (film), 26 i 36 (odpowiedź niepewna).
MANUAL = {"hgt02-2020-styczen": dict(zip(
    [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,25,27,28,29,30,31,32,33,34,35,37,38,39,40],
    "AADDDDBADDCCBDBCBAABABBDABDCADDDCBCBA"))}
RE_MARK = re.compile(r"^\s*([A-D])\.\s*(.*)$", re.S)
RE_SUSPECT = re.compile(r"\d ?[O0o]C\b|OOC|\d[+]\d|[|{}\[\]_~^<>]")   # stopnie Celsjusza i znaki specjalne źle czytane przez OCR
RE_FOOT = re.compile(r"^\s*(Strona\s+\d+\s+z\s+\d+|Wi[eę]cej arkuszy.*|.*arkusze\.pl.*)\s*$")


OCR_FIX = [("j asnoczerwone", "jasnoczerwone"), ("dotvczv", "dotyczy"), ("ragoât", "ragoût"), ("rozmrażama", "rozmrażania"),
           ("sautć", "sauté"), ("suszenła", "suszenia"), ("zacłerame", "zacierane"), ("zmrozłć", "zmrozić"),
           ("Smietan", "Śmietan"), ("Srodkiem", "Środkiem"), ("dłużei", "dłużej"),
           ("Ž", "Ż"), ("ž", "ż"), ("maj onezu", "majonezu"), ("maj eranku", "majeranku"),
           ("Rostbefi szponder", "Rostbef i szponder"), ("w „Iłsc", "w liść.")]


def clean(s):
    s = s.replace(" ", " ").replace("­", "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([?.,;:!])", r"\1", s)
    return s


def read_key(path):
    doc = pymupdf.open(path)
    ws = doc[0].get_text("words")
    key = {}
    top = max([w[3] for w in ws if w[4] == "zadania"] or [200]) - 2
    ws = [w for w in ws if w[1] > top and w[0] > 60]
    nums = [w for w in ws if re.fullmatch(r"\d{1,2}", w[4])]
    lets = [w for w in ws if not re.fullmatch(r"\d{1,2}", w[4])]
    for n in nums:
        cy = (n[1] + n[3]) / 2
        cand = [l for l in lets if abs((l[1] + l[3]) / 2 - cy) < 6 and 0 < l[0] - n[2] < 120]
        if not cand:
            continue
        cand.sort(key=lambda l: l[0])
        key[int(n[4])] = " ".join(c[4] for c in cand)
    return key


def rows_from_pieces(lines):
    """lines: [(Rect, text)] -> wiersze"""
    lines.sort(key=lambda x: ((x[0].y0 + x[0].y1) / 2, x[0].x0))
    rows = []
    for r, t in lines:
        cy = (r.y0 + r.y1) / 2
        if rows and abs(rows[-1]["cy"] - cy) < 4:
            row = rows[-1]
            row["pieces"].append((r.x0, r.x1, t))
            row["y0"] = min(row["y0"], r.y0); row["y1"] = max(row["y1"], r.y1)
        else:
            rows.append({"cy": cy, "y0": r.y0, "y1": r.y1, "pieces": [(r.x0, r.x1, t)]})
    for row in rows:
        row["pieces"].sort()
        row["x0"] = row["pieces"][0][0]
        row["x1"] = max(p[1] for p in row["pieces"])
        row["text"] = " ".join(p[2] for p in row["pieces"])
        gaps = [row["pieces"][i + 1][0] - row["pieces"][i][1] for i in range(len(row["pieces"]) - 1)]
        row["maxgap"] = max(gaps) if gaps else 0
    return rows


def leftover_ink(png_path, boxes, page_h):
    from PIL import ImageDraw
    CELL = 12  # px przy powiększeniu 3x = 4 pt
    im = Image.open(png_path).convert("L")
    mask = im.point(lambda v: 255 if v < 238 else 0)
    d = ImageDraw.Draw(mask)
    for b in boxes:
        d.rectangle([(b.x0 - 3) * OCR_ZOOM, (b.y0 - 4) * OCR_ZOOM, (b.x1 + 3) * OCR_ZOOM, (b.y1 + 4) * OCR_ZOOM], fill=0)
    d.rectangle([0, (page_h - 62) * OCR_ZOOM, mask.width, mask.height], fill=0)   # stopka
    small = mask.reduce(CELL)
    W, H = small.size
    px = small.load()
    seen = set(); rects = []
    for y in range(H):
        for x in range(W):
            if px[x, y] == 0 or (x, y) in seen:
                continue
            stack = [(x, y)]; seen.add((x, y))
            x0 = x1 = x; y0 = y1 = y; n = 0
            while stack:
                cx, cy = stack.pop(); n += 1
                x0 = min(x0, cx); x1 = max(x1, cx); y0 = min(y0, cy); y1 = max(y1, cy)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < W and 0 <= ny < H and px[nx, ny] and (nx, ny) not in seen:
                            seen.add((nx, ny)); stack.append((nx, ny))
            k = CELL / OCR_ZOOM
            r = pymupdf.Rect(x0 * k, y0 * k, (x1 + 1) * k, (y1 + 1) * k)
            if max(r.width, r.height) >= 16:      # drobinki (indeksy, ogonki, kropki) pomijamy
                rects.append(r)
    return rects


def page_rows_ocr(page, ocr, png_path):
    """Strona z tekstem zamienionym na krzywe: tekst i położenie z OCR, rysunki z grafiki wektorowej."""
    lines, hdrs, boxes = [], [], []
    for l in ocr["lines"]:
        # podział linii OCR na kawałki przy dużych odstępach
        groups, cur = [], []
        for w in l["words"]:
            x0, y0 = w["x"] / OCR_ZOOM, w["y"] / OCR_ZOOM
            x1, y1 = x0 + w["w"] / OCR_ZOOM, y0 + w["h"] / OCR_ZOOM
            if cur and x0 - cur[-1][2] > 30:
                groups.append(cur); cur = []
            cur.append((x0, y0, x1, y1, w["t"]))
        if cur:
            groups.append(cur)
        for g in groups:
            r = pymupdf.Rect(min(w[0] for w in g), min(w[1] for w in g), max(w[2] for w in g), max(w[3] for w in g))
            t = " ".join(w[4] for w in g)
            if re.match(r"^[a-d]\.( |$)", t):
                t = t[0].upper() + t[1:]
            boxes.append(r)
            if RE_FOOT.match(t) and r.y0 > 700:
                continue
            if "arkusze.pl" in t:
                continue
            mh = RE_HDR.match(t)
            if mh:
                hdrs.append({"n": int(mh.group(1)), "x0": r.x0, "y0": r.y0, "y1": r.y1, "mm": bool(mh.group(2))})
                continue
            # wyrównanie wysokości (litery bez wydłużeń dają niższe ramki)
            lines.append((r, t))
    rows = rows_from_pieces(lines)
    # Rysunki i tabele = wszystko, co zostaje na stronie po zamazaniu ramek rozpoznanego tekstu.
    images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    draws = leftover_ink(png_path, boxes, page.rect.height)
    hdrs.sort(key=lambda h: h["y0"])
    return rows, images, draws, hdrs


def load_ocr(pdf_path, pn):
    if not OCR:
        return None
    f = os.path.join(OCR, f"{os.path.basename(pdf_path)[:-4]}_p{pn:02d}.json")
    if not os.path.exists(f):
        return None
    return json.load(open(f, encoding="utf-8"))


def page_rows(page):
    """Wiersze tekstu: lista dict(y0,y1,pieces=[(x0,x1,text)])"""
    d = page.get_text("dict")
    lines, images, hdrs = [], [], []
    for b in d["blocks"]:
        if b["type"] == 1:
            images.append(pymupdf.Rect(b["bbox"]))
            continue
        for l in b["lines"]:
            t = "".join(s["text"] for s in l["spans"])
            if not t.strip():
                continue
            if RE_FOOT.match(t) and l["bbox"][1] > 700:
                continue
            if "arkusze.pl" in t:
                continue
            if l["bbox"][0] < 25 and l["bbox"][2] < 30:
                continue  # pionowy znak wodny na marginesie
            mh = RE_HDR.match(t)
            if mh:
                bb = l["bbox"]
                hdrs.append({"n": int(mh.group(1)), "x0": bb[0], "y0": bb[1], "y1": bb[3], "mm": bool(mh.group(2))})
                continue
            lines.append((pymupdf.Rect(l["bbox"]), t))
    lines.sort(key=lambda x: ((x[0].y0 + x[0].y1) / 2, x[0].x0))
    rows = []
    for r, t in lines:
        cy = (r.y0 + r.y1) / 2
        if rows and abs(rows[-1]["cy"] - cy) < 4:
            row = rows[-1]
            row["pieces"].append((r.x0, r.x1, t))
            row["y0"] = min(row["y0"], r.y0); row["y1"] = max(row["y1"], r.y1)
        else:
            rows.append({"cy": cy, "y0": r.y0, "y1": r.y1, "pieces": [(r.x0, r.x1, t)]})
    for row in rows:
        row["pieces"].sort()
        row["x0"] = row["pieces"][0][0]
        row["x1"] = max(p[1] for p in row["pieces"])
        row["text"] = " ".join(p[2] for p in row["pieces"])
        gaps = [row["pieces"][i + 1][0] - row["pieces"][i][1] for i in range(len(row["pieces"]) - 1)]
        row["maxgap"] = max(gaps) if gaps else 0
    draws = []
    for g in page.get_drawings():
        r = pymupdf.Rect(g["rect"])
        if r.width < 1 and r.height < 1:
            continue
        # białe wypełnienia bez obrysu pomijamy
        if g.get("fill") in ((1, 1, 1), (1.0, 1.0, 1.0)) and not g.get("color"):
            continue
        draws.append(r)
    hdrs.sort(key=lambda h: h['y0'])
    return rows, images, draws, hdrs


def render(page, rect, name):
    rect = rect & page.rect
    pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), clip=rect, alpha=False)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    im.save(os.path.join(IMG, name), "WEBP", quality=72, method=6)
    return im.size


def union(rects):
    u = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        u |= r
    return u


def row_rect(row):
    return pymupdf.Rect(row["x0"], row["y0"], row["x1"], row["y1"])


def process_segment(page, hdr, rows, images, draws, qid, force=None):
    """Zwraca dict pytania. rows/images/draws już ograniczone do segmentu."""
    hx = hdr["x0"]
    # podkreślenia tekstu nie są rysunkami
    def is_underline(r):
        if r.height > 2.5 or r.width > 200:
            return False
        return any(row["y0"] - 2 <= r.y0 <= row["y1"] + 4 and r.x0 >= row["x0"] - 2 and r.x1 <= row["x1"] + 2 for row in rows)
    gfx = list(images) + [r for r in draws if not is_underline(r)]

    def full_crop(reason):
        rects = [row_rect(r) for r in rows] + gfx
        if not rects:
            return None
        u = union(rects)
        clip = pymupdf.Rect(max(u.x0 - 6, 0), max(u.y0 - 4, hdr["y1"]), u.x1 + 6, u.y1 + 5)
        name = qid + ".webp"
        w, h = render(page, clip, name)
        txt = clean(" ".join(r["text"] for r in rows))
        return {"mode": "img", "img": name, "w": w, "h": h, "_txt": txt, "_why": reason}

    if force:
        return full_crop(force)
    marks = {}
    for i, row in enumerate(rows):
        m = RE_MARK.match(row["pieces"][0][2])
        if m and row["x0"] > hx + 8:
            L = m.group(1)
            if L in marks:
                return full_crop("dup-marker")
            marks[L] = i
    if len(marks) == 3 and set(marks) < set("ABCD"):
        miss = (set("ABCD") - set(marks)).pop()
        known = sorted((("ABCD".index(L), rows[i]) for L, i in marks.items()), key=lambda t: t[0])
        step = (known[-1][1]["cy"] - known[0][1]["cy"]) / (known[-1][0] - known[0][0])
        want = known[0][1]["cy"] + ("ABCD".index(miss) - known[0][0]) * step
        mx = known[0][1]["x0"]
        for i, row in enumerate(rows):
            if abs(row["cy"] - want) < 5 and i not in marks.values() and row["x0"] > mx + 8 and step > 8:
                row["pieces"].insert(0, (mx, mx + 10, miss + "."))
                row["x0"] = mx
                row["text"] = miss + ". " + row["text"]
                marks[miss] = i
                break
    if sorted(marks) != list("ABCD"):
        return full_crop("no-markers")
    idx = [marks[L] for L in "ABCD"]
    if idx != sorted(idx):
        return full_crop("order")
    xs = [rows[i]["x0"] for i in idx]
    if max(xs) - min(xs) > 8:
        return full_crop("not-stacked")
    ia = idx[0]
    ay0 = rows[ia]["y0"]
    fig = list(gfx)
    answers, ans_rects = [], []
    bounds = idx + [len(rows)]
    for k in range(4):
        parts = []
        for j in range(bounds[k], bounds[k + 1]):
            row = rows[j]
            # podział wiersza na część odpowiedzi (lewa) i treść rysunku/tabeli (prawa)
            left, right = [row["pieces"][0]], []
            for pc in row["pieces"][1:]:
                if right or pc[0] - left[-1][1] > 34:
                    right.append(pc)
                else:
                    left.append(pc)
            for pc in right:
                fig.append(pymupdf.Rect(pc[0], row["y0"], pc[1], row["y1"]))
            if j == bounds[k]:
                first = RE_MARK.match(left[0][2]).group(2)
                parts.append(first + " " + " ".join(p[2] for p in left[1:]))
                ans_rects.append(pymupdf.Rect(left[0][0], row["y0"], left[-1][1], row["y1"]))
            else:
                if xs[0] + 6 <= left[0][0] <= xs[0] + 70:
                    parts.append(" ".join(p[2] for p in left))
                    ans_rects.append(pymupdf.Rect(left[0][0], row["y0"], left[-1][1], row["y1"]))
                elif left[0][0] > xs[0] + 70:
                    for pc in left:
                        fig.append(pymupdf.Rect(pc[0], row["y0"], pc[1], row["y1"]))
                else:
                    return full_crop("answer-cont")
        t = clean(" ".join(parts))
        if not t:
            return full_crop("empty-answer")
        answers.append(t)
    # treść pytania
    qrows = rows[:ia]
    figrows = [r for r in qrows if r["x0"] > hx + 14 or r["maxgap"] > 40]
    fig += [row_rect(r) for r in figrows]
    textrows = [r for r in qrows if r not in figrows]
    if not fig:
        q = clean(" ".join(r["text"] for r in textrows))
        if not q:
            return full_crop("empty-question")
        return {"mode": "txt", "q": q, "a": answers}
    u = union(fig)
    # wiersze tekstu leżące wewnątrz obszaru rysunku (np. pierwsza kolumna tabeli)
    changed = True
    while changed:
        changed = False
        for r in list(textrows):
            rr = row_rect(r)
            if rr.y1 > u.y0 + 2 and rr.y0 < u.y1 - 2 and rr.x1 > u.x0 + 2 and rr.x0 < u.x1 - 2:
                u |= rr; textrows.remove(r); changed = True
    for ar in ans_rects:
        if ar.y1 > u.y0 + 1 and ar.y0 < u.y1 - 1 and ar.x1 > u.x0 + 1 and ar.x0 < u.x1 - 1:
            return full_crop("fig-over-answers")
    clip = pymupdf.Rect(max(u.x0 - 6, 0), max(u.y0 - 5, hdr["y1"]), u.x1 + 6, u.y1 + 5)
    for r in textrows:
        if r["cy"] < u.y0 and r["x1"] > clip.x0 and r["x0"] < clip.x1:
            clip.y0 = max(clip.y0, min(r["y1"] + 1, u.y0))
    if clip.height < 8 or clip.width < 8:
        return full_crop("tiny-fig")
    q = clean(" ".join(r["text"] for r in textrows if r["cy"] <= u.y1 or u.y1 > ay0))
    q2 = clean(" ".join(r["text"] for r in textrows if r["cy"] > u.y1 and u.y1 <= ay0))
    if not q and not q2:
        return full_crop("fig-no-text")
    if not q:
        q, q2 = q2, ""
    name = qid + ".webp"
    w, h = render(page, clip, name)
    out = {"mode": "mix", "q": q, "img": name, "w": w, "h": h, "a": answers}
    if q2:
        out["q2"] = q2
    out["_txt"] = clean(" ".join(r["text"] for r in rows))
    return out


def process_pdf(path, base, key, official_sheet=True):
    doc = pymupdf.open(path)
    out, problems = [], []
    for pn in range(len(doc)):
        page = doc[pn]
        ocr = load_ocr(path, pn) if len(page.get_text().strip()) < 200 else None
        rows, images, draws, hdrs = page_rows_ocr(page, ocr, os.path.join(OCR, f"{os.path.basename(path)[:-4]}_p{pn:02d}.png")) if ocr else page_rows(page)
        for h, hdr in enumerate(hdrs):
            num = hdr["n"]
            if hdr["mm"]:
                continue
            y_top = hdr["y1"] - 3
            y_bot = hdrs[h + 1]["y0"] - 1 if h + 1 < len(hdrs) else page.rect.height - (62 if ocr else 45)
            seg_rows = [r for r in rows if y_top <= r["cy"] < y_bot]
            seg_img = [r for r in images if y_top <= (r.y0 + r.y1) / 2 < y_bot]
            seg_drw = [r for r in draws if y_top - 2 <= r.y0 and r.y1 <= y_bot + 2 and r.height < 600]
            qid = f"{base}-{num:02d}"
            q = process_segment(page, hdr, seg_rows, seg_img, seg_drw, qid)
            if ocr and q and q["mode"] != "img":
                t = " ".join([q.get("q", ""), q.get("q2", "")] + q["a"])
                if RE_SUSPECT.search(t):
                    if q.get("img"):
                        os.remove(os.path.join(IMG, q["img"]))
                    q = process_segment(page, hdr, seg_rows, seg_img, seg_drw, qid, force="ocr-suspect")
            if q is None:
                problems.append(f"{qid}: pusty segment")
                continue
            q["id"] = qid
            q["_ocr"] = bool(ocr)
            q["n"] = num
            k = key.get(num, "") if key else ""
            ks = re.findall(r"[A-D]", k)
            if len(ks) == 1 and k == ks[0]:
                q["c"] = "ABCD".index(k)
            elif len(ks) > 1 and "lub" in k:
                q["c"] = ["ABCD".index(x) for x in ks]
            else:
                q["c"] = None
                if key is not None:
                    problems.append(f"{qid}: klucz='{k}'")
            # skrót do deduplikacji
            hsh = hashlib.md5()
            hsh.update((q.get("q", "") + "|" + q.get("q2", "") + "|" + "|".join(q.get("a", [])) + "|" + q.get("_txt", "")).encode("utf-8"))
            for r in seg_img:
                pass
            for im in page.get_image_info(hashes=True):
                r = pymupdf.Rect(im["bbox"])
                if y_top <= (r.y0 + r.y1) / 2 < y_bot:
                    hsh.update(im["digest"])
            q["_h"] = hsh.hexdigest()
            out.append(q)
    nums = sorted(q["n"] for q in out)
    if nums != list(range(1, 41)) and official_sheet:
        problems.append(f"{base}: numery zadań {nums}")
    return out, problems


def main():
    allq, allp, sheets = [], [], []
    files = sorted(f for f in os.listdir(SRC) if f.endswith(".pdf") and not f.endswith("-k.pdf"))
    for f in files:
        base = f[:-4]
        kw, year, mon = base.split("-")
        mm, mname = MIES[mon]
        kpath = os.path.join(SRC, base + "-k.pdf")
        key = read_key(kpath) if os.path.exists(kpath) else None
        official = key is not None
        if key is None and base in MANUAL:
            key = MANUAL[base]
        if official and len(key) != 40:
            allp.append(f"{base}: klucz ma {len(key)} pozycji")
        sid = f"{kw}-{year}-{mm}"
        qs, pr = process_pdf(os.path.join(SRC, f), sid, key, official)
        label = f"{KWAL[kw]} {mname} {year}"
        for q in qs:
            q["s"] = len(sheets)
        sheets.append({"id": sid, "label": label, "official_key": official})
        allq += qs; allp += pr
        modes = {m: sum(1 for q in qs if q["mode"] == m) for m in ("txt", "mix", "img")}
        print(f"{base}: {len(qs)} pytań {modes}")
    def nkey(q):
        return re.sub(r"\W+", "", (q.get("q", "") + q.get("q2", "")).lower()) + "|" + "|".join(sorted(re.sub(r"\W+", "", a.lower()) for a in q.get("a", [])))
    for q in allq:
        if q.get("_ocr") and q.get("a"):
            fix = lambda t: re.sub(r"(?<=[a-ząćęłńóśźż,]) 1 (?=[a-ząćęłńóśźż])", " i ", t)
            if any(" i " in a for a in q["a"]) and not any(re.search(r"\d", fix(a)) for a in q["a"]):
                q["a"] = [fix(a) for a in q["a"]]
        if q.get("_ocr"):
            def fix2(t):
                t = re.sub(r"\bI (?=[a-ząćęłńóśźż])(?!stopnia|gatunku|klasy|rzędu)", "1 ", t)
                for a, b in OCR_FIX:
                    t = t.replace(a, b)
                return t.replace(" ,", ",").replace("( ", "(").replace(" )", ")")
            for k in ("q", "q2"):
                if k in q:
                    q[k] = fix2(q[k])
            if q.get("a"):
                q["a"] = [fix2(a) for a in q["a"]]
    known = {nkey(q) for q in allq if not q.get("_ocr") and q["mode"] == "txt"}
    before = len(allq)
    allq = [q for q in allq if not (q.get("_ocr") and q["mode"] == "txt" and nkey(q) in known)]
    print("duplikaty OCR względem arkuszy tekstowych:", before - len(allq))
    # deduplikacja (zostaje najnowsze wystąpienie)
    seen, uniq, dups = {}, [], 0
    for q in sorted(allq, key=lambda q: sheets[q["s"]]["id"].split("-", 1)[1], reverse=True):
        if q["_h"] in seen:
            dups += 1
            if q.get("img"):
                try: os.remove(os.path.join(IMG, q["img"]))
                except OSError: pass
            continue
        seen[q["_h"]] = 1
        uniq.append(q)
    uniq.sort(key=lambda q: q["id"])
    why = {}
    for q in uniq:
        if "_why" in q:
            why[q["_why"]] = why.get(q["_why"], 0) + 1
    debug = [{k: v for k, v in q.items()} for q in uniq]
    json.dump({"sheets": sheets, "questions": debug}, open(os.path.join(OUT, "_debug.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    final = []
    for q in uniq:
        if q["c"] is None:
            continue
        final.append({k: v for k, v in q.items() if not k.startswith("_") and k not in ("mode", "n")})
    json.dump({"sheets": sheets, "questions": final}, open(os.path.join(OUT, "questions.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"\nRazem {len(allq)}, duplikaty {dups}, unikalne {len(uniq)}")
    print("tryby:", {m: sum(1 for q in uniq if q["mode"] == m) for m in ("txt", "mix", "img")})
    print("powody pełnego wycinka:", why)
    print("bez klucza:", sum(1 for q in uniq if q["c"] is None))
    print("PROBLEMY:")
    for p in allp:
        print("  ", p)


main()
