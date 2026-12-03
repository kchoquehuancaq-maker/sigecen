"""Generación de la propuesta económica en PDF (RF-05)."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

AZUL = colors.HexColor("#1F4E79")


def cotizacion_pdf(cot):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            title=f"Cotización COT-{cot.id:04d}")
    est = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=est["Title"], textColor=AZUL, fontSize=16, spaceAfter=2)
    sub = ParagraphStyle("s", parent=est["Normal"], textColor=colors.grey, fontSize=9)
    n = ParagraphStyle("n", parent=est["Normal"], fontSize=9.5, leading=13)
    p = cot.proyecto
    elementos = [
        Paragraph("GeoCenso Consultora", h),
        Paragraph("Información geográfica confiable para que ningún habitante quede fuera del mapa", sub),
        Spacer(1, 12),
        Paragraph(f"<b>PROPUESTA ECONÓMICA COT-{cot.id:04d}</b>", n),
        Paragraph(f"Fecha: {cot.fecha:%d/%m/%Y} · Validez: {cot.validez_dias} días · Estado: {cot.get_estado_display()}", n),
        Spacer(1, 8),
        Paragraph(f"<b>Cliente:</b> {p.cliente.razon_social} ({p.cliente.pais})", n),
        Paragraph(f"<b>Proyecto:</b> {p.nombre}", n),
        Spacer(1, 12),
    ]
    filas = [["Línea de servicio", "Descripción", "Unidad", "Cantidad", "P. unitario", "Subtotal"]]
    for l in cot.lineas.all():
        filas.append([Paragraph(l.get_linea_servicio_display(), n), Paragraph(l.descripcion, n), l.unidad,
                      f"{l.cantidad:,.2f}", f"{l.precio_unitario:,.2f}", f"{l.subtotal:,.2f}"])
    filas.append(["", "", "", "", "TOTAL", f"{cot.moneda} {cot.total:,.2f}"])
    t = Table(filas, colWidths=[3.6 * cm, 5.4 * cm, 1.6 * cm, 1.8 * cm, 2 * cm, 2.6 * cm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -2), 0.4, colors.HexColor("#8EA9C1")),
        ("FONTNAME", (4, -1), (-1, -1), "Helvetica-Bold"), ("LINEABOVE", (4, -1), (-1, -1), 1, AZUL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F2F6FA")]),
    ]))
    elementos += [t, Spacer(1, 14),
                  Paragraph("<b>Condiciones de pago:</b> anticipo del 30 % al 40 % a la firma del contrato y saldo contra "
                            "entrega y conformidad de los productos. Los trabajos se rigen por un acuerdo de confidencialidad "
                            "sobre los datos censales.", n)]
    if cot.observaciones:
        elementos += [Spacer(1, 6), Paragraph(f"<b>Observaciones:</b> {cot.observaciones}", n)]
    doc.build(elementos)
    return buf.getvalue()
