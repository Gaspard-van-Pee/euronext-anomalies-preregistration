#!/usr/bin/env python3
"""Rend un fichier Markdown du projet en PDF (A4, police serif, tables encadrées).
Usage : python3 build_pdf.py entree.md sortie.pdf [--compact]
  --compact : résumé de deux pages (la police descend de 0,1 pt en 0,1 pt si le texte déborde)
Les largeurs de colonnes de chaque table sont calculées à partir de son contenu : rien ne sort du cadre.
Dépendances : pip install markdown weasyprint
"""
import sys
import markdown
from weasyprint import HTML

CSS = """
@page { size: A4; margin: 17mm 15mm 17mm 15mm;
  @bottom-center { content: counter(page) " / " counter(pages); font-family: "DejaVu Serif", serif; font-size: 8.5pt; color: #444; } }
body { font-family: "DejaVu Serif", Georgia, serif; font-size: 9.6pt; line-height: 1.32; color: #111; }
h1 { font-size: 15pt; margin: 14pt 0 6pt 0; }
h2 { font-size: 12pt; margin: 12pt 0 5pt 0; border-bottom: 0.6pt solid #999; padding-bottom: 2pt; }
h3 { font-size: 10.5pt; margin: 9pt 0 4pt 0; }
p { margin: 0 0 5pt 0; text-align: justify; }
ul, ol { margin: 0 0 5pt 0; padding-left: 16pt; }
li { margin-bottom: 2.5pt; text-align: justify; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 7pt 0; font-size: 8.7pt; page-break-inside: auto; }
th, td { border: 0.5pt solid #777; padding: 3pt 4pt; vertical-align: top; text-align: left; }
th { background: #eee; }
tr { page-break-inside: auto; }
tr.keep { page-break-inside: avoid; break-inside: avoid; }
td, th { overflow-wrap: anywhere; word-break: normal; hyphens: auto; }
table { table-layout: fixed; }
img { max-width: 100%; }
pre, code { white-space: pre-wrap; overflow-wrap: anywhere; }
thead { display: table-header-group; }
h1, h2, h3 { }
p, li { orphans: 2; widows: 2; }
hr { border: 0; border-top: 0.5pt solid #bbb; margin: 8pt 0; }
code { font-family: inherit; }
"""

src, dst = sys.argv[1], sys.argv[2]
compact = "--compact" in sys.argv
wide = "--table4" in sys.argv
if compact:
    CSS = CSS.replace("margin: 17mm 15mm 17mm 15mm", "margin: 12mm 13mm 12mm 13mm").replace("font-size: 9.6pt; line-height: 1.32", "font-size: 8.7pt; line-height: 1.22").replace("h2 { font-size: 12pt; margin: 12pt 0 5pt 0", "h2 { font-size: 10.5pt; margin: 6pt 0 3pt 0").replace("h1 { font-size: 15pt; margin: 14pt 0 6pt 0", "h1 { font-size: 12.5pt; margin: 0 0 4pt 0").replace("p { margin: 0 0 5pt 0", "p { margin: 0 0 3pt 0").replace("font-size: 8.7pt; line-height: 1.22","font-size: 9.1pt; line-height: 1.26")
if wide:
    CSS += "table { table-layout: fixed; } th:nth-child(1), td:nth-child(1) { width: 15%; } th:nth-child(2), td:nth-child(2) { width: 29%; } th:nth-child(3), td:nth-child(3) { width: 19%; } th:nth-child(4), td:nth-child(4) { width: 37%; }"
text = open(src, encoding="utf-8").read()
import re
# noms de fichiers : les underscores ne sont pas des indices
text = re.sub(r"\b([A-Za-z0-9]+(?:_[A-Za-z0-9]+)+\.(?:md|pdf|py|txt|eml|png))", lambda m: m.group(1).replace("_", "&#95;"), text)
text = re.sub(r"^(\s*)- \[ \] ", r"\1- ☐ ", text, flags=re.M)
text = re.sub(r"^(\s*)- \[x\] ", r"\1- ☑ ", text, flags=re.M)
# indices et exposants entre accolades convertis avant markdown, pour que l'emphase ne consomme pas les tirets bas
text = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", text)
text = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", text)
text = re.sub(r"</sup>_([A-Za-z0-9]{1,3})\b", r"</sup><sub>\1</sub>", text)
html = markdown.markdown(text, extensions=["tables", "sane_lists"])
# indice long dans une cellule de table : point de coupure autorisé après le trait d'union
html = re.sub(r"(<sub>\d{4}-)(\d{4}</sub>)", r"\1<wbr>\2", html)
# le texte en police de code (noms de tables, de champs) garde ses tirets bas
html = re.sub(r"<code>(.*?)</code>", lambda m: "<code>" + m.group(1).replace("_", "&#95;") + "</code>", html, flags=re.S)
html = html.replace("&amp;#95;", "&#95;")
# notation : indices et exposants en vrais indices/exposants dans le PDF
import re
html = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", html)
html = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", html)
html = re.sub(r"\^(pré)(?=[\s_×,;\)\.<])", r"<sup>\1</sup>", html)
def _indice(m):
    # PX_LAST, FILING_STATUS : nom de champ en majuscules, pas un indice
    if m.group(1).isupper() and len(m.group(1)) >= 3 and m.string[m.start() - 1].isupper():
        return m.group(0)
    return "<sub>" + m.group(1) + "</sub>"
html = re.sub(r"(?<=[A-Za-z0-9é\)ΔβαδθγπεσρΣλ])_([A-Za-zéèô0-9]{1,12})(?=[\s,;:\)\.<·|×\]\[⌉]|$)", _indice, html)
# largeurs de colonnes : proportionnelles au contenu moyen de chaque colonne (tables fixes, rien ne sort du cadre)
def _widths(tbl):
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbl, flags=re.S)
    cols = {}
    for r in rows:
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)
        for j, c in enumerate(cells):
            t = re.sub(r"<[^>]+>", "", c)
            longest = max([len(w) for w in t.split()] or [0])
            cols.setdefault(j, []).append((len(t), longest))
    if not cols:
        return tbl
    n = len(cols)
    # largeur minimale : le mot le plus long de la colonne tient sur une ligne (plafonné à 13 caractères)
    mins = [min(100 * (min(max(max(b for a, b in cols[j]), 4), 13) * 1.95 + 3.2) / 180, 30) for j in range(n)]
    w = [max(sum(a for a, b in cols[j]) / len(cols[j]), 4.0) ** 0.62 for j in range(n)]
    pct = [100 * x / sum(w) for x in w]
    for _ in range(20):
        low = [j for j in range(n) if pct[j] < mins[j]]
        if not low:
            break
        free = [j for j in range(n) if j not in low]
        rest = 100 - sum(mins[j] for j in low)
        tw = sum(w[j] for j in free) or 1
        for j in low:
            pct[j] = mins[j]
        for j in free:
            pct[j] = rest * w[j] / tw
    pct = [round(p, 1) for p in pct]
    cg = "<colgroup>" + "".join(f"<col style='width:{p}%'>" for p in pct) + "</colgroup>"
    return tbl.replace("<table>", "<table>" + cg, 1)
if not wide:
    html = re.sub(r"<table>.*?</table>", lambda m: _widths(m.group(0)), html, flags=re.S)
# lignes de table courtes : jamais coupées entre deux pages ; les très longues peuvent l'être
html = re.sub(r"<tr>(.*?)</tr>", lambda m: ("<tr class='keep'>" if len(re.sub(r'<[^>]+>','',m.group(1)))<650 else "<tr>")+m.group(1)+"</tr>", html, flags=re.S)
import re as _re
_m=_re.search(r"^#\s+(.+)$", text, _re.M); _title=_m.group(1).strip() if _m else src
def _doc(css):
    return HTML(string=f"<html lang='fr'><head><meta charset='utf-8'><title>{_title}</title><meta name='author' content='Gaspard van Pée'><style>{css}</style></head><body>{html}</body></html>").render()
doc = _doc(CSS)
if compact:
    # le résumé tient en deux pages : la police descend par pas de 0,1 pt si nécessaire (jamais sous 8,6 pt)
    size = 9.1
    while len(doc.pages) > 2 and size > 8.65:
        size = round(size - 0.1, 1)
        doc = _doc(CSS.replace("font-size: 9.1pt; line-height: 1.26", f"font-size: {size}pt; line-height: 1.26"))
doc.write_pdf(dst)
print("ok", dst, len(doc.pages), "pages")
