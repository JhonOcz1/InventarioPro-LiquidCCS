"""
export_service.py - Módulo para la exportación e impresión del inventario (Compatible con Android APK y PC)
Incluye soporte para ReportLab (PC) y motor PDF 100% Python Puro integrado (Android/Móvil sin dependencias C),
además de generación de HTML imprimible y resumen de texto calculado según arbitraje cambiario BCV/Reposición.
"""

import os
from datetime import datetime
from typing import List, Dict, Any, Optional
import database


def get_export_dir() -> str:
    """Crea y retorna la carpeta donde se guardan las exportaciones (compatible con Android y PC)."""
    export_dir = os.path.join(database.get_writable_app_dir(), "exportaciones")
    os.makedirs(export_dir, exist_ok=True)
    return export_dir


def _resolver_tasa_repo(tasa_reposicion: Optional[float]) -> float:
    if tasa_reposicion is not None and tasa_reposicion > 0:
        return float(tasa_reposicion)
    return database.obtener_tasas()["tasa_reposicion"]


def _generar_pdf_puro_python(
    pdf_path: str,
    productos: List[Dict[str, Any]],
    tasa_bcv: float,
    tasa_reposicion: Optional[float] = None,
    filtro_aplicado: str = "",
) -> str:
    """
    Generador de PDF 1.4 apaisado (landscape 792x612 pt) escrito en Python 100% puro.
    No requiere librerías en C (como Pillow o ReportLab), funcionando nativamente en Android APK.
    """
    t_repo = _resolver_tasa_repo(tasa_reposicion)

    def esc_pdf(texto: str) -> str:
        limpio = texto.encode("latin-1", errors="replace").decode("latin-1")
        return limpio.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")
    bcv_str = database.formatear_bs(tasa_bcv)
    repo_str = database.formatear_bs(t_repo)

    filas_por_pagina = 32
    paginas_datos = [productos[i:i + filas_por_pagina] for i in range(0, max(1, len(productos)), filas_por_pagina)]

    total_unidades = 0
    total_valor_bcv_usd = 0.0
    total_valor_bs_repo = 0.0
    for p in productos:
        cant = p["cantidad"]
        total_unidades += cant
        if cant > 0:
            calc = database.calcular_precios_producto(p, tasa_bcv, t_repo)
            if calc["tiene_precio"]:
                total_valor_bcv_usd += calc["precio_venta_bcv_usd"] * cant
                total_valor_bs_repo += calc["monto_bs_reposicion"] * cant

    total_bs_str = database.formatear_bs(total_valor_bs_repo)

    objetos_pdf = []

    def agregar_objeto(contenido_bytes: bytes) -> int:
        objetos_pdf.append(contenido_bytes)
        return len(objetos_pdf)

    agregar_objeto(b"")  # 1: Catalog
    agregar_objeto(b"")  # 2: Pages
    font_reg_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids = []
    num_paginas = len(paginas_datos)

    for idx_pag, lote in enumerate(paginas_datos, start=1):
        lineas_cmd = []
        lineas_cmd.append("0.06 0.09 0.16 rg")
        lineas_cmd.append(f"BT /F2 14 Tf 30 572 Td ({esc_pdf('REPORTE OFICIAL DE INVENTARIO - REM')}) Tj ET")
        sub = (
            f"Fecha: {fecha_actual} | BCV: {bcv_str} | Reposicion: {repo_str} | "
            f"Articulos: {len(productos)} | Pagina {idx_pag}/{num_paginas}"
        )
        if filtro_aplicado:
            sub += f" | Filtro: {filtro_aplicado}"
        lineas_cmd.append("0.28 0.33 0.41 rg")
        lineas_cmd.append(f"BT /F1 8 Tf 30 556 Td ({esc_pdf(sub)}) Tj ET")

        y_top = 536
        lineas_cmd.append("0.06 0.09 0.16 rg")
        lineas_cmd.append(f"30 {y_top} 732 16 re f")
        lineas_cmd.append("1 1 1 rg")
        lineas_cmd.append(f"BT /F2 8 Tf 35 {y_top + 4} Td ({esc_pdf('SKU')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 90 {y_top + 4} Td ({esc_pdf('DESCRIPCION DEL ARTICULO')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 385 {y_top + 4} Td ({esc_pdf('STOCK')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 428 {y_top + 4} Td ({esc_pdf('BASE ($)')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 490 {y_top + 4} Td ({esc_pdf('AJUST. BCV ($)')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 565 {y_top + 4} Td ({esc_pdf('REPOS. (Bs)')}) Tj ET")
        lineas_cmd.append(f"BT /F2 8 Tf 655 {y_top + 4} Td ({esc_pdf('UBICACION')}) Tj ET")

        y = y_top - 14
        for idx_fila, p in enumerate(lote):
            if idx_fila % 2 == 1:
                lineas_cmd.append("0.97 0.98 0.99 rg")
                lineas_cmd.append(f"30 {y - 3} 732 14 re f")

            cant = p["cantidad"]
            calc = database.calcular_precios_producto(p, tasa_bcv, t_repo)
            base_s = calc["precio_base_str"] if calc["tiene_precio"] else "Sin precio"
            aj_s = calc["precio_venta_bcv_usd_str"] if calc["tiene_precio"] else "Sin precio"
            bs_s = calc["monto_bs_reposicion_str"] if calc["tiene_precio"] else "Sin precio"
            ubic_s = (p["ubicacion_nota"] or "-")[:18]
            nombre_s = (p["nombre"] or "")[:52]

            lineas_cmd.append("0.12 0.16 0.23 rg")
            lineas_cmd.append(f"BT /F2 8 Tf 35 {y} Td ({esc_pdf(p['sku'])}) Tj ET")
            lineas_cmd.append(f"BT /F1 8 Tf 90 {y} Td ({esc_pdf(nombre_s)}) Tj ET")
            lineas_cmd.append("0.02 0.59 0.41 rg" if cant > 0 else "0.86 0.15 0.15 rg")
            lineas_cmd.append(f"BT /F2 8 Tf 392 {y} Td ({esc_pdf(str(cant))}) Tj ET")
            lineas_cmd.append("0.12 0.16 0.23 rg")
            lineas_cmd.append(f"BT /F1 8 Tf 428 {y} Td ({esc_pdf(base_s)}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 490 {y} Td ({esc_pdf(aj_s)}) Tj ET")
            lineas_cmd.append(f"BT /F1 8 Tf 565 {y} Td ({esc_pdf(bs_s)}) Tj ET")
            lineas_cmd.append(f"BT /F1 8 Tf 655 {y} Td ({esc_pdf(ubic_s)}) Tj ET")
            y -= 14

        if idx_pag == num_paginas:
            resumen = (
                f"RESUMEN TOTAL: Stock fisico: {total_unidades} unidades | "
                f"Valor Ajustado BCV: ${total_valor_bcv_usd:,.2f} USD ({total_bs_str})"
            )
            lineas_cmd.append("0.06 0.09 0.16 rg")
            lineas_cmd.append(f"BT /F2 9 Tf 30 {max(28, y - 10)} Td ({esc_pdf(resumen)}) Tj ET")

        stream_bytes = "\n".join(lineas_cmd).encode("latin-1", errors="replace")
        content_id = agregar_objeto(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream"
        )
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_id = agregar_objeto(page_dict)
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objetos_pdf[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos_pdf[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for idx, obj_bytes in enumerate(objetos_pdf, start=1):
        offsets.append(len(salida))
        salida.extend(f"{idx} 0 obj\n".encode("ascii"))
        salida.extend(obj_bytes)
        salida.extend(b"\nendobj\n")

    xref_pos = len(salida)
    salida.extend(f"xref\n0 {len(objetos_pdf) + 1}\n".encode("ascii"))
    salida.extend(b"0000000000 65535 f \n")
    for off in offsets:
        salida.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    salida.extend(
        f"trailer\n<< /Size {len(objetos_pdf) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )

    with open(pdf_path, "wb") as f:
        f.write(salida)

    return pdf_path


def exportar_inventario_pdf(
    productos: List[Dict[str, Any]],
    tasa_bcv: float,
    tasa_reposicion: Optional[float] = None,
    filtro_aplicado: str = "",
) -> str:
    """
    Genera un archivo PDF profesional apaisado (landscape) con los precios calculados por arbitraje.
    Utiliza ReportLab si está disponible en PC, o el motor PDF puro Python en Android APK.
    """
    t_repo = _resolver_tasa_repo(tasa_reposicion)
    export_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_filename = f"Inventario_{timestamp}.pdf"
    pdf_path = os.path.join(export_dir, pdf_filename)

    try:
        from reportlab.lib.pagesizes import letter, landscape
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

        doc = SimpleDocTemplate(
            pdf_path,
            pagesize=landscape(letter),
            rightMargin=25,
            leftMargin=25,
            topMargin=25,
            bottomMargin=25,
        )

        elements = []
        styles = getSampleStyleSheet()

        titulo_style = ParagraphStyle(
            "TituloDoc",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=17,
            leading=21,
            textColor=colors.HexColor("#0F172A"),
            alignment=0,
        )
        subtitulo_style = ParagraphStyle(
            "SubtituloDoc",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
        )
        cell_style = ParagraphStyle(
            "CellText",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1E293B"),
        )
        cell_bold_style = ParagraphStyle(
            "CellBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#0F172A"),
        )
        header_cell_style = ParagraphStyle(
            "HeaderCell",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        )

        fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")
        bcv_str = database.formatear_bs(tasa_bcv)
        repo_str = database.formatear_bs(t_repo)

        elements.append(Paragraph("REPORTE OFICIAL DE INVENTARIO Y ARBITRAJE CAMBIARIO", titulo_style))
        filtro_info = f" | Filtro: {filtro_aplicado}" if filtro_aplicado else ""
        elements.append(
            Paragraph(
                f"Fecha: <b>{fecha_actual}</b> | BCV: <b>{bcv_str}</b> | Reposición: <b>{repo_str}</b> | "
                f"Artículos: <b>{len(productos)}</b>{filtro_info}",
                subtitulo_style,
            )
        )
        elements.append(Spacer(1, 12))

        headers = [
            Paragraph("SKU", header_cell_style),
            Paragraph("DESCRIPCIÓN DEL ARTÍCULO", header_cell_style),
            Paragraph("STOCK", header_cell_style),
            Paragraph("BASE ($)", header_cell_style),
            Paragraph("AJUST. BCV ($)", header_cell_style),
            Paragraph("REPOSICIÓN (Bs)", header_cell_style),
            Paragraph("COSTO ($)", header_cell_style),
            Paragraph("UBICACIÓN / NOTA", header_cell_style),
        ]

        data = [headers]
        total_unidades = 0
        total_valor_bcv_usd = 0.0
        total_valor_bs_repo = 0.0

        for p in productos:
            cant = p["cantidad"]
            total_unidades += cant
            calc = database.calcular_precios_producto(p, tasa_bcv, t_repo)

            if cant > 0 and calc["tiene_precio"]:
                total_valor_bcv_usd += calc["precio_venta_bcv_usd"] * cant
                total_valor_bs_repo += calc["monto_bs_reposicion"] * cant

            costo_usd_str = database.formatear_usd(p["costo_usd"]) if p.get("costo_usd") else "-"
            ubicacion = p["ubicacion_nota"] or "-"
            stock_texto = f"<b>{cant}</b>" if cant > 0 else "<font color='#DC2626'><b>0</b></font>"

            data.append(
                [
                    Paragraph(p["sku"], cell_bold_style),
                    Paragraph(p["nombre"], cell_style),
                    Paragraph(stock_texto, cell_style),
                    Paragraph(calc["precio_base_str"], cell_style),
                    Paragraph(f"<b>{calc['precio_venta_bcv_usd_str']}</b>", cell_style),
                    Paragraph(calc["monto_bs_reposicion_str"], cell_style),
                    Paragraph(costo_usd_str, cell_style),
                    Paragraph(ubicacion, cell_style),
                ]
            )

        col_widths = [55, 255, 42, 60, 70, 90, 55, 115]
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FAFC")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(t)
        elements.append(Spacer(1, 14))

        resumen_text = (
            f"<b>RESUMEN GENERAL:</b> Unidades en existencia física: <b>{total_unidades}</b> | "
            f"Valoración Ajustada BCV: <b>${total_valor_bcv_usd:,.2f} USD</b> "
            f"(<b>{database.formatear_bs(total_valor_bs_repo)}</b>)"
        )
        elements.append(Paragraph(resumen_text, subtitulo_style))

        doc.build(elements)
        return pdf_path
    except Exception:
        return _generar_pdf_puro_python(pdf_path, productos, tasa_bcv, t_repo, filtro_aplicado)


def exportar_inventario_html(
    productos: List[Dict[str, Any]],
    tasa_bcv: float,
    tasa_reposicion: Optional[float] = None,
) -> str:
    """
    Genera un archivo HTML optimizado para imprimir desde el navegador (Ctrl+P o menú de impresión móvil).
    """
    t_repo = _resolver_tasa_repo(tasa_reposicion)
    export_dir = get_export_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_filename = f"Inventario_Imprimir_{timestamp}.html"
    html_path = os.path.join(export_dir, html_filename)

    fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")
    bcv_str = database.formatear_bs(tasa_bcv)
    repo_str = database.formatear_bs(t_repo)

    filas_html = []
    total_unidades = 0
    total_valor_bcv_usd = 0.0
    total_valor_bs_repo = 0.0

    for p in productos:
        cant = p["cantidad"]
        total_unidades += cant
        calc = database.calcular_precios_producto(p, tasa_bcv, t_repo)

        if cant > 0 and calc["tiene_precio"]:
            total_valor_bcv_usd += calc["precio_venta_bcv_usd"] * cant
            total_valor_bs_repo += calc["monto_bs_reposicion"] * cant

        costo_usd = database.formatear_usd(p["costo_usd"]) if p.get("costo_usd") else "-"
        ubicacion = p["ubicacion_nota"] or "-"
        badge_class = "badge-stock" if cant > 0 else "badge-empty"

        fila = f"""
        <tr>
            <td class="sku">{p['sku']}</td>
            <td class="nombre">{p['nombre']}</td>
            <td class="cant"><span class="{badge_class}">{cant}</span></td>
            <td class="precio">{calc['precio_base_str']}</td>
            <td class="precio-bcv">{calc['precio_venta_bcv_usd_str']}</td>
            <td class="precio-bs">{calc['monto_bs_reposicion_str']}</td>
            <td class="costo">{costo_usd}</td>
            <td class="ubicacion">{ubicacion}</td>
        </tr>
        """
        filas_html.append(fila)

    total_bs_str = database.formatear_bs(total_valor_bs_repo)

    html_content = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Reporte de Inventario - REM</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            margin: 20px;
            color: #1e293b;
            background-color: #ffffff;
        }}
        .header {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 16px; }}
        h1 {{ margin: 0 0 6px 0; font-size: 20px; color: #0f172a; text-transform: uppercase; }}
        .meta {{ font-size: 13px; color: #64748b; }}
        .meta strong {{ color: #0f172a; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 10px; }}
        th {{ background-color: #0f172a; color: white; text-align: left; padding: 8px 6px; font-size: 11px; text-transform: uppercase; }}
        td {{ padding: 6px; border-bottom: 1px solid #e2e8f0; }}
        tr:nth-child(even) {{ background-color: #f8fafc; }}
        .sku {{ font-weight: bold; color: #2563eb; width: 75px; }}
        .cant {{ text-align: center; width: 55px; }}
        .badge-stock {{ background: #dcfce7; color: #15803d; padding: 2px 6px; border-radius: 4px; font-weight: bold; }}
        .badge-empty {{ background: #fee2e2; color: #b91c1c; padding: 2px 6px; border-radius: 4px; font-weight: bold; }}
        .precio {{ font-weight: 600; text-align: right; width: 78px; }}
        .precio-bcv {{ font-weight: bold; color: #047857; text-align: right; width: 85px; }}
        .precio-bs {{ color: #0284c7; font-weight: 600; text-align: right; width: 105px; }}
        .costo {{ color: #64748b; text-align: right; width: 70px; }}
        .ubicacion {{ color: #475569; width: 110px; font-size: 11px; }}
        .footer {{ margin-top: 20px; padding-top: 12px; border-top: 2px solid #e2e8f0; font-size: 13px; font-weight: 500; }}
        .no-print-bar {{ margin-bottom: 15px; padding: 10px; background: #e0f2fe; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; }}
        button {{ background: #0284c7; color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: bold; cursor: pointer; }}
        button:hover {{ background: #0369a1; }}
        @media print {{
            .no-print-bar {{ display: none; }}
            body {{ margin: 0; }}
            th {{ background-color: #0f172a !important; -webkit-print-color-adjust: exact; }}
        }}
    </style>
</head>
<body>
    <div class="no-print-bar">
        <span><strong>Vista previa de impresión de Inventario</strong></span>
        <button onclick="window.print()">Imprimir Reporte</button>
    </div>
    <div class="header">
        <h1>Reporte de Inventario - REM</h1>
        <div class="meta">
            Fecha: <strong>{fecha_actual}</strong> |
            BCV: <strong>{bcv_str}</strong> |
            Reposición: <strong>{repo_str}</strong> |
            Artículos listados: <strong>{len(productos)}</strong>
        </div>
    </div>

    <table>
        <thead>
            <tr>
                <th>SKU</th>
                <th>Descripción del Producto</th>
                <th style="text-align:center;">Stock</th>
                <th style="text-align:right;">Base ($)</th>
                <th style="text-align:right;">Ajust. BCV ($)</th>
                <th style="text-align:right;">Reposición (Bs)</th>
                <th style="text-align:right;">Costo ($)</th>
                <th>Ubicación / Nota</th>
            </tr>
        </thead>
        <tbody>
            {"".join(filas_html)}
        </tbody>
    </table>

    <div class="footer">
        <strong>RESUMEN:</strong> Unidades físicas en stock: <strong>{total_unidades}</strong> |
        Valoración Ajustada BCV: <strong>${total_valor_bcv_usd:,.2f} USD</strong> ({total_bs_str})
    </div>
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return html_path


def generar_resumen_texto(
    productos: List[Dict[str, Any]],
    tasa_bcv: float,
    tasa_reposicion: Optional[float] = None,
) -> str:
    """Genera un listado en texto limpio con Precio Base, Ajustado BCV y Total Bs Reposición."""
    t_repo = _resolver_tasa_repo(tasa_reposicion)
    fecha_actual = datetime.now().strftime("%d/%m/%Y %I:%M %p")
    lineas = [
        f"*INVENTARIO REM* ({fecha_actual})",
        f"BCV: {database.formatear_bs(tasa_bcv)} | Reposición: {database.formatear_bs(t_repo)} | Artículos: {len(productos)}",
        "-" * 42,
    ]
    for p in productos:
        cant = p["cantidad"]
        calc = database.calcular_precios_producto(p, tasa_bcv, t_repo)
        if calc["tiene_precio"]:
            precio_txt = (
                f"Base: {calc['precio_base_str']} | "
                f"BCV Ajust.: {calc['precio_venta_bcv_usd_str']} | "
                f"{calc['monto_bs_reposicion_str']}"
            )
        else:
            precio_txt = "Sin precio"
        lineas.append(f"• [{p['sku']}] {p['nombre']} | Stock: {cant} | {precio_txt}")
    return "\n".join(lineas)


# =========================================================================
# EXPORTACIÓN E IMPRESIÓN DE TICKET DE COMPRA Y FACTURA FISCAL (+16% POR PRODUCTO)
# =========================================================================
def exportar_compra_pdf(compra: Dict[str, Any], modo_fiscal: bool = False) -> str:
    """
    Genera un PDF 1.4 profesional (100% Python puro, compatible con Android APK y PC)
    para el Ticket de Compra o la Factura Fiscal (+16% aplicado a cada producto).
    """
    export_dir = get_export_dir()
    es_fisc = bool(modo_fiscal or compra.get("es_fiscal"))
    if not modo_fiscal:
        es_fisc = False

    codigo_doc = (compra.get("nro_factura_fiscal") or compra.get("codigo_ticket") or "COMPRA") if es_fisc else (compra.get("codigo_ticket") or "TICKET")
    prefijo_archivo = "Factura_Fiscal" if es_fisc else "Ticket_Compra"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_path = os.path.join(export_dir, f"{prefijo_archivo}_{codigo_doc}_{timestamp}.pdf")

    def esc_pdf(texto: str) -> str:
        limpio = str(texto).encode("latin-1", errors="replace").decode("latin-1")
        return limpio.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    items = compra.get("items") or []
    filas_por_pagina = 24
    paginas_datos = [items[i:i + filas_por_pagina] for i in range(0, max(1, len(items)), filas_por_pagina)]

    objetos_pdf = []

    def agregar_objeto(contenido_bytes: bytes) -> int:
        objetos_pdf.append(contenido_bytes)
        return len(objetos_pdf)

    agregar_objeto(b"")  # 1: Catalog
    agregar_objeto(b"")  # 2: Pages
    font_reg_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids = []
    num_paginas = len(paginas_datos)
    titulo_doc = f"FACTURA FISCAL (+16% POR PRODUCTO) - {codigo_doc}" if es_fisc else f"TICKET DE COMPRA - {codigo_doc}"
    fecha_doc = (compra.get("fecha_fiscal") or compra.get("fecha_hora") or "") if es_fisc else (compra.get("fecha_hora") or "")
    bcv_str = database.formatear_bs(compra.get("tasa_bcv"))
    repo_str = database.formatear_bs(compra.get("tasa_reposicion"))

    for idx_pag, lote in enumerate(paginas_datos, start=1):
        lineas_cmd = []
        # Encabezado
        if es_fisc:
            lineas_cmd.append("0.35 0.11 0.53 rg")
        else:
            lineas_cmd.append("0.01 0.35 0.55 rg")
        lineas_cmd.append(f"BT /F2 14 Tf 30 572 Td ({esc_pdf('REM - ' + titulo_doc)}) Tj ET")

        sub = (
            f"Fecha: {fecha_doc} | Tasa BCV: {bcv_str} | Multiplicador: {repo_str} | "
            f"Unidades: {compra.get('total_unidades', 0)} | Pagina {idx_pag}/{num_paginas}"
        )
        lineas_cmd.append("0.28 0.33 0.41 rg")
        lineas_cmd.append(f"BT /F1 8 Tf 30 556 Td ({esc_pdf(sub)}) Tj ET")

        y_top = 534
        lineas_cmd.append("0.06 0.09 0.16 rg")
        lineas_cmd.append(f"30 {y_top} 732 16 re f")
        lineas_cmd.append("1 1 1 rg")

        if es_fisc:
            lineas_cmd.append(f"BT /F2 7.5 Tf 34 {y_top + 4} Td ({esc_pdf('SKU')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 82 {y_top + 4} Td ({esc_pdf('PRODUCTO')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 300 {y_top + 4} Td ({esc_pdf('CANT')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 334 {y_top + 4} Td ({esc_pdf('BASE ($)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 392 {y_top + 4} Td ({esc_pdf('+16% ($)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 450 {y_top + 4} Td ({esc_pdf('UNIT+16%')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 515 {y_top + 4} Td ({esc_pdf('SUBT VENTA+16%')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 602 {y_top + 4} Td ({esc_pdf('MULTIPL +16% (Bs)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 7.5 Tf 698 {y_top + 4} Td ({esc_pdf('BCV +16% ($)')}) Tj ET")
        else:
            lineas_cmd.append(f"BT /F2 8 Tf 35 {y_top + 4} Td ({esc_pdf('SKU')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 90 {y_top + 4} Td ({esc_pdf('PRODUCTO')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 360 {y_top + 4} Td ({esc_pdf('CANT')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 402 {y_top + 4} Td ({esc_pdf('UNIT ($)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 472 {y_top + 4} Td ({esc_pdf('TOTAL VENTA ($)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 570 {y_top + 4} Td ({esc_pdf('TOTAL MULTIPL. (Bs)')}) Tj ET")
            lineas_cmd.append(f"BT /F2 8 Tf 680 {y_top + 4} Td ({esc_pdf('AJUSTADO BCV ($)')}) Tj ET")

        y = y_top - 14
        for idx_fila, it in enumerate(lote):
            if idx_fila % 2 == 1:
                lineas_cmd.append("0.97 0.98 0.99 rg")
                lineas_cmd.append(f"30 {y - 3} 732 14 re f")

            lineas_cmd.append("0.12 0.16 0.23 rg")
            cant = int(it["cantidad"])
            if es_fisc:
                nom = (it["nombre"] or "")[:38]
                lineas_cmd.append(f"BT /F2 7.5 Tf 34 {y} Td ({esc_pdf(it['sku'])}) Tj ET")
                lineas_cmd.append(f"BT /F1 7.5 Tf 82 {y} Td ({esc_pdf(nom)}) Tj ET")
                lineas_cmd.append(f"BT /F2 7.5 Tf 305 {y} Td ({esc_pdf(str(cant))}) Tj ET")
                lineas_cmd.append(f"BT /F1 7.5 Tf 334 {y} Td ({esc_pdf(database.formatear_usd(it['precio_venta_unit_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F1 7.5 Tf 392 {y} Td ({esc_pdf('+' + database.formatear_usd(it['iva_unit_venta_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F2 7.5 Tf 450 {y} Td ({esc_pdf(database.formatear_usd(it['unit_fiscal_venta_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F2 7.5 Tf 515 {y} Td ({esc_pdf(database.formatear_usd(it['subtotal_fiscal_venta_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F1 7.5 Tf 602 {y} Td ({esc_pdf(database.formatear_bs(it['subtotal_fiscal_mult_bs']))}) Tj ET")
                lineas_cmd.append("0.02 0.47 0.34 rg")
                lineas_cmd.append(f"BT /F2 7.5 Tf 698 {y} Td ({esc_pdf(database.formatear_usd(it['subtotal_fiscal_bcv_usd']))}) Tj ET")
            else:
                nom = (it["nombre"] or "")[:46]
                lineas_cmd.append(f"BT /F2 8 Tf 35 {y} Td ({esc_pdf(it['sku'])}) Tj ET")
                lineas_cmd.append(f"BT /F1 8 Tf 90 {y} Td ({esc_pdf(nom)}) Tj ET")
                lineas_cmd.append(f"BT /F2 8 Tf 366 {y} Td ({esc_pdf(str(cant))}) Tj ET")
                lineas_cmd.append(f"BT /F1 8 Tf 402 {y} Td ({esc_pdf(database.formatear_usd(it['precio_venta_unit_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F2 8 Tf 472 {y} Td ({esc_pdf(database.formatear_usd(it['subtotal_venta_usd']))}) Tj ET")
                lineas_cmd.append(f"BT /F1 8 Tf 570 {y} Td ({esc_pdf(database.formatear_bs(it['subtotal_mult_bs']))}) Tj ET")
                lineas_cmd.append("0.02 0.47 0.34 rg")
                lineas_cmd.append(f"BT /F2 8 Tf 680 {y} Td ({esc_pdf(database.formatear_usd(it['subtotal_bcv_usd']))}) Tj ET")
            y -= 14

        if idx_pag == num_paginas:
            y_box = max(36, y - 58)
            lineas_cmd.append("0.94 0.96 0.99 rg")
            lineas_cmd.append(f"30 {y_box} 732 54 re f")
            lineas_cmd.append("0.06 0.09 0.16 rg")
            if es_fisc:
                r1 = (
                    f"BASE IMPONIBLE -> Venta: {database.formatear_usd(compra['subtotal_venta_usd'])}  |  "
                    f"Multiplicador: {database.formatear_bs(compra['subtotal_mult_bs'])}  |  "
                    f"Ajustado BCV: {database.formatear_usd(compra['subtotal_bcv_usd'])}"
                )
                r2 = (
                    f"IVA FISCAL (+16% POR PRODUCTO) -> +{database.formatear_usd(compra['iva_venta_usd'])}  |  "
                    f"+{database.formatear_bs(compra['iva_mult_bs'])}  |  "
                    f"+{database.formatear_usd(compra['iva_bcv_usd'])}"
                )
                r3 = (
                    f"TOTAL FACTURA FISCAL (+16%) -> VENTA: {database.formatear_usd(compra['total_fiscal_venta_usd'])}  |  "
                    f"MULTIPL.: {database.formatear_bs(compra['total_fiscal_mult_bs'])}  |  "
                    f"AJUSTADO BCV: {database.formatear_usd(compra['total_fiscal_bcv_usd'])}"
                )
                lineas_cmd.append(f"BT /F1 8.5 Tf 38 {y_box + 38} Td ({esc_pdf(r1)}) Tj ET")
                lineas_cmd.append(f"BT /F1 8.5 Tf 38 {y_box + 24} Td ({esc_pdf(r2)}) Tj ET")
                lineas_cmd.append("0.35 0.11 0.53 rg")
                lineas_cmd.append(f"BT /F2 9.5 Tf 38 {y_box + 8} Td ({esc_pdf(r3)}) Tj ET")
            else:
                r1 = f"RESUMEN DE COMPRA ({compra.get('total_articulos', 0)} articulos / {compra.get('total_unidades', 0)} unidades descontadas de inventario)"
                r2 = (
                    f"TOTAL PRECIO VENTA: {database.formatear_usd(compra['subtotal_venta_usd'])}   |   "
                    f"TOTAL MULTIPL.: {database.formatear_bs(compra['subtotal_mult_bs'])}   |   "
                    f"TOTAL AJUSTADO BCV: {database.formatear_usd(compra['subtotal_bcv_usd'])}"
                )
                lineas_cmd.append(f"BT /F1 8.5 Tf 38 {y_box + 32} Td ({esc_pdf(r1)}) Tj ET")
                lineas_cmd.append("0.01 0.35 0.55 rg")
                lineas_cmd.append(f"BT /F2 10 Tf 38 {y_box + 12} Td ({esc_pdf(r2)}) Tj ET")

        contenido_stream = "\n".join(lineas_cmd).encode("latin-1", errors="replace")
        stream_id = agregar_objeto(
            f"<< /Length {len(contenido_stream)} >>\nstream\n".encode("ascii")
            + contenido_stream
            + b"\nendstream"
        )
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {stream_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(agregar_objeto(page_obj))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objetos_pdf[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos_pdf[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, obj_bytes in enumerate(objetos_pdf, start=1):
        offsets.append(len(salida))
        salida.extend(f"{i} 0 obj\n".encode("ascii"))
        salida.extend(obj_bytes)
        salida.extend(b"\nendobj\n")

    xref_pos = len(salida)
    salida.extend(f"xref\n0 {len(objetos_pdf) + 1}\n".encode("ascii"))
    salida.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        salida.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    salida.extend(
        f"trailer\n<< /Size {len(objetos_pdf) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )

    with open(pdf_path, "wb") as f:
        f.write(salida)
    return pdf_path


def exportar_compra_html(compra: Dict[str, Any], modo_fiscal: bool = False) -> str:
    """Genera un comprobante HTML amigable y listo para imprimir (Ticket de Compra o Factura Fiscal +16%)."""
    export_dir = get_export_dir()
    es_fisc = bool(modo_fiscal)
    codigo_doc = (compra.get("nro_factura_fiscal") or compra.get("codigo_ticket") or "COMPRA") if es_fisc else (compra.get("codigo_ticket") or "TICKET")
    prefijo = "Factura_Fiscal" if es_fisc else "Ticket_Compra"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(export_dir, f"{prefijo}_{codigo_doc}_{timestamp}.html")

    titulo = f"Factura Fiscal (+16% por Producto) • {codigo_doc}" if es_fisc else f"Ticket de Compra • {codigo_doc}"
    color_acento = "#6D28D9" if es_fisc else "#0284C7"
    fecha_doc = (compra.get("fecha_fiscal") or compra.get("fecha_hora") or "") if es_fisc else (compra.get("fecha_hora") or "")
    bcv_s = database.formatear_bs(compra.get("tasa_bcv"))
    mult_s = database.formatear_bs(compra.get("tasa_reposicion"))

    filas = []
    for it in compra.get("items") or []:
        cant = int(it["cantidad"])
        if es_fisc:
            filas.append(f"""
            <tr>
                <td class="sku">{it['sku']}</td>
                <td><strong>{it['nombre']}</strong></td>
                <td class="center">{cant}</td>
                <td class="right">{database.formatear_usd(it['precio_venta_unit_usd'])}</td>
                <td class="right iva">+{database.formatear_usd(it['iva_unit_venta_usd'])}</td>
                <td class="right"><strong>{database.formatear_usd(it['unit_fiscal_venta_usd'])}</strong></td>
                <td class="right"><strong>{database.formatear_usd(it['subtotal_fiscal_venta_usd'])}</strong></td>
                <td class="right mult">{database.formatear_bs(it['subtotal_fiscal_mult_bs'])}</td>
                <td class="right bcv">{database.formatear_usd(it['subtotal_fiscal_bcv_usd'])}</td>
            </tr>""")
        else:
            filas.append(f"""
            <tr>
                <td class="sku">{it['sku']}</td>
                <td><strong>{it['nombre']}</strong></td>
                <td class="center">{cant}</td>
                <td class="right">{database.formatear_usd(it['precio_venta_unit_usd'])}</td>
                <td class="right"><strong>{database.formatear_usd(it['subtotal_venta_usd'])}</strong></td>
                <td class="right mult">{database.formatear_bs(it['subtotal_mult_bs'])}</td>
                <td class="right bcv">{database.formatear_usd(it['subtotal_bcv_usd'])}</td>
            </tr>""")

    thead_cols = (
        """
        <th>SKU</th><th>Producto</th><th class="center">Cant.</th>
        <th class="right">Base ($)</th><th class="right">+16% Prod.</th><th class="right">Unit. +16%</th>
        <th class="right">Total Venta +16%</th><th class="right">Total Multipl. +16%</th><th class="right">Ajust. BCV +16%</th>
        """
        if es_fisc
        else """
        <th>SKU</th><th>Producto</th><th class="center">Cant.</th>
        <th class="right">Unit. ($)</th><th class="right">Total Venta ($)</th>
        <th class="right">Total Multipl. (Bs)</th><th class="right">Total Ajust. BCV ($)</th>
        """
    )

    totales_html = (
        f"""
        <div class="subtotals">
            <div>Base Imponible: <strong>{database.formatear_usd(compra['subtotal_venta_usd'])}</strong> | Multipl.: <strong>{database.formatear_bs(compra['subtotal_mult_bs'])}</strong> | Ajust. BCV: <strong>{database.formatear_usd(compra['subtotal_bcv_usd'])}</strong></div>
            <div>IVA Fiscal (+16% por cada producto): <strong>+{database.formatear_usd(compra['iva_venta_usd'])}</strong> | Multipl.: <strong>+{database.formatear_bs(compra['iva_mult_bs'])}</strong> | Ajust. BCV: <strong>+{database.formatear_usd(compra['iva_bcv_usd'])}</strong></div>
        </div>
        <div class="totals-grid">
            <div class="t-card"><div class="lbl">TOTAL VENTA FISCAL (+16%)</div><div class="val">{database.formatear_usd(compra['total_fiscal_venta_usd'])}</div></div>
            <div class="t-card mult-bg"><div class="lbl">TOTAL MULTIPLICADOR (+16%)</div><div class="val">{database.formatear_bs(compra['total_fiscal_mult_bs'])}</div></div>
            <div class="t-card bcv-bg"><div class="lbl">TOTAL AJUSTADO BCV (+16%)</div><div class="val">{database.formatear_usd(compra['total_fiscal_bcv_usd'])}</div></div>
        </div>
        """
        if es_fisc
        else f"""
        <div class="totals-grid">
            <div class="t-card"><div class="lbl">TOTAL PRECIO VENTA ($)</div><div class="val">{database.formatear_usd(compra['subtotal_venta_usd'])}</div></div>
            <div class="t-card mult-bg"><div class="lbl">TOTAL MULTIPLICADOR (Bs)</div><div class="val">{database.formatear_bs(compra['subtotal_mult_bs'])}</div></div>
            <div class="t-card bcv-bg"><div class="lbl">TOTAL AJUSTADO BCV ($)</div><div class="val">{database.formatear_usd(compra['subtotal_bcv_usd'])}</div></div>
        </div>
        """
    )

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REM - {titulo}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; margin: 20px auto; max-width: 920px; color: #0f172a; padding: 0 12px; }}
        .no-print {{ background: #f1f5f9; padding: 12px 16px; border-radius: 10px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; border: 1px solid #cbd5e1; }}
        .btn {{ background: {color_acento}; color: #fff; border: none; padding: 9px 18px; border-radius: 8px; font-weight: bold; cursor: pointer; font-size: 13px; }}
        .header {{ border-bottom: 3px solid {color_acento}; padding-bottom: 12px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: 8px; }}
        h1 {{ margin: 0; font-size: 20px; color: {color_acento}; }}
        .meta {{ font-size: 12px; color: #475569; margin-top: 4px; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 18px; }}
        th {{ background: #0f172a; color: #fff; padding: 8px 6px; text-align: left; font-size: 11px; }}
        td {{ padding: 7px 6px; border-bottom: 1px solid #e2e8f0; }}
        tr:nth-child(even) {{ background: #f8fafc; }}
        .center {{ text-align: center; }}
        .right {{ text-align: right; }}
        .sku {{ color: #1d4ed8; font-weight: bold; }}
        .iva {{ color: #6d28d9; font-weight: 600; }}
        .mult {{ color: #92400e; font-weight: 600; }}
        .bcv {{ color: #047857; font-weight: bold; }}
        .subtotals {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; font-size: 12px; margin-bottom: 12px; line-height: 1.6; }}
        .totals-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; }}
        .t-card {{ border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px; background: #fff; }}
        .mult-bg {{ background: #fef3c7; border-color: #f59e0b; color: #92400e; }}
        .bcv-bg {{ background: #ecfdf5; border-color: #10b981; color: #047857; }}
        .lbl {{ font-size: 10px; font-weight: bold; opacity: 0.85; }}
        .val {{ font-size: 18px; font-weight: 800; margin-top: 4px; }}
        @media print {{ .no-print {{ display: none; }} body {{ margin: 0; max-width: 100%; }} }}
    </style>
</head>
<body>
    <div class="no-print">
        <span><strong>REM • Vista lista para imprimir</strong></span>
        <button class="btn" onclick="window.print()">Imprimir {("Factura Fiscal" if es_fisc else "Ticket")}</button>
    </div>
    <div class="header">
        <div>
            <h1>REM • {titulo}</h1>
            <div class="meta">Fecha: <strong>{fecha_doc}</strong> | Artículos: <strong>{compra.get('total_articulos', 0)}</strong> | Unidades: <strong>{compra.get('total_unidades', 0)}</strong></div>
        </div>
        <div class="meta">BCV: <strong>{bcv_s}</strong> | Multiplicador: <strong>{mult_s}</strong></div>
    </div>
    <table>
        <thead><tr>{thead_cols}</tr></thead>
        <tbody>{"".join(filas)}</tbody>
    </table>
    {totales_html}
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return html_path


def generar_texto_compra(compra: Dict[str, Any], modo_fiscal: bool = False) -> str:
    """Genera el resumen en texto limpio del Ticket de Compra o Factura Fiscal (+16% por producto)."""
    es_fisc = bool(modo_fiscal)
    codigo = (compra.get("nro_factura_fiscal") or compra.get("codigo_ticket")) if es_fisc else compra.get("codigo_ticket")
    encabezado = f"*REM - FACTURA FISCAL (+16%)* [{codigo}]" if es_fisc else f"*REM - TICKET DE COMPRA* [{codigo}]"
    fecha_doc = (compra.get("fecha_fiscal") or compra.get("fecha_hora")) if es_fisc else compra.get("fecha_hora")

    lineas = [
        encabezado,
        f"Fecha: {fecha_doc}",
        f"BCV: {database.formatear_bs(compra.get('tasa_bcv'))} | Multipl.: {database.formatear_bs(compra.get('tasa_reposicion'))}",
        "-" * 42,
    ]
    for it in compra.get("items") or []:
        cant = int(it["cantidad"])
        if es_fisc:
            lineas.append(
                f"• {cant}x [{it['sku']}] {it['nombre']}\n"
                f"   Base: {database.formatear_usd(it['precio_venta_unit_usd'])} + 16% ({database.formatear_usd(it['iva_unit_venta_usd'])}) = "
                f"Unit: {database.formatear_usd(it['unit_fiscal_venta_usd'])}\n"
                f"   Subt (+16%): Venta {database.formatear_usd(it['subtotal_fiscal_venta_usd'])} | "
                f"Mult. {database.formatear_bs(it['subtotal_fiscal_mult_bs'])} | "
                f"BCV {database.formatear_usd(it['subtotal_fiscal_bcv_usd'])}"
            )
        else:
            lineas.append(
                f"• {cant}x [{it['sku']}] {it['nombre']}\n"
                f"   Venta: {database.formatear_usd(it['subtotal_venta_usd'])} | "
                f"Mult.: {database.formatear_bs(it['subtotal_mult_bs'])} | "
                f"Ajust. BCV: {database.formatear_usd(it['subtotal_bcv_usd'])}"
            )

    lineas.append("-" * 42)
    if es_fisc:
        lineas.extend([
            f"Base Imponible Venta: {database.formatear_usd(compra['subtotal_venta_usd'])}",
            f"IVA (+16% por producto): +{database.formatear_usd(compra['iva_venta_usd'])}",
            f"*TOTAL VENTA FISCAL (+16%): {database.formatear_usd(compra['total_fiscal_venta_usd'])}*",
            f"*TOTAL MULTIPL. FISCAL (+16%): {database.formatear_bs(compra['total_fiscal_mult_bs'])}*",
            f"*TOTAL AJUSTADO BCV (+16%): {database.formatear_usd(compra['total_fiscal_bcv_usd'])}*",
        ])
    else:
        lineas.extend([
            f"*TOTAL PRECIO VENTA: {database.formatear_usd(compra['subtotal_venta_usd'])}*",
            f"*TOTAL MULTIPLICADOR: {database.formatear_bs(compra['subtotal_mult_bs'])}*",
            f"*TOTAL AJUSTADO BCV: {database.formatear_usd(compra['subtotal_bcv_usd'])}*",
        ])
    return "\n".join(lineas)


# =========================================================================
# EXPORTACIÓN DE FACTURA FORMATO ESTÁNDAR DE VENEZUELA (MEDIA HOJA: CLIENTE + LOCAL)
# =========================================================================
def _extraer_dia_mes_anio(fecha_emision: str):
    """Extrae (DIA, MES, AÑO) desde 'DD/MM/YYYY ...' o fecha actual."""
    import re as _re

    m = _re.search(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", str(fecha_emision or ""))
    if m:
        d, mo, y = m.group(1).zfill(2), m.group(2).zfill(2), m.group(3)[-2:]
        return d, mo, y
    now = datetime.now()
    return now.strftime("%d"), now.strftime("%m"), now.strftime("%y")


def generar_factura_vzla_pdf_bytes(factura: Dict[str, Any]) -> bytes:
    """
    Genera los bytes de una Factura PDF 1.4 a MITAD DE HOJA (Media Carta 612x396 pt),
    imitando el talonario venezolano moderno (SELLO/Empresa, N°, DIA|MES|AÑO, Señor/C.I.,
    Dirección, tabla cuadriculada CANT.|DESCRIPCION|Precio Unitario|VALOR TOTAL,
    NO SE ACEPTAN DEVOLUCIONES, OBSERVACIONES y TOTAL ▶).
    Genera 2 páginas separadas de media hoja:
      - Página 1: ORIGINAL - CLIENTE
      - Página 2: COPIA - LOCAL
    """
    def esc_pdf(texto: str) -> str:
        limpio = str(texto).encode("latin-1", errors="replace").decode("latin-1")
        return limpio.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    moneda = (factura.get("moneda") or "USD").upper()
    fmt = lambda m: database.formatear_moneda_factura(m, moneda)

    nro_fac = str(factura.get("nro_factura") or "FAC-000001")
    nro_corto = nro_fac.replace("FAC-", "")
    emp_nombre = (factura.get("empresa_nombre") or "REM").strip()
    cli_nombre = f"{factura.get('cliente_nombre', '')} {factura.get('cliente_apellido', '')}".strip()
    cli_ci = str(factura.get("cliente_ci") or "").strip()
    cli_dir = str(factura.get("cliente_direccion") or "").strip()
    obs_txt = str(factura.get("observaciones") or "").strip()
    fecha_em = str(factura.get("fecha_emision") or "")
    dia_s, mes_s, anio_s = _extraer_dia_mes_anio(fecha_em)
    tasa_bcv = float(factura.get("tasa_bcv") or 0.0)
    aplica_iva = bool(factura.get("aplica_iva"))

    items = factura.get("items") or []
    filas_por_talonario = 9
    bloques_items = [items[i:i + filas_por_talonario] for i in range(0, max(1, len(items)), filas_por_talonario)]

    objetos_pdf = []

    def agregar_objeto(contenido_bytes: bytes) -> int:
        objetos_pdf.append(contenido_bytes)
        return len(objetos_pdf)

    agregar_objeto(b"")  # 1: Catalog
    agregar_objeto(b"")  # 2: Pages
    font_reg_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold_id = agregar_objeto(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids = []
    copias = [
        ("ORIGINAL - CLIENTE", "0.06 0.46 0.43 rg"),
        ("COPIA - LOCAL", "0.31 0.27 0.90 rg"),
    ]

    for etiqueta_copia, color_acento_copia in copias:
        for idx_b, lote in enumerate(bloques_items):
            es_ultimo_lote = (idx_b == len(bloques_items) - 1)
            cmd = []

            # Marco exterior redondeado/limpio del talonario (Media Carta 612 x 396 pt)
            # X: 28..584 (556 pt), Y: 24..376 (352 pt)
            cmd.append("0.20 0.25 0.33 RG 1.0 w")
            cmd.append("28 24 556 352 re S")

            # --- 1. ENCABEZADO SUPERIOR (Y: 318..376) ---
            # Fondo sutil gris/azulado en cabecera superior derecha N° y DIA|MES|AÑO
            cmd.append("0.91 0.94 0.97 rg")
            cmd.append("426 358 158 18 re f")
            cmd.append("0.94 0.96 0.99 rg")
            cmd.append("426 334 158 12 re f")

            # Líneas de separación encabezado
            cmd.append("0.20 0.25 0.33 RG 0.8 w")
            cmd.append("28 318 m 584 318 l S")     # base encabezado
            cmd.append("426 318 m 426 376 l S")    # divisor empresa | N°/fecha
            cmd.append("426 358 m 584 358 l S")    # divisor barra gris | N°
            cmd.append("426 346 m 584 346 l S")    # divisor N° | DIA/MES/AÑO
            cmd.append("426 334 m 584 334 l S")    # divisor DIA/MES/AÑO | valores
            cmd.append("478 318 m 478 346 l S")    # col DIA | MES
            cmd.append("531 318 m 531 346 l S")    # col MES | AÑO

            # Izquierda: SELLO + Nombre de Empresa
            cmd.append("0.35 0.40 0.48 rg")
            cmd.append(f"BT /F2 7.5 Tf 36 364 Td ({esc_pdf('SELLO')}) Tj ET")
            cmd.append("0.06 0.09 0.16 rg")
            tam_emp = 21 if len(emp_nombre) <= 16 else (16 if len(emp_nombre) <= 26 else 13)
            x_emp = max(46, 227 - int(len(emp_nombre) * tam_emp * 0.28))
            cmd.append(f"BT /F2 {tam_emp} Tf {x_emp} 334 Td ({esc_pdf(emp_nombre)}) Tj ET")

            # Derecha: N° y DIA | MES | AÑO
            cmd.append("0.12 0.16 0.23 rg")
            cmd.append(f"BT /F2 9 Tf 432 349 Td ({esc_pdf('Nro: ' + nro_corto)}) Tj ET")
            cmd.append(f"BT /F2 7 Tf 445 337 Td ({esc_pdf('DIA')}) Tj ET")
            cmd.append(f"BT /F2 7 Tf 496 337 Td ({esc_pdf('MES')}) Tj ET")
            cmd.append(f"BT /F2 7 Tf 548 337 Td ({esc_pdf('ANO')}) Tj ET")
            cmd.append(f"BT /F2 9.5 Tf 446 323 Td ({esc_pdf(dia_s)}) Tj ET")
            cmd.append(f"BT /F2 9.5 Tf 498 323 Td ({esc_pdf(mes_s)}) Tj ET")
            cmd.append(f"BT /F2 9.5 Tf 551 323 Td ({esc_pdf(anio_s)}) Tj ET")

            # --- 2. DATOS DEL CLIENTE (Y: 280..318) ---
            cmd.append("0.20 0.25 0.33 RG 0.7 w")
            cmd.append("28 299 m 584 299 l S")
            cmd.append("28 280 m 584 280 l S")

            cmd.append("0.12 0.16 0.23 rg")
            cmd.append(f"BT /F2 8.5 Tf 34 305 Td ({esc_pdf('Senor:')}) Tj ET")
            cmd.append(f"BT /F1 9 Tf 68 305 Td ({esc_pdf(cli_nombre[:44])}) Tj ET")
            cmd.append(f"BT /F2 8.5 Tf 396 305 Td ({esc_pdf('C.I.:')}) Tj ET")
            cmd.append(f"BT /F1 9 Tf 418 305 Td ({esc_pdf(cli_ci[:24])}) Tj ET")
            cmd.append(f"BT /F2 8.5 Tf 34 286 Td ({esc_pdf('Direccion:')}) Tj ET")
            cmd.append(f"BT /F1 9 Tf 82 286 Td ({esc_pdf(cli_dir[:68])}) Tj ET")

            # --- 3. TABLA CUADRICULADA DE PRODUCTOS (Y: 72..280) ---
            # Cabecera de tabla (Y: 260..280)
            cmd.append("0.91 0.94 0.97 rg")
            cmd.append("28 260 556 20 re f")
            cmd.append("0.20 0.25 0.33 RG 0.8 w")
            cmd.append("28 260 m 584 260 l S")

            # Columnas: CANT. (28..74), DESCRIPCION (74..394), Precio Unitario (394..482), VALOR TOTAL (482..584)
            cmd.append("74 72 m 74 280 l S")
            cmd.append("394 72 m 394 280 l S")
            cmd.append("482 24 m 482 280 l S")   # sigue hasta el pie TOTAL!

            cmd.append("0.12 0.16 0.23 rg")
            cmd.append(f"BT /F2 8 Tf 38 267 Td ({esc_pdf('CANT.')}) Tj ET")
            cmd.append(f"BT /F2 8.5 Tf 192 267 Td ({esc_pdf('DESCRIPCION')}) Tj ET")
            cmd.append(f"BT /F2 7.5 Tf 406 267 Td ({esc_pdf('Precio Unitario')}) Tj ET")
            cmd.append(f"BT /F2 8 Tf 504 267 Td ({esc_pdf('VALOR TOTAL')}) Tj ET")

            # 9 filas de talonario (alto 20.8 pt cada una: 260 down to 72.8)
            row_h = 20.8
            cmd.append("0.55 0.60 0.68 RG 0.5 w")
            for r_idx in range(1, filas_por_talonario + 1):
                y_line = 260 - r_idx * row_h
                cmd.append(f"28 {y_line:.1f} m 584 {y_line:.1f} l S")

            # Llenar ítems de este lote
            for r_idx, it in enumerate(lote):
                y_txt = 260 - r_idx * row_h - 14
                cant_s = str(it.get("cantidad", 1))
                desc_s = str(it.get("descripcion") or "")[:50]
                p_unit_s = fmt(it.get("precio_base", 0.0))
                p_tot_s = fmt(it.get("precio_total", 0.0))
                cmd.append("0.08 0.11 0.18 rg")
                cmd.append(f"BT /F2 9 Tf 45 {y_txt:.1f} Td ({esc_pdf(cant_s)}) Tj ET")
                cmd.append(f"BT /F1 8.5 Tf 80 {y_txt:.1f} Td ({esc_pdf(desc_s)}) Tj ET")
                cmd.append(f"BT /F1 8.5 Tf 404 {y_txt:.1f} Td ({esc_pdf(p_unit_s)}) Tj ET")
                cmd.append(f"BT /F2 8.5 Tf 492 {y_txt:.1f} Td ({esc_pdf(p_tot_s)}) Tj ET")

            # Leyenda central discreta en filas vacías (como el talonario de la foto)
            if len(lote) <= 5:
                cmd.append("0.42 0.47 0.54 rg")
                cmd.append(f"BT /F2 11 Tf 170 156 Td ({esc_pdf('NO SE ACEPTAN')}) Tj ET")
                cmd.append(f"BT /F2 11 Tf 172 140 Td ({esc_pdf('DEVOLUCIONES')}) Tj ET")

            # --- 4. PIE DE TALONARIO: OBSERVACIONES + TOTAL ▶ (Y: 24..72) ---
            cmd.append("0.20 0.25 0.33 RG 0.8 w")
            cmd.append("28 72 m 584 72 l S")
            cmd.append("394 24 m 394 72 l S")

            cmd.append("0.25 0.30 0.38 rg")
            cmd.append(f"BT /F2 7 Tf 34 62 Td ({esc_pdf('OBSERVACIONES:')}) Tj ET")
            nota_obs = obs_txt
            if not nota_obs and tasa_bcv > 0:
                val_tot = float(factura.get("valor_total") or 0.0)
                nota_obs = (
                    f"Tasa BCV: {database.formatear_bs(tasa_bcv)} (Ref: {database.formatear_bs(val_tot * tasa_bcv)})"
                    if moneda == "USD"
                    else f"Tasa BCV: {database.formatear_bs(tasa_bcv)} (Ref: {database.formatear_usd(val_tot / tasa_bcv)})"
                )
            cmd.append("0.12 0.16 0.23 rg")
            cmd.append(f"BT /F1 8 Tf 34 46 Td ({esc_pdf(nota_obs[:58])}) Tj ET")
            if obs_txt and tasa_bcv > 0:
                cmd.append("0.40 0.45 0.54 rg")
                cmd.append(f"BT /F1 7.5 Tf 34 32 Td ({esc_pdf('Tasa BCV: ' + database.formatear_bs(tasa_bcv))}) Tj ET")

            if es_ultimo_lote:
                if aplica_iva:
                    cmd.append("0.28 0.33 0.41 rg")
                    cmd.append(f"BT /F1 7.5 Tf 402 60 Td ({esc_pdf('Subtotal:')}) Tj ET")
                    cmd.append(f"BT /F1 8 Tf 492 60 Td ({esc_pdf(fmt(factura.get('subtotal', 0.0)))}) Tj ET")
                    cmd.append("0.31 0.27 0.90 rg")
                    cmd.append(f"BT /F1 7.5 Tf 402 48 Td ({esc_pdf('IVA (16%):')}) Tj ET")
                    cmd.append(f"BT /F1 8 Tf 492 48 Td ({esc_pdf('+' + fmt(factura.get('monto_iva', 0.0)))}) Tj ET")
                    cmd.append("0.20 0.25 0.33 RG 0.7 w")
                    cmd.append("394 43 m 584 43 l S")

                    cmd.append("0.91 0.94 0.97 rg")
                    cmd.append("394 24 88 19 re f")
                    cmd.append("0.08 0.11 0.18 rg")
                    cmd.append(f"BT /F2 9.5 Tf 412 30 Td ({esc_pdf('TOTAL >')}) Tj ET")
                    cmd.append("0.02 0.47 0.34 rg")
                    cmd.append(f"BT /F2 10.5 Tf 490 30 Td ({esc_pdf(fmt(factura.get('valor_total', 0.0)))}) Tj ET")
                else:
                    cmd.append("0.91 0.94 0.97 rg")
                    cmd.append("394 24 88 48 re f")
                    cmd.append("0.08 0.11 0.18 rg")
                    cmd.append(f"BT /F2 10.5 Tf 410 44 Td ({esc_pdf('TOTAL >')}) Tj ET")
                    cmd.append("0.02 0.47 0.34 rg")
                    cmd.append(f"BT /F2 11.5 Tf 490 44 Td ({esc_pdf(fmt(factura.get('valor_total', 0.0)))}) Tj ET")

            # Etiqueta inferior de copia: ORIGINAL - CLIENTE / COPIA - LOCAL
            cmd.append(color_acento_copia)
            cmd.append(f"BT /F2 8 Tf 28 11 Td ({esc_pdf(etiqueta_copia)}) Tj ET")
            cmd.append("0.42 0.47 0.54 rg")
            cmd.append(f"BT /F1 7.5 Tf 445 11 Td ({esc_pdf(emp_nombre[:18] + ' • ' + nro_fac)}) Tj ET")

            stream_bytes = "\n".join(cmd).encode("latin-1", errors="replace")
            stream_id = agregar_objeto(
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
                + stream_bytes
                + b"\nendstream"
            )
            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 396] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {stream_id} 0 R >>"
            ).encode("ascii")
            page_ids.append(agregar_objeto(page_obj))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objetos_pdf[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos_pdf[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, obj_bytes in enumerate(objetos_pdf, start=1):
        offsets.append(len(salida))
        salida.extend(f"{i} 0 obj\n".encode("ascii"))
        salida.extend(obj_bytes)
        salida.extend(b"\nendobj\n")

    xref_pos = len(salida)
    salida.extend(f"xref\n0 {len(objetos_pdf) + 1}\n".encode("ascii"))
    salida.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        salida.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    salida.extend(
        f"trailer\n<< /Size {len(objetos_pdf) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(salida)


def exportar_factura_vzla_pdf(factura: Dict[str, Any]) -> str:
    """Guarda el PDF Media Carta (Cliente + Local) en la carpeta de exportaciones y retorna su ruta."""
    export_dir = get_export_dir()
    nro_fac = factura.get("nro_factura") or "FAC-000001"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_path = os.path.join(export_dir, f"Factura_{nro_fac}_{timestamp}.pdf")
    pdf_bytes = generar_factura_vzla_pdf_bytes(factura)
    with open(pdf_path, "wb") as f:
        f.write(pdf_bytes)
    return pdf_path


def exportar_factura_vzla_html(factura: Dict[str, Any]) -> str:
    """
    Genera la Factura en HTML imprimible a mitad de hoja (Media Carta 8.5in x 5.5in)
    con diseño de talonario moderno como la imagen de referencia, generando:
      - Hoja 1: ORIGINAL - CLIENTE
      - Hoja 2: COPIA - LOCAL
    """
    export_dir = get_export_dir()
    nro_fac = factura.get("nro_factura") or "FAC-000001"
    nro_corto = str(nro_fac).replace("FAC-", "")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    html_path = os.path.join(export_dir, f"Factura_{nro_fac}_{timestamp}.html")

    moneda = (factura.get("moneda") or "USD").upper()
    fmt = lambda m: database.formatear_moneda_factura(m, moneda)
    tasa_bcv = float(factura.get("tasa_bcv") or 0.0)
    aplica_iva = bool(factura.get("aplica_iva"))
    val_tot = float(factura.get("valor_total") or 0.0)
    emp_nombre = factura.get("empresa_nombre", "REM")
    cli_nom_full = f"{factura.get('cliente_nombre', '')} {factura.get('cliente_apellido', '')}".strip()
    cli_ci = str(factura.get("cliente_ci") or "").strip()
    cli_dir = str(factura.get("cliente_direccion") or "").strip()
    obs_txt = str(factura.get("observaciones") or "").strip()
    dia_s, mes_s, anio_s = _extraer_dia_mes_anio(str(factura.get("fecha_emision") or ""))

    items = factura.get("items") or []
    total_filas_tabla = max(9, len(items))
    filas_html = []
    for idx_r in range(total_filas_tabla):
        if idx_r < len(items):
            it = items[idx_r]
            filas_html.append(f"""
            <tr>
                <td class="col-cant">{it.get('cantidad', 1)}</td>
                <td class="col-desc">{it.get('descripcion', '')}</td>
                <td class="col-num">{fmt(it.get('precio_base', 0.0))}</td>
                <td class="col-tot">{fmt(it.get('precio_total', 0.0))}</td>
            </tr>""")
        else:
            texto_centro = ""
            if idx_r == 4 and len(items) <= 4:
                texto_centro = '<span class="watermark-dev">NO SE ACEPTAN DEVOLUCIONES</span>'
            filas_html.append(f"""
            <tr class="empty-row">
                <td class="col-cant">&nbsp;</td>
                <td class="col-desc center-wm">{texto_centro}</td>
                <td class="col-num">&nbsp;</td>
                <td class="col-tot">&nbsp;</td>
            </tr>""")

    nota_obs = obs_txt
    if not nota_obs and tasa_bcv > 0:
        nota_obs = (
            f"Tasa BCV: {database.formatear_bs(tasa_bcv)} (Equiv.: {database.formatear_bs(val_tot * tasa_bcv)})"
            if moneda == "USD"
            else f"Tasa BCV: {database.formatear_bs(tasa_bcv)} (Equiv.: {database.formatear_usd(val_tot / tasa_bcv)})"
        )

    desglose_iva_html = (
        f"""
        <div class="iva-mini">
            <span>Subtotal: <strong>{fmt(factura.get('subtotal', 0.0))}</strong></span>
            <span>IVA 16%: <strong>+{fmt(factura.get('monto_iva', 0.0))}</strong></span>
        </div>
        """
        if aplica_iva
        else ""
    )

    def render_talonario(copia_titulo: str, badge_cls: str, salto_pagina: bool) -> str:
        break_cls = "page-break" if salto_pagina else ""
        return f"""
        <div class="half-sheet {break_cls}">
            <div class="talonario">
                <div class="top-header">
                    <div class="brand-box">
                        <div class="sello-lbl">SELLO</div>
                        <div class="empresa-title">{emp_nombre}</div>
                    </div>
                    <div class="meta-box">
                        <div class="meta-band"></div>
                        <div class="nro-row"><strong>N°</strong> <span>{nro_corto}</span></div>
                        <div class="date-hdr"><span>DIA</span><span>MES</span><span>AÑO</span></div>
                        <div class="date-val"><span>{dia_s}</span><span>{mes_s}</span><span>{anio_s}</span></div>
                    </div>
                </div>
                <div class="client-rows">
                    <div class="c-row">
                        <div class="c-senor"><strong>Señor:</strong> <span>{cli_nom_full}</span></div>
                        <div class="c-ci"><strong>C.I.:</strong> <span>{cli_ci}</span></div>
                    </div>
                    <div class="c-row">
                        <div class="c-dir"><strong>Dirección:</strong> <span>{cli_dir}</span></div>
                    </div>
                </div>
                <table>
                    <thead>
                        <tr>
                            <th class="col-cant">CANT.</th>
                            <th class="col-desc">DESCRIPCIÓN</th>
                            <th class="col-num">Precio Unitario</th>
                            <th class="col-tot">VALOR TOTAL</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(filas_html)}
                    </tbody>
                </table>
                <div class="footer-grid">
                    <div class="obs-box">
                        <div class="obs-lbl">OBSERVACIONES:</div>
                        <div class="obs-val">{nota_obs}</div>
                    </div>
                    <div class="total-box">
                        {desglose_iva_html}
                        <div class="total-row">
                            <div class="total-lbl">TOTAL &#9654;</div>
                            <div class="total-val">{fmt(val_tot)}</div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="copy-tag-bar">
                <span class="copy-badge {badge_cls}">{copia_titulo}</span>
                <span class="copy-ref">{emp_nombre} • {nro_fac}</span>
            </div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Factura {nro_fac} - {emp_nombre}</title>
    <style>
        @page {{ size: 8.5in 5.5in; margin: 6mm; }}
        * {{ box-sizing: border-box; }}
        body {{
            font-family: 'Segoe UI', system-ui, -apple-system, Arial, sans-serif;
            background: #E2E8F0;
            color: #0F172A;
            margin: 0;
            padding: 16px 10px;
        }}
        .toolbar {{
            max-width: 780px;
            margin: 0 auto 14px auto;
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 10px;
            padding: 10px 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
        }}
        .btn-print {{
            background: #0F766E;
            color: #FFFFFF;
            border: none;
            border-radius: 8px;
            padding: 9px 18px;
            font-weight: 700;
            font-size: 13px;
            cursor: pointer;
        }}
        .half-sheet {{
            max-width: 780px;
            margin: 0 auto 20px auto;
            background: #FFFFFF;
            padding: 14px 16px 10px 16px;
            border-radius: 10px;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
        }}
        .talonario {{
            border: 1.5px solid #334155;
            border-radius: 8px;
            overflow: hidden;
        }}
        .top-header {{
            display: grid;
            grid-template-columns: 1fr 190px;
            border-bottom: 1.2px solid #334155;
        }}
        .brand-box {{
            padding: 8px 14px;
            position: relative;
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 70px;
        }}
        .sello-lbl {{
            position: absolute;
            top: 6px;
            left: 10px;
            font-size: 9px;
            font-weight: 700;
            color: #475569;
        }}
        .empresa-title {{
            font-size: 26px;
            font-weight: 800;
            color: #0F172A;
            letter-spacing: 0.4px;
            text-align: center;
        }}
        .meta-box {{
            border-left: 1.2px solid #334155;
            display: flex;
            flex-direction: column;
        }}
        .meta-band {{ height: 14px; background: #E2E8F0; border-bottom: 1px solid #334155; }}
        .nro-row {{
            padding: 3px 8px;
            font-size: 12px;
            border-bottom: 1px solid #334155;
            display: flex;
            justify-content: space-between;
        }}
        .date-hdr, .date-val {{
            display: grid;
            grid-template-columns: 1fr 1fr 1fr;
            text-align: center;
        }}
        .date-hdr {{
            background: #F1F5F9;
            font-size: 9px;
            font-weight: 700;
            border-bottom: 1px solid #334155;
        }}
        .date-val {{ font-size: 12px; font-weight: 700; }}
        .date-hdr span, .date-val span {{ padding: 2px 0; border-right: 1px solid #334155; }}
        .date-hdr span:last-child, .date-val span:last-child {{ border-right: none; }}
        .client-rows .c-row {{
            display: flex;
            border-bottom: 1px solid #334155;
            font-size: 12px;
            padding: 4px 8px;
            gap: 12px;
        }}
        .c-senor {{ flex: 1; }}
        .c-ci {{ width: 190px; }}
        .c-dir {{ flex: 1; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
        thead th {{
            background: #E2E8F0;
            color: #0F172A;
            font-size: 10px;
            font-weight: 800;
            padding: 5px 6px;
            border-bottom: 1.2px solid #334155;
            border-right: 1px solid #334155;
        }}
        thead th:last-child {{ border-right: none; }}
        tbody td {{
            padding: 3.5px 6px;
            border-bottom: 1px solid #CBD5E1;
            border-right: 1px solid #334155;
            height: 22px;
        }}
        tbody td:last-child {{ border-right: none; }}
        .col-cant {{ width: 56px; text-align: center; font-weight: 700; }}
        .col-desc {{ text-align: left; font-weight: 600; }}
        .col-num {{ width: 105px; text-align: right; }}
        .col-tot {{ width: 115px; text-align: right; font-weight: 700; }}
        .center-wm {{ text-align: center; }}
        .watermark-dev {{ font-size: 11px; font-weight: 800; color: #64748B; letter-spacing: 0.8px; }}
        .footer-grid {{
            display: grid;
            grid-template-columns: 1fr 220px;
            border-top: 1.2px solid #334155;
        }}
        .obs-box {{ padding: 6px 8px; font-size: 11px; min-height: 46px; }}
        .obs-lbl {{ font-size: 9px; font-weight: 800; color: #475569; }}
        .obs-val {{ margin-top: 2px; color: #0F172A; }}
        .total-box {{
            border-left: 1.2px solid #334155;
            display: flex;
            flex-direction: column;
            justify-content: flex-end;
        }}
        .iva-mini {{
            display: flex;
            justify-content: space-between;
            padding: 3px 8px;
            font-size: 10px;
            border-bottom: 1px solid #CBD5E1;
            background: #F8FAFC;
        }}
        .total-row {{
            display: grid;
            grid-template-columns: 105px 115px;
            align-items: center;
            flex: 1;
        }}
        .total-lbl {{
            background: #E2E8F0;
            font-weight: 800;
            font-size: 12px;
            padding: 8px;
            text-align: center;
            height: 100%;
            display: flex;
            align-items: center;
            justify-content: center;
            border-right: 1px solid #334155;
        }}
        .total-val {{
            font-weight: 800;
            font-size: 14px;
            color: #047857;
            padding: 8px;
            text-align: right;
        }}
        .copy-tag-bar {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 6px;
            font-size: 10px;
            color: #64748B;
        }}
        .copy-badge {{ font-weight: 800; padding: 2px 8px; border-radius: 6px; }}
        .badge-cli {{ background: #CCFBF1; color: #0F766E; }}
        .badge-loc {{ background: #EEF2FF; color: #4338CA; }}
        .page-break {{ page-break-after: always; break-after: page; }}
        @media print {{
            body {{ background: #FFFFFF; padding: 0; }}
            .toolbar {{ display: none; }}
            .half-sheet {{ box-shadow: none; margin: 0; padding: 2px; max-width: 100%; }}
            .meta-band, .date-hdr, thead th, .total-lbl, .badge-cli, .badge-loc {{
                -webkit-print-color-adjust: exact;
                print-color-adjust: exact;
            }}
        }}
    </style>
</head>
<body>
    <div class="toolbar">
        <span><strong>{emp_nombre}</strong> • Factura {nro_fac} (Media Hoja: Cliente + Local)</span>
        <button class="btn-print" onclick="window.print()">Imprimir (2 Mitades)</button>
    </div>
    {render_talonario("ORIGINAL - CLIENTE", "badge-cli", True)}
    {render_talonario("COPIA - LOCAL", "badge-loc", False)}
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return html_path


def generar_texto_factura_vzla(factura: Dict[str, Any]) -> str:
    """Genera representación en texto limpio de la factura venezolana para copiar o compartir."""
    moneda = (factura.get("moneda") or "USD").upper()
    fmt = lambda m: database.formatear_moneda_factura(m, moneda)
    ci_txt = f" | C.I.: {factura.get('cliente_ci')}" if factura.get("cliente_ci") else ""
    lineas = [
        f"*{factura.get('empresa_nombre', 'REM')}*",
        f"FACTURA N°: {factura.get('nro_factura')} | Fecha: {factura.get('fecha_emision')}",
        "-" * 42,
        f"Señor: {factura.get('cliente_nombre', '')} {factura.get('cliente_apellido', '')}".strip() + ci_txt,
        f"Dirección: {factura.get('cliente_direccion', '')}",
        "-" * 42,
        "Cant. | Descripción | P. Unit | Valor Total",
    ]
    for it in factura.get("items") or []:
        lineas.append(
            f"• {it.get('cantidad')} x {it.get('descripcion')} | "
            f"Unit: {fmt(it.get('precio_base', 0.0))} | Total: {fmt(it.get('precio_total', 0.0))}"
        )
    lineas.append("-" * 42)
    if factura.get("observaciones"):
        lineas.append(f"Obs.: {factura.get('observaciones')}")
    if factura.get("aplica_iva"):
        lineas.append(f"Subtotal: {fmt(factura.get('subtotal', 0.0))}")
        lineas.append(f"IVA (16%): +{fmt(factura.get('monto_iva', 0.0))}")
    lineas.append(f"*TOTAL: {fmt(factura.get('valor_total', 0.0))}*")
    return "\n".join(lineas)
