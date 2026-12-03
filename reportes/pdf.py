from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

AZUL = colors.HexColor("#1F4E79")


def calidad_pdf(ej, filas):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            title=f"Reporte de calidad #{ej.id}")
    est = getSampleStyleSheet()
    n = ParagraphStyle("n", parent=est["Normal"], fontSize=9.5, leading=13)
    h = ParagraphStyle("h", parent=est["Title"], textColor=AZUL, fontSize=15)
    capa = ej.capa
    total = sum(f["errores"] for f in filas)
    resueltos = sum(f["corregidos"] + f["excepciones"] for f in filas)
    el = [Paragraph("Reporte de calidad cartográfica", h),
          Paragraph(f"<b>Proyecto:</b> {capa.proyecto} · <b>Cliente:</b> {capa.proyecto.cliente}", n),
          Paragraph(f"<b>Capa:</b> {capa.nombre} ({capa.cantidad:,} objetos) · <b>Estado:</b> {capa.get_estado_display()}".replace(",", " "), n),
          Paragraph(f"<b>Validación #{ej.id}:</b> {timezone.localtime(ej.inicio):%d/%m/%Y %H:%M} · duración {ej.segundos} s · "
                    f"ejecutada por {ej.usuario.get_full_name() if ej.usuario else '—'}", n),
          Spacer(1, 10),
          Paragraph(f"Se aplicaron {len(filas)} reglas de calidad y se detectaron <b>{total}</b> observaciones, de las cuales "
                    f"<b>{resueltos}</b> fueron corregidas o justificadas con criterio territorial.", n),
          Spacer(1, 10)]
    datos = [["Regla", "Descripción", "Detectados", "Pendientes", "Corregidos", "Excepciones", "Tiempo (s)"]]
    for f in filas:
        datos.append([f["codigo"], Paragraph(f["nombre"], n), f["errores"], f["pendientes"], f["corregidos"], f["excepciones"], f"{f['segundos']}"])
    t = Table(datos, colWidths=[1.5 * cm, 5.6 * cm, 1.9 * cm, 1.9 * cm, 1.9 * cm, 2 * cm, 1.7 * cm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), AZUL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8EA9C1")),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")])]))
    el += [t, Spacer(1, 14), Paragraph("Generado por SIGECEN – GeoCenso Consultora.", n)]
    doc.build(el)
    return buf.getvalue()
