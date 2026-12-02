import sys, os, pymupdf
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
Z = 3.0
for f in sorted(os.listdir(src)):
    if not f.endswith(".pdf") or f.endswith("-k.pdf"):
        continue
    doc = pymupdf.open(os.path.join(src, f))
    if sum(len(doc[i].get_text()) for i in range(1, len(doc))) > 2000:
        continue  # ma zwykły tekst
    for pn in range(1, len(doc)):
        pix = doc[pn].get_pixmap(matrix=pymupdf.Matrix(Z, Z), alpha=False)
        pix.save(os.path.join(out, f"{f[:-4]}_p{pn:02d}.png"))
    print(f, len(doc), "stron; obrazow rastrowych:", sum(len(doc[i].get_images()) for i in range(len(doc))))
