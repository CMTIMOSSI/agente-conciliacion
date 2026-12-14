import re, sys
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.lib import colors
src, dst = sys.argv[1], sys.argv[2]
md = open(src, encoding="utf-8").read()
st = getSampleStyleSheet()
def inline(t):
    t = t.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
bloques = re.split(r"\n(?=## Página )", md)
story = []
for i, b in enumerate(bloques):
    if i > 1: story.append(PageBreak())
    tabla = []
    for linea in b.splitlines() + [""]:
        if linea.startswith("|"):
            if not re.match(r"^\|[-| ]+\|$", linea):
                tabla.append([Paragraph(inline(c.strip()), st["BodyText"]) for c in linea.strip("|").split("|")])
            continue
        if tabla:
            t = Table(tabla, repeatRows=1); t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),0.4,colors.grey),("BACKGROUND",(0,0),(-1,0),colors.whitesmoke)]))
            story += [t, Spacer(1,6)]; tabla = []
        if linea.startswith("# "): story.append(Paragraph(inline(linea[2:]), st["Title"]))
        elif linea.startswith("## "): story.append(Paragraph(inline(linea[3:]), st["Heading2"]))
        elif re.match(r"^(- |\d+\. )", linea): story.append(Paragraph("• " + inline(re.sub(r"^(- |\d+\. )","",linea)), st["BodyText"]))
        elif linea.strip(): story.append(Paragraph(inline(linea), st["BodyText"]))
        else: story.append(Spacer(1,4))
SimpleDocTemplate(dst, pagesize=A4, title="Manual de imputación contable de préstamos").build(story)
