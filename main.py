"""
main.py - Aplicación Móvil (Android APK) y de Escritorio (PC) de Inventario con Python, SQLite y Flet
Implementa Material 3 adaptable (Claro/Oscuro), cálculo dinámico de arbitraje cambiario
(Tasa BCV y Multiplicador Global editable 1100/1200), orden A-Z (Stock primero),
descripción corta automática de características y persistencia Android segura.
"""

import os
import sys
import math
import time
import threading
import webbrowser
import flet as ft
from typing import Dict, Any, Optional, List

import database
import dolar_service
import export_service

# Inicialización obligatoria de SQLite (copia desde assets/ en Android e inserta 297 productos semilla)
database.seed_database()

ITEMS_POR_PAGINA = 12
APP_NOMBRE = "REM"
APP_VERSION = "1.3.0"
APP_AUTOR = "Jhonny Ocariz"
APP_CONTACTO = "jhonnyocariz122@gmail.com"
APP_COPYRIGHT = "© 2026 REM • Jhonny Ocariz. Todos los derechos reservados."


def main(page: ft.Page):
    # =========================================================================
    # CONFIGURACIÓN DE PÁGINA Y TEMA MATERIAL 3 ADAPTABLE
    # IMPORTANTE: NO usar page.horizontal_alignment = STRETCH ni Wrap + expand=True
    # para evitar RenderBox/ParentDataWidgetError (pantalla gris en Flutter).
    # =========================================================================
    page.title = "REM - Sistema de Inventario v1.3"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed="#0D9488", use_material3=True)
    page.bgcolor = "#F0F4F8"
    page.padding = ft.Padding.symmetric(horizontal=10, vertical=6)
    page.spacing = 6

    es_plataforma_movil = getattr(page, "platform", None) in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
    if not es_plataforma_movil and hasattr(page, "window") and page.window is not None:
        page.window.width = 1100
        page.window.height = 840
        page.window.min_width = 360
        page.window.min_height = 600
        ruta_icono_win = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
        if os.path.exists(ruta_icono_win):
            page.window.icon = ruta_icono_win

    def es_ancho_movil() -> bool:
        ancho = getattr(page, "width", None)
        if ancho is not None and ancho > 0:
            return ancho < 650
        if es_plataforma_movil:
            return True
        if hasattr(page, "window") and page.window is not None:
            w_ancho = getattr(page.window, "width", None)
            if w_ancho is not None and w_ancho > 0:
                return w_ancho < 650
        return False

    def obtener_altura_panel_expandido() -> int:
        return 276 if es_ancho_movil() else 184

    tasas_iniciales = database.obtener_tasas()
    estado = {
        "modo_oscuro": False,
        "modo_compacto": False,
        "ultimo_cambio_compacto": 0.0,
        "filtro_texto": "",
        "solo_stock": False,
        "categoria_filtro": "todos",  # 'todos', 'stock', 'agotados'
        "pagina_actual": 1,
        "total_paginas": 1,
        "tasa_bcv": tasas_iniciales["tasa_bcv"],
        "tasa_reposicion": tasas_iniciales["tasa_reposicion"],
        "tasa_online": False,
        "tasa_mensaje": "Guardado local (SQLite Offline)",
        "productos_filtrados": [],
        "carrito": {},  # {producto_id: cantidad}
    }

    # Pool pre-construido de tarjetas reutilizables para filtrado instantáneo (< 15 ms)
    pool_tarjetas = []

    # Flet 1.1.2: FilePicker y Clipboard son Services y se auto-registran; NO añadir a page.overlay
    file_picker = ft.FilePicker()
    clipboard_service = ft.Clipboard()

    def pal() -> Dict[str, str]:
        """Retorna la paleta moderna activa (Océano / Petróleo / Esmeralda) según tema Claro u Oscuro."""
        if estado["modo_oscuro"]:
            return {
                "bg": "#0B1120",
                "card": "#162032",
                "card_sec": "#0F172A",
                "border": "#283548",
                "text": "#F8FAFC",
                "subtext": "#CBD5E1",
                "muted": "#94A3B8",
                "accent": "#2DD4BF",
                "card_hdr_stock": "#115E59",
                "card_hdr_zero": "#334155",
                "img_bg": "#0F172A",
                "chip_inactive_bg": "#162032",
                "chip_inactive_txt": "#E2E8F0",
                "bcv_box_bg": "#064E3B",
                "bcv_box_border": "#10B981",
                "bcv_box_txt": "#6EE7B7",
                "mult_box_bg": "#451A03",
                "mult_box_border": "#F59E0B",
                "mult_box_txt": "#FCD34D",
                "repo_box_bg": "#0C4A6E",
                "repo_box_border": "#0284C7",
                "repo_box_txt": "#7DD3FC",
                "ubic_bg": "#2E1065",
                "ubic_txt": "#DDD6FE",
                "sku_bg": "#134E4A",
                "sku_txt": "#99F6E4",
                "sec_stock_bg": "#064E3B",
                "sec_stock_txt": "#6EE7B7",
                "sec_zero_bg": "#3F1D24",
                "sec_zero_txt": "#FDA4AF",
                "fisc_bg": "#2E1065",
                "fisc_border": "#7C3AED",
                "fisc_txt": "#DDD6FE",
                "cart_bg": "#064E3B",
                "cart_border": "#14B8A6",
                "cart_txt": "#99F6E4",
            }
        return {
            "bg": "#F0F4F8",
            "card": ft.Colors.WHITE,
            "card_sec": "#F8FAFC",
            "border": "#D8E2EE",
            "text": "#0F172A",
            "subtext": "#334155",
            "muted": "#64748B",
            "accent": "#0D9488",
            "card_hdr_stock": "#0F766E",
            "card_hdr_zero": "#475569",
            "img_bg": "#F1F5F9",
            "chip_inactive_bg": ft.Colors.WHITE,
            "chip_inactive_txt": "#334155",
            "bcv_box_bg": "#ECFDF5",
            "bcv_box_border": "#34D399",
            "bcv_box_txt": "#047857",
            "mult_box_bg": "#FFFBEB",
            "mult_box_border": "#FBBF24",
            "mult_box_txt": "#B45309",
            "repo_box_bg": "#F0F9FF",
            "repo_box_border": "#38BDF8",
            "repo_box_txt": "#0369A1",
            "ubic_bg": "#F3E8FF",
            "ubic_txt": "#6D28D9",
            "sku_bg": "#CCFBF1",
            "sku_txt": "#115E59",
            "sec_stock_bg": "#CCFBF1",
            "sec_stock_txt": "#0F766E",
            "sec_zero_bg": "#FFE4E6",
            "sec_zero_txt": "#BE123C",
            "fisc_bg": "#F5F3FF",
            "fisc_border": "#C4B5FD",
            "fisc_txt": "#5B21B6",
            "cart_bg": "#F0FDFA",
            "cart_border": "#2DD4BF",
            "cart_txt": "#0F766E",
        }

    def obtener_ancho_modal() -> int:
        """Calcula un ancho de modal adaptable tanto a celular (360px+) como a PC."""
        ancho_pag = getattr(page, "width", None) or 480
        return max(290, min(int(ancho_pag) - 36, 480))

    def obtener_ancho_modal_amplio() -> int:
        """Calcula un ancho cómodo y espacioso para la Calculadora de Productos y Facturas."""
        ancho_pag = getattr(page, "width", None) or 520
        return max(300, min(int(ancho_pag) - 24, 660))

    def copiar_texto_portapapeles(texto: str, etiqueta: str = "Comprobante"):
        """Copia texto al portapapeles de forma compatible con Android y PC."""
        if hasattr(page, "run_task"):
            try:
                page.run_task(clipboard_service.set, texto)
                notificar(f"{etiqueta} copiado al portapapeles.")
                return
            except Exception:
                pass
        notificar(f"{etiqueta} listo en pantalla.")

    async def _guardar_pdf_nativo_async(nombre_archivo: str, pdf_bytes: bytes, ruta_respaldo: str = ""):
        try:
            ruta_elegida = await file_picker.save_file(
                dialog_title="Guardar Factura / Reporte PDF",
                file_name=nombre_archivo,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                src_bytes=pdf_bytes,
            )
            if ruta_elegida:
                if os.path.isfile(ruta_elegida) and os.path.getsize(ruta_elegida) == 0:
                    with open(ruta_elegida, "wb") as f:
                        f.write(pdf_bytes)
                notificar(f"PDF guardado correctamente: {os.path.basename(ruta_elegida)}")
                if sys.platform.startswith("win"):
                    try:
                        os.startfile(ruta_elegida)
                    except Exception:
                        pass
            else:
                if ruta_respaldo and os.path.isfile(ruta_respaldo):
                    notificar(f"PDF disponible en: {ruta_respaldo}")
        except Exception:
            if ruta_respaldo and os.path.isfile(ruta_respaldo):
                notificar(f"PDF guardado en: {ruta_respaldo}")
                if sys.platform.startswith("win"):
                    try:
                        os.startfile(ruta_respaldo)
                    except Exception:
                        pass
            else:
                notificar("No se pudo guardar el PDF.", es_error=True)

    def guardar_pdf_nativo(nombre_archivo: str, pdf_bytes: bytes, ruta_respaldo: str = ""):
        """Guarda un PDF en Android (selector nativo Descargas/Documentos) y en PC."""
        if hasattr(page, "run_task"):
            page.run_task(_guardar_pdf_nativo_async, nombre_archivo, pdf_bytes, ruta_respaldo)
        elif ruta_respaldo:
            notificar(f"PDF guardado en: {ruta_respaldo}")

    # =========================================================================
    # NOTIFICACIONES
    # =========================================================================
    def notificar(mensaje: str, es_error: bool = False):
        """Muestra una barra de notificación temporal."""
        sb = ft.SnackBar(
            content=ft.Text(mensaje, color=ft.Colors.WHITE, weight=ft.FontWeight.W_500, size=13),
            bgcolor="#DC2626" if es_error else "#0D9488",
            duration=2800,
        )
        page.show_dialog(sb)

    # =========================================================================
    # UTILIDADES VISUALES DE IMAGEN DE PRODUCTO (MINIATURA, ZOOM Y GALERÍA/PC)
    # =========================================================================
    def obtener_icono_categoria_producto(nombre: Optional[str]):
        """Devuelve un ícono representativo cuando el artículo aún no tiene fotografía propia."""
        nom = (nombre or "").upper()
        if any(k in nom for k in ("ROUTER", "MODEM", "MODEN", "WIFI", "WIFE", "SWITCH", "SWICHT", "ANTENA")):
            return ft.Icons.ROUTER_ROUNDED
        if any(k in nom for k in ("AUDIFONO", "AUDÍFONO", "CORNETA", "PARLANTE", "BARRA DE SONIDO", "MICROFONO")):
            return ft.Icons.HEADPHONES_ROUNDED
        if any(k in nom for k in ("TECLADO", "COMBO")):
            return ft.Icons.KEYBOARD_ALT_OUTLINED
        if "MOUSE" in nom:
            return ft.Icons.MOUSE_OUTLINED
        if any(k in nom for k in ("DISCO", "SSD", "HDD", "PENDRIVE", "MEMORIA", "RAM")):
            return ft.Icons.STORAGE_ROUNDED
        if any(k in nom for k in ("CAMARA", "CÁMARA", "WEBCAM", "BALOOM", "BALON")):
            return ft.Icons.VIDEOCAM_OUTLINED
        if any(k in nom for k in ("UPS", "BATERIA", "REGULADOR", "FUENTE", "CARGADOR", "TRANSFORMADOR")):
            return ft.Icons.BATTERY_CHARGING_FULL_ROUNDED
        if any(k in nom for k in ("CABLE", "ADAPTADOR", "HDMI", "VGA", "USB", "CONECTOR", "BOBINA", "HUB")):
            return ft.Icons.CABLE_ROUNDED
        if any(k in nom for k in ("MONITOR", "PANTALLA", "TELEFONO")):
            return ft.Icons.MONITOR_ROUNDED
        return ft.Icons.INVENTORY_2_OUTLINED

    def construir_miniatura_producto(p: Dict[str, Any], tamano: int = 44, on_tap=None) -> ft.Container:
        """Crea una miniatura redondeada (foto real o ícono de categoría) para buscadores y listas."""
        p_c = pal()
        src_img = database.obtener_src_imagen_producto(p.get("imagen_ruta"))
        icono_cat = obtener_icono_categoria_producto(p.get("nombre"))
        if src_img is not None:
            contenido = ft.Image(
                src=src_img,
                width=tamano,
                height=tamano,
                fit=ft.BoxFit.COVER,
                border_radius=8,
                error_content=ft.Icon(icono_cat, color=p_c["accent"], size=int(tamano * 0.52)),
            )
        else:
            contenido = ft.Icon(icono_cat, color=p_c["accent"], size=int(tamano * 0.52))

        return ft.Container(
            content=contenido,
            width=tamano,
            height=tamano,
            bgcolor=p_c["img_bg"],
            border=ft.Border.all(1, p_c["border"]),
            border_radius=9,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            ink=bool(on_tap),
            on_click=on_tap,
        )

    async def _elegir_y_guardar_imagen_async(sku_ref: str, al_guardar_cb):
        try:
            archivos = await file_picker.pick_files(
                dialog_title="Seleccionar imagen del producto",
                file_type=ft.FilePickerFileType.IMAGE,
                with_data=True,
            )
            if not archivos:
                return
            sel = archivos[0]
            nueva_ruta = database.guardar_imagen_producto_archivo(
                nombre_archivo=getattr(sel, "name", None) or "producto.jpg",
                contenido_bytes=getattr(sel, "bytes", None),
                ruta_origen=getattr(sel, "path", None),
                sku_ref=sku_ref,
            )
            if nueva_ruta:
                al_guardar_cb(nueva_ruta)
            else:
                notificar("No se pudo guardar la imagen seleccionada.", es_error=True)
        except Exception as ex:
            notificar(f"Error al cargar imagen: {ex}", es_error=True)

    def lanzar_selector_imagen(sku_ref: str, al_guardar_cb):
        """Abre el selector nativo de galería/archivos en Android y PC."""
        if hasattr(page, "run_task"):
            page.run_task(_elegir_y_guardar_imagen_async, sku_ref, al_guardar_cb)

    def abrir_visor_imagen_producto(producto_id: Optional[int]):
        """Abre la vista grande de la imagen del producto y permite subir/cambiar/quitar su foto."""
        if not producto_id:
            return
        p = database.obtener_producto_por_id(producto_id)
        if not p:
            return
        p_c = pal()
        precios = database.calcular_precios_producto(p, estado["tasa_bcv"], estado["tasa_reposicion"])

        contenedor_preview = ft.Container(
            width=260,
            height=240,
            bgcolor=p_c["img_bg"],
            border=ft.Border.all(1.5, p_c["border"]),
            border_radius=14,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

        in_url_img = ft.TextField(
            label="O pegar enlace URL de imagen (opcional)",
            value=p.get("imagen_ruta") if str(p.get("imagen_ruta") or "").startswith(("http://", "https://")) else "",
            hint_text="https://ejemplo.com/foto.jpg",
            text_size=12,
            height=40,
            border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            expand=True,
        )

        btn_quitar_foto = ft.TextButton(
            content="Quitar foto",
            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
            icon_color="#DC2626",
            visible=bool(p.get("imagen_ruta")),
        )

        def refrescar_contenido_visor():
            prod_act = database.obtener_producto_por_id(producto_id) or p
            src_actual = database.obtener_src_imagen_producto(prod_act.get("imagen_ruta"))
            btn_quitar_foto.visible = bool(prod_act.get("imagen_ruta"))
            if src_actual is not None:
                contenedor_preview.content = ft.Image(
                    src=src_actual,
                    width=256,
                    height=236,
                    fit=ft.BoxFit.CONTAIN,
                    border_radius=12,
                    error_content=ft.Icon(obtener_icono_categoria_producto(prod_act["nombre"]), size=72, color=p_c["accent"]),
                )
            else:
                contenedor_preview.content = ft.Column(
                    controls=[
                        ft.Icon(obtener_icono_categoria_producto(prod_act["nombre"]), size=68, color=p_c["accent"]),
                        ft.Text("Sin foto asignada todavía", size=12, color=p_c["muted"], weight=ft.FontWeight.W_600),
                        ft.Text("Pulsa «Elegir de Galería / PC» para agregarla", size=11, color=p_c["muted"]),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=4,
                )

        def aplicar_nueva_imagen(ruta_guardada: Optional[str]):
            database.actualizar_solo_imagen_producto(producto_id, ruta_guardada)
            refrescar_contenido_visor()
            renderizar_pagina_actual(actualizar_ui=True)
            notificar("Imagen del producto actualizada." if ruta_guardada else "Imagen eliminada del producto.")

        def guardar_url_manual(ev=None):
            url_limpia = (in_url_img.value or "").strip()
            if not url_limpia.startswith(("http://", "https://")):
                notificar("Ingresa un enlace válido que inicie con http:// o https://", es_error=True)
                return
            aplicar_nueva_imagen(url_limpia)

        btn_quitar_foto.on_click = lambda ev: aplicar_nueva_imagen(None)
        refrescar_contenido_visor()

        dlg_img = ft.AlertDialog(
            inset_padding=ft.Padding.symmetric(horizontal=12, vertical=16),
            title=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.IMAGE_OUTLINED, color="#0D9488"),
                            ft.Text(p["sku"], size=15, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p_c["muted"], on_click=lambda ev: (page.pop_dialog(), page.update())),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(p["nombre"], size=13, weight=ft.FontWeight.BOLD, color=p_c["text"], text_align=ft.TextAlign.CENTER),
                        ft.Text(
                            f"Stock: {p['cantidad']} u. • Venta: {precios['precio_base_str']} • BCV: {precios['precio_venta_bcv_usd_str']}",
                            size=11,
                            color=p_c["subtext"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Row(controls=[contenedor_preview], alignment=ft.MainAxisAlignment.CENTER),
                        ft.FilledButton(
                            content="Elegir Foto de Galería / PC",
                            icon=ft.Icons.ADD_A_PHOTO_ROUNDED,
                            bgcolor="#0D9488",
                            color=ft.Colors.WHITE,
                            height=40,
                            on_click=lambda ev: lanzar_selector_imagen(p["sku"], aplicar_nueva_imagen),
                        ),
                        ft.Row(
                            controls=[
                                in_url_img,
                                ft.IconButton(
                                    icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                                    icon_color="#0D9488",
                                    tooltip="Aplicar enlace URL de imagen",
                                    on_click=guardar_url_manual,
                                ),
                            ],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Row(
                            controls=[
                                btn_quitar_foto,
                                ft.TextButton(content="Cerrar", on_click=lambda ev: (page.pop_dialog(), page.update())),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                    ],
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal(),
            ),
            actions=[],
        )
        page.show_dialog(dlg_img)

    # =========================================================================
    # PANEL DE TASAS Y MULTIPLICADOR GLOBAL (BCV + BASE 1100 EDITABLE)
    # =========================================================================
    txt_titulo_app = ft.Text(
        APP_NOMBRE,
        size=18,
        weight=ft.FontWeight.BOLD,
        color="#0F172A",
        tooltip="REM v1.3 - Sistema de Gestión de Inventario",
    )
    icono_app = ft.Image(
        src="logo_rem.png",
        width=30,
        height=30,
        border_radius=6,
        fit=ft.BoxFit.CONTAIN,
        tooltip="Logo oficial REM v1.3",
        error_content=ft.Icon(ft.Icons.INVENTORY_ROUNDED, color="#0284C7", size=22),
    )

    lbl_titulo_bcv = ft.Text("Tasa Dólar BCV", size=10, color="#64748B", weight=ft.FontWeight.W_500)
    lbl_titulo_mult = ft.Text("Multiplicador Global", size=10, color="#64748B", weight=ft.FontWeight.W_500)
    txt_tasa_bcv = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color="#0F172A")
    txt_tasa_repo = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color="#B45309")
    lbl_fecha_tasa = ft.Text("", size=10, color="#64748B")
    badge_estado_tasas = ft.Container(
        content=ft.Text("SQLITE", size=9, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
        bgcolor="#0284C7",
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=10,
    )

    def refrescar_tasa_api(e=None):
        """Sincroniza la tasa BCV desde DolarApi cuando el usuario lo solicita."""
        btn_sync_api.disabled = True
        lbl_fecha_tasa.value = "Consultando DolarApi en línea..."
        page.update()

        def tarea_red():
            res = dolar_service.obtener_tasa_dolar(forzar_red=True)
            if res.get("online"):
                # Actualizamos la Tasa BCV desde API conservando el Multiplicador Global si el usuario no desea pisarlo
                estado["tasa_bcv"] = float(res["bcv"])
                estado["tasa_online"] = True
                estado["tasa_mensaje"] = f"Tasa BCV API ({res['fecha']})"
                database.actualizar_tasas(estado["tasa_bcv"], estado["tasa_reposicion"])
            else:
                estado["tasa_online"] = False
                estado["tasa_mensaje"] = "Sin conexión: usando valores locales"
            actualizar_panel_tasas()
            actualizar_kpis()
            renderizar_pagina_actual()
            btn_sync_api.disabled = False
            page.update()

            if res.get("online"):
                notificar(
                    f"Tasa BCV actualizada a {database.formatear_bs(estado['tasa_bcv'])} | "
                    f"Multiplicador: {estado['tasa_reposicion']:,.2f}"
                )
            else:
                notificar("Sin acceso a internet. Se mantienen tus tasas locales.", es_error=True)

        threading.Thread(target=tarea_red, daemon=True).start()

    def abrir_modal_tasas(e=None):
        """Modal para editar el Multiplicador Global (1100) y la Tasa BCV recalibrando todo el inventario."""
        p_col = pal()
        in_bcv = ft.TextField(
            label="Tasa Oficial Dólar BCV (Bs/$)",
            value=f"{estado['tasa_bcv']:.2f}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border_radius=8,
            content_padding=10,
        )
        in_repo = ft.TextField(
            label="Multiplicador Global / Precio Base Bs. (ej. 1100)",
            value=f"{estado['tasa_reposicion']:.2f}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border_radius=8,
            content_padding=10,
            autofocus=True,
        )
        lbl_ejemplo = ft.Text("", size=12, color=p_col["accent"], weight=ft.FontWeight.W_600)

        def actualizar_preview_tasas(ev=None):
            try:
                bcv_v = float((in_bcv.value or "").replace(",", "."))
                rep_v = float((in_repo.value or "").replace(",", "."))
                if bcv_v > 0 and rep_v > 0:
                    factor = rep_v / bcv_v
                    ej_mult = 10.0 * rep_v
                    ej_bcv_bs = 10.0 * bcv_v
                    ej_aj_usd = ej_mult / bcv_v
                    lbl_ejemplo.value = (
                        f"Ejemplo artículo base $10.00 (factor ×{factor:.4f}):\n"
                        f"• Multiplicación (× {rep_v:,.0f}): {database.formatear_bs(ej_mult)}\n"
                        f"• A Tasa BCV ({bcv_v:,.2f}): {database.formatear_bs(ej_bcv_bs)}\n"
                        f"• Ajustado BCV en USD: ${ej_aj_usd:,.2f}"
                    )
                else:
                    lbl_ejemplo.value = "Ambos montos deben ser mayores a 0"
            except Exception:
                lbl_ejemplo.value = "Ingresa valores numéricos válidos"
            if ev is not None:
                page.update()

        def aplicar_preset_mult(valor: float):
            in_repo.value = f"{valor:.2f}"
            actualizar_preview_tasas(ev="preset")

        actualizar_preview_tasas()
        in_bcv.on_change = actualizar_preview_tasas
        in_repo.on_change = actualizar_preview_tasas

        def cerrar(ev):
            page.pop_dialog()
            page.update()

        def guardar_tasas(ev):
            try:
                nuevo_bcv = float((in_bcv.value or "").strip().replace(",", "."))
                nuevo_repo = float((in_repo.value or "").strip().replace(",", "."))
            except ValueError:
                notificar("Ingresa montos numéricos válidos (ej. 914.02 y 1100)", es_error=True)
                return

            if nuevo_bcv <= 0 or nuevo_repo <= 0:
                notificar("Ambos valores deben ser mayores a cero", es_error=True)
                return

            database.actualizar_tasas(nuevo_bcv, nuevo_repo)
            estado["tasa_bcv"] = nuevo_bcv
            estado["tasa_reposicion"] = nuevo_repo
            estado["tasa_online"] = False
            estado["tasa_mensaje"] = "Editado manualmente (SQLite)"

            page.pop_dialog()
            actualizar_panel_tasas()
            actualizar_kpis()
            renderizar_pagina_actual()
            notificar(
                f"Actualizado: BCV {database.formatear_bs(nuevo_bcv)} | "
                f"Multiplicador Global {nuevo_repo:,.2f}"
            )

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row([ft.Icon(ft.Icons.TUNE_ROUNDED, color="#0284C7"), ft.Text("Editar Multiplicador y Tasa BCV", size=15, weight=ft.FontWeight.BOLD)], spacing=8),
                    ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=p_col["muted"], tooltip="Cerrar ventana de tasas", on_click=cerrar),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "Si aumenta la tasa BCV o aumentas el multiplicador global (ej. 1100 -> 1200), "
                            "todos los precios del catálogo se recalculan al instante.",
                            size=12,
                            color=p_col["muted"],
                        ),
                        in_bcv,
                        in_repo,
                        ft.Row(
                            controls=[
                                ft.Text("Valores rápidos:", size=11, color=p_col["muted"]),
                                ft.OutlinedButton(content="1100", tooltip="Aplicar multiplicador rápido 1.100,00 Bs.", on_click=lambda e: aplicar_preset_mult(1100.0)),
                                ft.OutlinedButton(content="1150", tooltip="Aplicar multiplicador rápido 1.150,00 Bs.", on_click=lambda e: aplicar_preset_mult(1150.0)),
                                ft.OutlinedButton(content="1200", tooltip="Aplicar multiplicador rápido 1.200,00 Bs.", on_click=lambda e: aplicar_preset_mult(1200.0)),
                            ],
                            spacing=6,
                            wrap=True,
                        ),
                        ft.Container(
                            content=lbl_ejemplo,
                            bgcolor=p_col["repo_box_bg"],
                            border=ft.Border.all(1, p_col["repo_box_border"]),
                            border_radius=8,
                            padding=10,
                        ),
                        ft.Divider(height=10, color=p_col["border"]),
                        ft.FilledButton(
                            content="Aplicar a Todo el Inventario",
                            icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                            bgcolor="#0284C7",
                            color=ft.Colors.WHITE,
                            height=44,
                            tooltip="Guardar tasas y recalcular todo el catálogo",
                            on_click=guardar_tasas,
                        ),
                        ft.TextButton(content="Cancelar", tooltip="Cerrar sin guardar cambios", on_click=cerrar),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    btn_sync_api = ft.IconButton(
        icon=ft.Icons.REFRESH_ROUNDED,
        icon_color="#0284C7",
        icon_size=18,
        width=28,
        height=28,
        padding=0,
        tooltip="Actualizar tasa BCV desde DolarApi (internet)",
        on_click=refrescar_tasa_api,
    )

    badge_resumen_compacto = ft.Container(
        content=ft.Text("", size=10, weight=ft.FontWeight.BOLD, color="#92400E"),
        bgcolor="#FEF3C7",
        border=ft.Border.all(1, "#F59E0B"),
        border_radius=12,
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        visible=False,
        animate=ft.Animation(200, ft.AnimationCurve.EASE_OUT),
        ink=True,
        tooltip="Editar Tasa BCV / Multiplicador 1100",
        on_click=abrir_modal_tasas,
    )

    def actualizar_panel_tasas():
        p_col = pal()
        bcv_s = database.formatear_bs(estado["tasa_bcv"])
        rep_s = database.formatear_bs(estado["tasa_reposicion"])
        factor = estado["tasa_reposicion"] / estado["tasa_bcv"] if estado["tasa_bcv"] > 0 else 1.0

        lbl_titulo_bcv.color = p_col["muted"]
        lbl_titulo_mult.color = p_col["muted"]
        txt_tasa_bcv.value = bcv_s
        txt_tasa_bcv.color = p_col["text"]
        txt_tasa_repo.value = rep_s
        txt_tasa_repo.color = p_col["mult_box_txt"]
        lbl_fecha_tasa.value = f"{estado['tasa_mensaje']} • Relación: ×{factor:.4f}"
        lbl_fecha_tasa.color = p_col["muted"]

        badge_resumen_compacto.bgcolor = p_col["mult_box_bg"]
        badge_resumen_compacto.border = ft.Border.all(1, p_col["mult_box_border"])
        badge_resumen_compacto.content.color = p_col["mult_box_txt"]
        badge_resumen_compacto.content.value = f"BCV {estado['tasa_bcv']:,.2f} | ×{estado['tasa_reposicion']:,.0f}"

        if estado["tasa_online"]:
            badge_estado_tasas.bgcolor = "#10B981"
            badge_estado_tasas.content.value = "API LIVE"
        else:
            badge_estado_tasas.bgcolor = "#0284C7"
            badge_estado_tasas.content.value = "LOCAL"

    actualizar_panel_tasas()

    def on_hover_tasa_card(e):
        is_h = (e.data is True or str(e.data).lower() == "true")
        p_col = pal()
        card_tasa_dolar.scale = 1.01 if is_h else 1.0
        card_tasa_dolar.border = ft.Border.all(
            1.5 if is_h else 1, p_col["accent"] if is_h else p_col["border"]
        )
        page.update()

    btn_editar_tasa_inline = ft.Container(
        content=ft.Row(
            controls=[
                ft.Icon(ft.Icons.TUNE_ROUNDED, size=13, color="#0F766E"),
                ft.Text("Editar Tasa", size=10, weight=ft.FontWeight.BOLD, color="#0F766E"),
            ],
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor="#CCFBF1",
        border=ft.Border.all(1, "#5EEAD4"),
        border_radius=14,
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        ink=True,
        tooltip="Editar Tasa Dólar BCV y Multiplicador Global (1100)",
        on_click=abrir_modal_tasas,
    )

    card_tasa_dolar = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.CURRENCY_EXCHANGE_ROUNDED, color="#0D9488", size=18),
                                ft.Text(
                                    "TASAS DEL DÓLAR Y MULTIPLICADOR",
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color="#0D9488",
                                    expand_loose=True,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                badge_estado_tasas,
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            expand=True,
                        ),
                        ft.Row(
                            controls=[btn_editar_tasa_inline, btn_sync_api],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    controls=[
                        ft.Column(controls=[lbl_titulo_bcv, txt_tasa_bcv], spacing=1, expand=True),
                        ft.Column(controls=[lbl_titulo_mult, txt_tasa_repo], spacing=1, expand=True),
                    ],
                    spacing=8,
                ),
                lbl_fecha_tasa,
            ],
            spacing=3,
        ),
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#D8E2EE"),
        border_radius=13,
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        scale=1.0,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(180, ft.AnimationCurve.EASE_OUT_CUBIC),
        tooltip="Panel de Tasa Oficial BCV y Multiplicador Global.",
        on_hover=on_hover_tasa_card,
    )

    # =========================================================================
    # MÉTRICAS KPI DEL INVENTARIO (SIN ResponsiveRow PARA MÁXIMA VELOCIDAD)
    # =========================================================================
    txt_kpi_total_prods = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color="#0F172A")
    txt_kpi_total_stock = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color="#059669")
    txt_kpi_con_stock = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color="#0284C7")
    txt_kpi_valor_bcv = ft.Text("$0.00", size=14, weight=ft.FontWeight.BOLD, color="#7C3AED")

    kpi_containers = []
    kpi_titulos = []

    def kpi_box(titulo: str, txt_control: ft.Text, icon_name, color_accent: str, on_click_cb=None, tooltip_txt: str = ""):
        lbl_t = ft.Text(titulo, size=10, color="#64748B", weight=ft.FontWeight.W_500)
        kpi_titulos.append(lbl_t)
        cont = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(icon_name, color=color_accent, size=18),
                    ft.Column(controls=[lbl_t, txt_control], spacing=0, expand=True),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, "#E2E8F0"),
            border_radius=10,
            padding=5,
            expand=True,
            scale=1.0,
            animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
            animate_scale=ft.Animation(180, ft.AnimationCurve.EASE_OUT_CUBIC),
            ink=True,
            tooltip=tooltip_txt,
            on_click=on_click_cb,
        )

        def on_hover_kpi(e, box=cont, accent=color_accent):
            is_h = (e.data is True or str(e.data).lower() == "true")
            p_col = pal()
            box.scale = 1.02 if is_h else 1.0
            box.border = ft.Border.all(1.5 if is_h else 1, accent if is_h else p_col["border"])
            page.update()

        cont.on_hover = on_hover_kpi
        kpi_containers.append(cont)
        return cont

    kpi_prods = kpi_box(
        "Artículos",
        txt_kpi_total_prods,
        ft.Icons.CATEGORY_OUTLINED,
        "#0284C7",
        on_click_cb=lambda e: cambiar_filtro_categoria("todos"),
        tooltip_txt="Total de artículos registrados (toca para ver todos de la A a la Z)",
    )
    kpi_unidades = kpi_box(
        "Unidades Stock",
        txt_kpi_total_stock,
        ft.Icons.INVENTORY_2_OUTLINED,
        "#059669",
        on_click_cb=lambda e: cambiar_filtro_categoria("stock"),
        tooltip_txt="Suma total de unidades físicas en existencia (toca para filtrar con stock)",
    )
    kpi_stock = kpi_box(
        "Con Stock (>0)",
        txt_kpi_con_stock,
        ft.Icons.CHECK_CIRCLE_OUTLINE,
        "#0284C7",
        on_click_cb=lambda e: cambiar_filtro_categoria("stock"),
        tooltip_txt="Productos disponibles frente al catálogo total (toca para filtrar disponibles)",
    )
    kpi_valor = kpi_box(
        "Valor Ajust. BCV",
        txt_kpi_valor_bcv,
        ft.Icons.PAYMENTS_OUTLINED,
        "#7C3AED",
        on_click_cb=abrir_modal_tasas,
        tooltip_txt="Valor total del stock ajustado a tasa BCV (toca para editar tasas)",
    )

    barra_kpis = ft.Column(controls=[], spacing=5)

    def actualizar_layout_kpis():
        if es_ancho_movil():
            barra_kpis.controls = [
                ft.Row(controls=[kpi_prods, kpi_unidades], spacing=6),
                ft.Row(controls=[kpi_stock, kpi_valor], spacing=6),
            ]
        else:
            barra_kpis.controls = [
                ft.Row(controls=[kpi_prods, kpi_unidades, kpi_stock, kpi_valor], spacing=6),
            ]

    actualizar_layout_kpis()

    def actualizar_kpis():
        stats = database.obtener_resumen_estadisticas()
        txt_kpi_total_prods.value = str(stats["total_items"])
        txt_kpi_total_stock.value = f"{stats['total_unidades']} u."
        txt_kpi_con_stock.value = f"{stats['items_con_stock']} / {stats['total_items']}"
        txt_kpi_valor_bcv.value = database.formatear_usd(stats["valor_bcv_ajustado_usd"])

    actualizar_kpis()

    # =========================================================================
    # BUSCADOR COMPACTO, ANIMACIONES DE CABECERA (CON HOVER) Y FILTROS
    # =========================================================================
    async def _scroll_lista_al_inicio():
        try:
            await lista_cards_container.scroll_to(
                offset=0,
                duration=180,
                curve=ft.AnimationCurve.EASE_OUT_CUBIC,
            )
        except Exception:
            pass

    def ir_al_inicio_lista():
        """Reposiciona la lista suavemente al primer resultado (offset=0)."""
        estado["ultimo_cambio_compacto"] = time.monotonic()
        if hasattr(page, "run_task"):
            try:
                page.run_task(_scroll_lista_al_inicio)
            except Exception:
                pass

    def on_busqueda_focus(e):
        """Colapsa los módulos inferiores al tocar el buscador para que el teclado móvil no tape la barra."""
        if not estado["modo_compacto"]:
            aplicar_modo_compacto(True, actualizar_ui=True)

    def on_busqueda_change(e):
        estado["filtro_texto"] = input_busqueda.value or ""
        estado["pagina_actual"] = 1
        if estado["filtro_texto"].strip():
            aplicar_modo_compacto(True, actualizar_ui=False)
        recargar_datos_y_renderizar()

    def limpiar_busqueda(e):
        if not input_busqueda.value and not estado["filtro_texto"]:
            return
        input_busqueda.value = ""
        estado["filtro_texto"] = ""
        estado["pagina_actual"] = 1
        recargar_datos_y_renderizar()

    input_busqueda = ft.TextField(
        hint_text="Buscar nombre, característica, SKU o ubicación...",
        prefix_icon=ft.Icons.SEARCH,
        suffix=ft.IconButton(
            ft.Icons.CLEAR,
            icon_size=16,
            padding=0,
            on_click=limpiar_busqueda,
            tooltip="Limpiar búsqueda actual",
        ),
        bgcolor=ft.Colors.WHITE,
        border_color="#94A3B8",
        focused_border_color="#0D9488",
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=8, vertical=6),
        text_size=13,
        height=42,
        expand=True,
        tooltip="Buscar artículos por nombre, característica, código SKU o ubicación",
        on_focus=on_busqueda_focus,
        on_change=on_busqueda_change,
    )

    btn_quick_calc = ft.IconButton(
        icon=ft.Icons.SHOPPING_CART_CHECKOUT_ROUNDED,
        icon_color="#059669",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Abrir Calculadora de productos (Carrito e Historial)",
        on_click=lambda e: abrir_modal_calculadora_productos(e),
    )
    btn_quick_factura = ft.IconButton(
        icon=ft.Icons.RECEIPT_LONG_ROUNDED,
        icon_color="#4F46E5",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Generar Factura Formato Estándar de Venezuela",
        on_click=lambda e: abrir_modal_factura_venezuela(e),
    )
    btn_quick_tasa = ft.IconButton(
        icon=ft.Icons.CURRENCY_EXCHANGE_ROUNDED,
        icon_color="#B45309",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Editar Tasa BCV / Multiplicador 1100",
        on_click=lambda e: abrir_modal_tasas(e),
    )
    btn_quick_import = ft.IconButton(
        icon=ft.Icons.UPLOAD_FILE_ROUNDED,
        icon_color="#0284C7",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Importar artículos desde CSV, SVG o TXT",
        on_click=lambda e: abrir_modal_importar(e),
    )
    btn_quick_export = ft.IconButton(
        icon=ft.Icons.PRINT_ROUNDED,
        icon_color="#334155",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Exportar o imprimir reporte PDF / HTML",
        on_click=lambda e: abrir_modal_exportacion(e),
    )
    btn_quick_info = ft.IconButton(
        icon=ft.Icons.INFO_OUTLINE_ROUNDED,
        icon_color="#0284C7",
        icon_size=18,
        width=32,
        height=32,
        padding=0,
        tooltip="Acerca de REM v1.3 (Autor, Copyright y Versión)",
        on_click=lambda e: abrir_modal_acerca_de(e),
    )

    modulos_accesibles_compactos = ft.Container(
        content=ft.Row(
            controls=[btn_quick_calc, btn_quick_factura],
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        width=0,
        opacity=0.0,
        animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_size=ft.Animation(220, ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_opacity=ft.Animation(200, ft.AnimationCurve.EASE_IN_OUT),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    def aplicar_modo_compacto(compacto: bool, actualizar_ui: bool = True):
        """Despliega u oculta la barra superior con animación real de altura, escala y desplazamiento."""
        if estado["modo_compacto"] == compacto:
            return
        estado["modo_compacto"] = compacto
        estado["ultimo_cambio_compacto"] = time.monotonic()

        panel_superior_colapsable.height = 0 if compacto else obtener_altura_panel_expandido()
        panel_superior_colapsable.opacity = 0.0 if compacto else 1.0
        panel_superior_colapsable.scale = 0.96 if compacto else 1.0
        panel_superior_colapsable.offset = ft.Offset(0, -0.05) if compacto else ft.Offset(0, 0)

        modulos_accesibles_compactos.width = 68 if compacto else 0
        modulos_accesibles_compactos.opacity = 1.0 if compacto else 0.0
        badge_resumen_compacto.visible = compacto

        icono_toggle_compacto.rotate = ft.Rotate(math.pi if compacto else 0)
        btn_toggle_compacto_box.tooltip = (
            "Desplegar módulos y resumen" if compacto else "Ocultar módulos y resumen"
        )
        if actualizar_ui:
            page.update()

    def toggle_modo_compacto_manual(e=None):
        aplicar_modo_compacto(not estado["modo_compacto"], actualizar_ui=True)

    icono_toggle_compacto = ft.Icon(
        ft.Icons.KEYBOARD_ARROW_UP_ROUNDED,
        color="#475569",
        size=20,
        rotate=ft.Rotate(0),
        animate_rotation=ft.Animation(260, ft.AnimationCurve.EASE_OUT_CUBIC),
    )

    def on_hover_toggle_compacto(e):
        is_h = (e.data is True or str(e.data).lower() == "true")
        p_col = pal()
        btn_toggle_compacto_box.scale = 1.07 if is_h else 1.0
        btn_toggle_compacto_box.bgcolor = p_col["sku_bg"] if is_h else p_col["card"]
        btn_toggle_compacto_box.border = ft.Border.all(
            1.5 if is_h else 1, p_col["accent"] if is_h else p_col["border"]
        )
        page.update()

    btn_toggle_compacto_box = ft.Container(
        content=icono_toggle_compacto,
        width=36,
        height=36,
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#CBD5E1"),
        border_radius=18,
        alignment=ft.Alignment.CENTER,
        scale=1.0,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(180, ft.AnimationCurve.EASE_OUT_CUBIC),
        ink=True,
        tooltip="Ocultar barra de información",
        on_click=toggle_modo_compacto_manual,
        on_hover=on_hover_toggle_compacto,
    )

    # Row SIN wrap=True para que expand=True estire la barra de búsqueda sin errores de layout
    fila_busqueda = ft.Row(
        controls=[input_busqueda, modulos_accesibles_compactos, btn_toggle_compacto_box],
        spacing=4,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    def actualizar_estilo_chips():
        p_col = pal()
        cat = estado["categoria_filtro"]
        btn_chip_todos.bgcolor = "#0F766E" if cat == "todos" else p_col["chip_inactive_bg"]
        btn_chip_todos.content.color = ft.Colors.WHITE if cat == "todos" else p_col["chip_inactive_txt"]
        btn_chip_todos.border = ft.Border.all(1, "#0F766E" if cat == "todos" else p_col["border"])

        btn_chip_stock.bgcolor = "#059669" if cat == "stock" else p_col["chip_inactive_bg"]
        btn_chip_stock.content.color = ft.Colors.WHITE if cat == "stock" else p_col["chip_inactive_txt"]
        btn_chip_stock.border = ft.Border.all(1, "#059669" if cat == "stock" else p_col["border"])

        btn_chip_agotados.bgcolor = "#E11D48" if cat == "agotados" else p_col["chip_inactive_bg"]
        btn_chip_agotados.content.color = ft.Colors.WHITE if cat == "agotados" else p_col["chip_inactive_txt"]
        btn_chip_agotados.border = ft.Border.all(1, "#E11D48" if cat == "agotados" else p_col["border"])

    def cambiar_filtro_categoria(categoria: str):
        estado["categoria_filtro"] = categoria
        estado["solo_stock"] = (categoria == "stock")
        estado["pagina_actual"] = 1
        barra_navegacion.selected_index = 1 if categoria == "stock" else 0
        actualizar_estilo_chips()
        recargar_datos_y_renderizar()
        ir_al_inicio_lista()

    def crear_hover_chip(chip_ctrl: ft.Container, categoria: str):
        def _on_hover(e):
            is_h = (e.data is True or str(e.data).lower() == "true")
            p_col = pal()
            chip_ctrl.scale = 1.04 if is_h else 1.0
            if estado["categoria_filtro"] != categoria:
                chip_ctrl.border = ft.Border.all(
                    1.5 if is_h else 1, p_col["accent"] if is_h else p_col["border"]
                )
            page.update()
        return _on_hover

    btn_chip_todos = ft.Container(
        content=ft.Text("Todos (A-Z)", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
        bgcolor="#0F766E",
        border=ft.Border.all(1, "#0F766E"),
        border_radius=18,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        scale=1.0,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(160, ft.AnimationCurve.EASE_OUT_CUBIC),
        tooltip="Mostrar todo el inventario (orden A-Z con stock primero)",
        on_click=lambda e: cambiar_filtro_categoria("todos"),
        ink=True,
    )
    btn_chip_todos.on_hover = crear_hover_chip(btn_chip_todos, "todos")

    btn_chip_stock = ft.Container(
        content=ft.Text("Con Stock (>0)", size=11, weight=ft.FontWeight.BOLD, color="#334155"),
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#CBD5E1"),
        border_radius=18,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        scale=1.0,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(160, ft.AnimationCurve.EASE_OUT_CUBIC),
        tooltip="Filtrar únicamente artículos disponibles en stock (> 0)",
        on_click=lambda e: cambiar_filtro_categoria("stock"),
        ink=True,
    )
    btn_chip_stock.on_hover = crear_hover_chip(btn_chip_stock, "stock")

    btn_chip_agotados = ft.Container(
        content=ft.Text("Agotados", size=11, weight=ft.FontWeight.BOLD, color="#334155"),
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#CBD5E1"),
        border_radius=18,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        scale=1.0,
        animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(160, ft.AnimationCurve.EASE_OUT_CUBIC),
        tooltip="Filtrar únicamente artículos agotados (stock = 0)",
        on_click=lambda e: cambiar_filtro_categoria("agotados"),
        ink=True,
    )
    btn_chip_agotados.on_hover = crear_hover_chip(btn_chip_agotados, "agotados")

    lbl_contador_resultados = ft.Text("", size=11, color="#475569", weight=ft.FontWeight.W_600)

    fila_filtros = ft.Row(
        controls=[
            btn_chip_todos,
            btn_chip_stock,
            btn_chip_agotados,
            badge_resumen_compacto,
            lbl_contador_resultados,
        ],
        spacing=6,
        run_spacing=4,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )

    # =========================================================================
    # CONTROLES DE PAGINACIÓN RÁPIDA
    # =========================================================================
    lbl_pagina_info = ft.Text("Página 1 de 1", size=12, weight=ft.FontWeight.W_600, color="#334155")

    def ir_pagina_anterior(e):
        if estado["pagina_actual"] > 1:
            estado["pagina_actual"] -= 1
            renderizar_pagina_actual()
            ir_al_inicio_lista()

    def ir_pagina_siguiente(e):
        if estado["pagina_actual"] < estado["total_paginas"]:
            estado["pagina_actual"] += 1
            renderizar_pagina_actual()
            ir_al_inicio_lista()

    btn_pag_ant = ft.IconButton(
        icon=ft.Icons.CHEVRON_LEFT_ROUNDED,
        icon_color="#0F172A",
        icon_size=20,
        padding=0,
        tooltip="Página anterior",
        on_click=ir_pagina_anterior,
    )
    btn_pag_sig = ft.IconButton(
        icon=ft.Icons.CHEVRON_RIGHT_ROUNDED,
        icon_color="#0F172A",
        icon_size=20,
        padding=0,
        tooltip="Página siguiente",
        on_click=ir_pagina_siguiente,
    )

    barra_paginacion = ft.Container(
        content=ft.Row(
            controls=[btn_pag_ant, lbl_pagina_info, btn_pag_sig],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
        ),
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#E2E8F0"),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=8, vertical=0),
    )

    # =========================================================================
    # BARRA RESUMEN FLOTANTE DEL CARRITO / CALCULADORA DE PRODUCTOS
    # =========================================================================
    txt_carrito_flot_titulo = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color="#065F46")
    txt_carrito_flot_sub = ft.Text("", size=11, weight=ft.FontWeight.W_600, color="#047857")

    def vaciar_carrito_global(e=None):
        if not estado["carrito"]:
            return
        estado["carrito"].clear()
        actualizar_indicadores_carrito(actualizar_ui=False)
        renderizar_pagina_actual(actualizar_ui=True)
        notificar("Carrito vaciado.")

    barra_carrito_flotante = ft.Container(
        content=ft.Row(
            controls=[
                ft.Icon(ft.Icons.SHOPPING_CART_CHECKOUT_ROUNDED, color="#059669", size=22),
                ft.Column(
                    controls=[txt_carrito_flot_titulo, txt_carrito_flot_sub],
                    spacing=1,
                    expand=True,
                ),
                ft.FilledButton(
                    content="Ver Carrito",
                    icon=ft.Icons.ARROW_FORWARD_ROUNDED,
                    bgcolor="#059669",
                    color=ft.Colors.WHITE,
                    height=32,
                    style=ft.ButtonStyle(
                        padding=ft.Padding.symmetric(horizontal=10, vertical=0),
                        text_style=ft.TextStyle(size=11, weight=ft.FontWeight.BOLD),
                    ),
                    tooltip="Abrir Calculadora de productos para revisar totales y realizar la compra",
                    on_click=lambda e: abrir_modal_calculadora_productos(e, tab_inicial="carrito"),
                ),
                ft.IconButton(
                    icon=ft.Icons.CLOSE_ROUNDED,
                    icon_color="#059669",
                    icon_size=18,
                    width=28,
                    height=28,
                    padding=0,
                    tooltip="Vaciar productos del carrito",
                    on_click=vaciar_carrito_global,
                ),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor="#ECFDF5",
        border=ft.Border.all(1.5, "#34D399"),
        border_radius=12,
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        visible=False,
        animate=ft.Animation(200, ft.AnimationCurve.EASE_OUT_CUBIC),
    )

    def depurar_carrito_contra_stock():
        """Ajusta automáticamente el carrito si algún producto cambió su stock disponible."""
        if not estado["carrito"]:
            return
        mapa = {p["id"]: int(p.get("cantidad") or 0) for p in database.obtener_productos()}
        eliminar_ids = []
        for pid, cant in list(estado["carrito"].items()):
            disp = mapa.get(pid, 0)
            if disp <= 0 or cant <= 0:
                eliminar_ids.append(pid)
            elif cant > disp:
                estado["carrito"][pid] = disp
        for pid in eliminar_ids:
            estado["carrito"].pop(pid, None)

    def actualizar_indicadores_carrito(actualizar_ui: bool = False):
        """Sincroniza el botón superior y la barra resumen del carrito con los 3 totales en vivo."""
        depurar_carrito_contra_stock()
        p_col = pal()
        res = database.calcular_resumen_carrito(
            estado["carrito"],
            estado["tasa_bcv"],
            estado["tasa_reposicion"],
        )
        unidades = res["total_unidades"]
        articulos = res["total_articulos"]

        if "btn_calculadora_ref" in estado and estado["btn_calculadora_ref"] is not None:
            ctrl_ref = estado["btn_calculadora_ref"]
            texto_calc = f"Calculadora ({unidades})" if unidades > 0 else "Calculadora"
            if hasattr(ctrl_ref, "value"):
                ctrl_ref.value = texto_calc
            else:
                ctrl_ref.content = texto_calc

        if unidades > 0:
            barra_carrito_flotante.visible = True
            barra_carrito_flotante.bgcolor = p_col["cart_bg"]
            barra_carrito_flotante.border = ft.Border.all(1.5, p_col["cart_border"])
            txt_carrito_flot_titulo.color = p_col["cart_txt"]
            txt_carrito_flot_sub.color = p_col["bcv_box_txt"]
            txt_carrito_flot_titulo.value = f"{articulos} art. ({unidades} u.) en Calculadora"
            txt_carrito_flot_sub.value = (
                f"Venta: {database.formatear_usd(res['subtotal_venta_usd'])} • "
                f"Mult.: {database.formatear_bs(res['subtotal_mult_bs'])} • "
                f"BCV: {database.formatear_usd(res['subtotal_bcv_usd'])}"
            )
        else:
            barra_carrito_flotante.visible = False

        if actualizar_ui:
            page.update()

    def agregar_al_carrito_desde_tarjeta(producto_id: Optional[int]):
        """Añade 1 unidad del producto al carrito desde su tarjeta en la lista principal."""
        if not producto_id:
            return
        p = database.obtener_producto_por_id(producto_id)
        if not p:
            return
        disp = int(p.get("cantidad") or 0)
        if disp <= 0:
            notificar("Este artículo está agotado y no puede añadirse al carrito.", es_error=True)
            return
        calc = database.calcular_precios_producto(p, estado["tasa_bcv"], estado["tasa_reposicion"])
        if not calc["tiene_precio"]:
            notificar("Asigna primero un precio de venta a este artículo antes de sumarlo.", es_error=True)
            return
        en_carr = int(estado["carrito"].get(producto_id, 0))
        if en_carr >= disp:
            notificar(f"Ya alcanzaste el máximo en stock ({disp} u.) para {p['sku']}.", es_error=True)
            return
        estado["carrito"][producto_id] = en_carr + 1
        actualizar_indicadores_carrito(actualizar_ui=False)
        renderizar_pagina_actual(actualizar_ui=True)

    # =========================================================================
    # LISTA DE PRODUCTOS (STOCK ARRIBA A-Z / AGOTADOS AL FINAL A-Z)
    # =========================================================================
    def on_lista_scroll(e: ft.OnScrollEvent):
        pixels = getattr(e, "pixels", 0.0) or 0.0
        ahora = time.monotonic()
        if pixels > 45 and not estado["modo_compacto"]:
            if ahora - estado["ultimo_cambio_compacto"] >= 0.35:
                aplicar_modo_compacto(True)
        elif pixels <= 5 and estado["modo_compacto"] and not estado["filtro_texto"].strip():
            if ahora - estado["ultimo_cambio_compacto"] >= 0.45:
                aplicar_modo_compacto(False)

    lista_cards_container = ft.ListView(
        controls=[],
        spacing=8,
        padding=ft.Padding.only(bottom=12),
        scroll_interval=50,
        on_scroll=on_lista_scroll,
        expand=True,
    )

    def ajustar_stock_rapido_slot(slot: Dict[str, Any], delta: int):
        """Actualiza el stock en SQLite y caché RAM; si cambia de grupo (0 <-> >0), reordena A-Z."""
        p = slot.get("datos")
        producto_id = slot.get("producto_id")
        if not p or producto_id is None:
            return

        cant_actual = p["cantidad"]
        nueva_cantidad = max(0, cant_actual + delta)
        if nueva_cantidad == cant_actual:
            return

        database.actualizar_solo_cantidad(producto_id, nueva_cantidad)
        p["cantidad"] = nueva_cantidad
        actualizar_kpis()

        cambio_grupo = (cant_actual == 0 and nueva_cantidad > 0) or (cant_actual > 0 and nueva_cantidad == 0)
        if cambio_grupo:
            recargar_datos_y_renderizar()
            return

        slot["txt_stock"].value = f"{nueva_cantidad} en stock"
        slot["txt_cant_rapida"].value = str(nueva_cantidad)
        page.update()

    def confirmar_eliminar_producto(producto_id: int):
        """Diálogo de confirmación antes de eliminar un artículo."""
        p = database.obtener_producto_por_id(producto_id)
        if not p:
            return
        p_col = pal()

        def cancelar(ev):
            page.pop_dialog()
            page.update()

        def ejecutar_eliminacion(ev):
            database.eliminar_producto(producto_id)
            page.pop_dialog()
            actualizar_kpis()
            recargar_datos_y_renderizar()
            notificar(f"Artículo '{p['sku']}' eliminado correctamente.")

        dlg = ft.AlertDialog(
            title=ft.Row(
                [ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color="#DC2626"), ft.Text("Confirmar Eliminación", size=15, weight=ft.FontWeight.BOLD)],
                spacing=8,
            ),
            content=ft.Container(
                content=ft.Text(
                    f"¿Deseas eliminar permanentemente este artículo del inventario?\n\n{p['sku']} - {p['nombre']}",
                    size=13,
                    color=p_col["subtext"],
                ),
                width=obtener_ancho_modal(),
            ),
            actions=[
                ft.TextButton(content="Cancelar", tooltip="Cancelar y conservar el artículo", on_click=cancelar),
                ft.FilledButton(
                    content="Eliminar",
                    icon=ft.Icons.DELETE_FOREVER_ROUNDED,
                    bgcolor="#DC2626",
                    color=ft.Colors.WHITE,
                    tooltip="Confirmar y eliminar permanentemente de SQLite",
                    on_click=ejecutar_eliminacion,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.show_dialog(dlg)

    def crear_slot_tarjeta(indice: int) -> Dict[str, Any]:
        """Pre-construye una tarjeta moderna con banda superior petróleo, imagen lateral y distribución limpia."""
        slot: Dict[str, Any] = {"indice": indice, "producto_id": None, "datos": None}

        icono_seccion = ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, size=15, color="#0F766E")
        txt_seccion = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color="#0F766E")
        banner_seccion = ft.Container(
            content=ft.Row(
                controls=[icono_seccion, txt_seccion],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor="#CCFBF1",
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            visible=False,
        )

        # Banda superior moderna al estilo catálogo profesional: [SKU - NOMBRE] + [STOCK]
        txt_sku = ft.Text("", size=11, weight=ft.FontWeight.BOLD, color="#99F6E4")
        badge_sku = ft.Container(
            content=txt_sku,
            bgcolor="#134E4A",
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=7, vertical=2),
            tooltip="Código SKU identificador del artículo",
        )
        txt_nombre = ft.Text(
            "",
            size=13,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.WHITE,
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        txt_stock = ft.Text("", size=10, weight=ft.FontWeight.BOLD, color="#065F46")
        badge_stock = ft.Container(
            content=txt_stock,
            bgcolor="#A7F3D0",
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            tooltip="Disponibilidad actual en inventario",
        )

        header_card = ft.Container(
            content=ft.Row(
                controls=[
                    badge_sku,
                    txt_nombre,
                    badge_stock,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor="#0F766E",
            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
            border_radius=ft.BorderRadius.only(top_left=13, top_right=13),
        )

        # Recuadro de Imagen del Producto (izquierda) con soporte de Foto real o Ícono + Zoom/Subida
        img_prod = ft.Image(
            src="logo_rem.png",
            width=84,
            height=84,
            fit=ft.BoxFit.COVER,
            border_radius=10,
            visible=False,
        )
        icono_placeholder_img = ft.Icon(ft.Icons.INVENTORY_2_OUTLINED, size=34, color="#0D9488")
        lbl_placeholder_img = ft.Text("+ Foto", size=10, weight=ft.FontWeight.W_600, color="#64748B")
        placeholder_prod = ft.Column(
            controls=[icono_placeholder_img, lbl_placeholder_img],
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=2,
            visible=True,
        )
        box_imagen_prod = ft.Container(
            content=ft.Stack(
                controls=[placeholder_prod, img_prod],
                alignment=ft.Alignment.CENTER,
            ),
            width=86,
            height=86,
            bgcolor="#F1F5F9",
            border=ft.Border.all(1, "#CBD5E1"),
            border_radius=11,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            ink=True,
            tooltip="Toca para ver la imagen en grande o subir/cambiar la foto del producto",
            on_click=lambda e, s=slot: abrir_visor_imagen_producto(s["producto_id"]),
        )

        txt_desc = ft.Text("", size=11, color="#334155", weight=ft.FontWeight.W_500, expand=True)
        txt_ubic = ft.Text("", size=10, weight=ft.FontWeight.W_600, color="#6D28D9")
        badge_ubic = ft.Container(
            content=txt_ubic,
            bgcolor="#F3E8FF",
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=7, vertical=2),
            tooltip="Ubicación física o responsable asignado",
            visible=False,
        )

        # Bloques de Precios distribuidos limpiamente a la derecha de la imagen
        lbl_precio_venta = ft.Text("VENTA ($)", size=9, color="#64748B", weight=ft.FontWeight.BOLD)
        txt_precio_venta = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color="#0F172A")
        txt_costo = ft.Text("", size=9, color="#64748B")
        col_base = ft.Container(
            content=ft.Column(controls=[lbl_precio_venta, txt_precio_venta, txt_costo], spacing=1),
            bgcolor="#F8FAFC",
            border=ft.Border.all(1, "#E2E8F0"),
            border_radius=9,
            padding=ft.Padding.symmetric(horizontal=8, vertical=5),
            expand=True,
            tooltip="Precio base de venta en divisas ($) y costo unitario",
        )

        lbl_mult_titulo = ft.Text("MULTIPL.", size=9, color="#B45309", weight=ft.FontWeight.BOLD)
        txt_mult_bs = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color="#B45309")
        lbl_mult_sub = ft.Text("Reposición Bs.", size=9, color="#64748B")
        box_mult = ft.Container(
            content=ft.Column(controls=[lbl_mult_titulo, txt_mult_bs, lbl_mult_sub], spacing=1),
            bgcolor="#FFFBEB",
            border=ft.Border.all(1, "#FBBF24"),
            border_radius=9,
            padding=ft.Padding.symmetric(horizontal=8, vertical=5),
            expand=True,
            tooltip="Monto en Bolívares calculado con el multiplicador global",
        )

        lbl_bcv_titulo = ft.Text("AJUSTADO BCV ($)", size=9, color="#047857", weight=ft.FontWeight.BOLD)
        txt_bcv_usd = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color="#047857")
        box_bcv = ft.Container(
            content=ft.Row(
                controls=[lbl_bcv_titulo, txt_bcv_usd],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor="#ECFDF5",
            border=ft.Border.all(1, "#34D399"),
            border_radius=9,
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            tooltip="Precio ajustado en dólares referido a tasa BCV",
        )

        divider = ft.Divider(height=1, color="#E2E8F0")

        # Barra inferior de acciones bien distribuida: Stock a la izquierda + Botones claros a la derecha
        lbl_stock_titulo = ft.Text("CANT:", size=10, color="#64748B", weight=ft.FontWeight.BOLD)
        txt_cant_rapida = ft.Text("0", size=13, weight=ft.FontWeight.BOLD, color="#0F172A")
        btn_menos = ft.IconButton(
            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
            icon_color="#64748B",
            icon_size=20,
            width=30,
            height=30,
            padding=0,
            tooltip="Restar 1 unidad al stock actual",
            on_click=lambda e, s=slot: ajustar_stock_rapido_slot(s, -1),
        )
        btn_mas = ft.IconButton(
            icon=ft.Icons.ADD_CIRCLE_OUTLINE,
            icon_color="#0D9488",
            icon_size=20,
            width=30,
            height=30,
            padding=0,
            tooltip="Sumar 1 unidad al stock actual",
            on_click=lambda e, s=slot: ajustar_stock_rapido_slot(s, 1),
        )

        btn_foto_card = ft.IconButton(
            icon=ft.Icons.ADD_A_PHOTO_OUTLINED,
            icon_color="#0D9488",
            icon_size=18,
            width=32,
            height=32,
            padding=0,
            tooltip="Ver o cambiar la imagen de este producto",
            on_click=lambda e, s=slot: abrir_visor_imagen_producto(s["producto_id"]),
        )
        btn_carrito_card = ft.FilledTonalButton(
            content="+ Carrito",
            icon=ft.Icons.ADD_SHOPPING_CART_ROUNDED,
            height=30,
            style=ft.ButtonStyle(
                padding=ft.Padding.symmetric(horizontal=9, vertical=0),
                text_style=ft.TextStyle(size=11, weight=ft.FontWeight.BOLD),
            ),
            tooltip="Añadir 1 unidad a la Calculadora de productos",
            on_click=lambda e, s=slot: agregar_al_carrito_desde_tarjeta(s["producto_id"]),
        )
        btn_editar = ft.IconButton(
            icon=ft.Icons.EDIT_OUTLINED,
            icon_color="#0284C7",
            icon_size=19,
            width=32,
            height=32,
            padding=0,
            tooltip="Editar datos, precios o imagen del artículo",
            on_click=lambda e, s=slot: abrir_modal_detalle(s["producto_id"]) if s["producto_id"] else None,
        )
        btn_eliminar = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
            icon_color="#E11D48",
            icon_size=19,
            width=32,
            height=32,
            padding=0,
            tooltip="Eliminar permanentemente este artículo",
            on_click=lambda e, s=slot: confirmar_eliminar_producto(s["producto_id"]) if s["producto_id"] else None,
        )

        cuerpo_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            box_imagen_prod,
                            ft.Column(
                                controls=[
                                    ft.Row(
                                        controls=[txt_desc, badge_ubic],
                                        spacing=6,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    ),
                                    ft.Row(controls=[col_base, box_mult], spacing=6),
                                    box_bcv,
                                ],
                                spacing=5,
                                expand=True,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    divider,
                    ft.Row(
                        controls=[
                            ft.Row(
                                controls=[lbl_stock_titulo, btn_menos, txt_cant_rapida, btn_mas],
                                spacing=2,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.Row(
                                controls=[btn_carrito_card, btn_foto_card, btn_editar, btn_eliminar],
                                spacing=3,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                    ),
                ],
                spacing=7,
            ),
            padding=ft.Padding.symmetric(horizontal=11, vertical=9),
        )

        tarjeta = ft.Container(
            content=ft.Column(
                controls=[header_card, cuerpo_card],
                spacing=0,
            ),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, "#D8E2EE"),
            border_radius=14,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
        )

        def on_hover_card(e, card_ctrl=tarjeta):
            is_h = (e.data is True or str(e.data).lower() == "true")
            p_col = pal()
            card_ctrl.border = ft.Border.all(
                1.5 if is_h else 1, p_col["accent"] if is_h else p_col["border"]
            )
            page.update()

        tarjeta.on_hover = on_hover_card

        contenedor_raiz = ft.Column(
            controls=[banner_seccion, tarjeta],
            spacing=6,
            visible=False,
        )

        slot.update(
            {
                "contenedor_raiz": contenedor_raiz,
                "tarjeta": tarjeta,
                "header_card": header_card,
                "banner_seccion": banner_seccion,
                "icono_seccion": icono_seccion,
                "txt_seccion": txt_seccion,
                "badge_sku": badge_sku,
                "txt_sku": txt_sku,
                "badge_stock": badge_stock,
                "txt_stock": txt_stock,
                "badge_ubic": badge_ubic,
                "txt_ubic": txt_ubic,
                "box_imagen_prod": box_imagen_prod,
                "img_prod": img_prod,
                "placeholder_prod": placeholder_prod,
                "icono_placeholder_img": icono_placeholder_img,
                "lbl_placeholder_img": lbl_placeholder_img,
                "btn_foto_card": btn_foto_card,
                "btn_carrito_card": btn_carrito_card,
                "btn_editar": btn_editar,
                "txt_nombre": txt_nombre,
                "txt_desc": txt_desc,
                "divider": divider,
                "col_base": col_base,
                "lbl_precio_venta": lbl_precio_venta,
                "txt_precio_venta": txt_precio_venta,
                "txt_costo": txt_costo,
                "box_mult": box_mult,
                "lbl_mult_titulo": lbl_mult_titulo,
                "txt_mult_bs": txt_mult_bs,
                "lbl_mult_sub": lbl_mult_sub,
                "box_bcv": box_bcv,
                "lbl_bcv_titulo": lbl_bcv_titulo,
                "txt_bcv_usd": txt_bcv_usd,
                "lbl_stock_titulo": lbl_stock_titulo,
                "txt_cant_rapida": txt_cant_rapida,
                "btn_menos": btn_menos,
                "btn_mas": btn_mas,
            }
        )
        return slot

    def poblar_slot_tarjeta(slot: Dict[str, Any], p: Dict[str, Any], p_col: Dict[str, str], t_bcv: float, t_repo: float):
        """Actualiza in-place las propiedades de la tarjeta moderna y su imagen sin recrear widgets."""
        cant = p["cantidad"]
        es_disponible = cant > 0
        precios = database.calcular_precios_producto(p, t_bcv, t_repo)
        costo_str = database.formatear_usd(p["costo_usd"]) if p.get("costo_usd") else "-"
        desc_corta = p.get("descripcion_corta") or database.obtener_descripcion_caracteristicas(p)

        slot["producto_id"] = p["id"]
        slot["datos"] = p

        slot["header_card"].bgcolor = p_col["card_hdr_stock"] if es_disponible else p_col["card_hdr_zero"]
        slot["txt_sku"].value = p["sku"]
        slot["txt_sku"].color = "#CCFBF1" if es_disponible else "#E2E8F0"
        slot["badge_sku"].bgcolor = "#115E59" if es_disponible else "#334155"

        slot["txt_nombre"].value = p["nombre"]
        slot["txt_nombre"].color = ft.Colors.WHITE

        slot["txt_stock"].value = f"{cant} DISP." if es_disponible else "AGOTADO"
        slot["txt_stock"].color = "#065F46" if es_disponible else "#9F1239"
        slot["badge_stock"].bgcolor = "#A7F3D0" if es_disponible else "#FECDD3"

        # Imagen del producto o ícono inteligente de categoría
        src_img = database.obtener_src_imagen_producto(p.get("imagen_ruta"))
        slot["box_imagen_prod"].bgcolor = p_col["img_bg"]
        slot["box_imagen_prod"].border = ft.Border.all(1, p_col["accent"] if src_img is not None else p_col["border"])
        if src_img is not None:
            slot["img_prod"].src = src_img
            slot["img_prod"].visible = True
            slot["placeholder_prod"].visible = False
            slot["btn_foto_card"].icon = ft.Icons.PHOTO_ROUNDED
            slot["btn_foto_card"].icon_color = p_col["accent"]
        else:
            slot["img_prod"].visible = False
            slot["placeholder_prod"].visible = True
            slot["icono_placeholder_img"].icon = obtener_icono_categoria_producto(p["nombre"])
            slot["icono_placeholder_img"].color = p_col["accent"]
            slot["lbl_placeholder_img"].color = p_col["muted"]
            slot["btn_foto_card"].icon = ft.Icons.ADD_A_PHOTO_OUTLINED
            slot["btn_foto_card"].icon_color = p_col["muted"]

        ubic = p.get("ubicacion_nota")
        if ubic:
            slot["badge_ubic"].visible = True
            slot["badge_ubic"].bgcolor = p_col["ubic_bg"]
            slot["txt_ubic"].value = f"📍 {ubic}"
            slot["txt_ubic"].color = p_col["ubic_txt"]
        else:
            slot["badge_ubic"].visible = False

        en_carr = int(estado["carrito"].get(p["id"], 0))
        puede_comprar = es_disponible and precios["tiene_precio"]
        slot["btn_carrito_card"].visible = puede_comprar
        if puede_comprar:
            slot["btn_carrito_card"].content = f"Carrito ({en_carr})" if en_carr > 0 else "+ Carrito"
            slot["btn_carrito_card"].icon = (
                ft.Icons.SHOPPING_CART_ROUNDED if en_carr > 0 else ft.Icons.ADD_SHOPPING_CART_ROUNDED
            )

        slot["btn_editar"].icon_color = "#0284C7" if not estado["modo_oscuro"] else "#38BDF8"
        slot["txt_desc"].value = f"📋 {desc_corta}"
        slot["txt_desc"].color = p_col["subtext"]
        slot["divider"].color = p_col["border"]

        slot["col_base"].bgcolor = p_col["card_sec"]
        slot["col_base"].border = ft.Border.all(1, p_col["border"])
        slot["lbl_precio_venta"].color = p_col["muted"]
        slot["txt_precio_venta"].value = precios["precio_base_str"]
        slot["txt_precio_venta"].color = p_col["text"]
        slot["txt_costo"].value = f"Costo: {costo_str}"
        slot["txt_costo"].color = p_col["muted"]

        color_mult = p_col["mult_box_txt"] if precios["tiene_precio"] else p_col["muted"]
        slot["lbl_mult_titulo"].value = f"MULTIPL. (× {t_repo:,.0f})"
        slot["lbl_mult_titulo"].color = color_mult
        slot["txt_mult_bs"].value = precios["monto_bs_reposicion_str"]
        slot["txt_mult_bs"].color = color_mult
        slot["lbl_mult_sub"].color = p_col["muted"]
        slot["box_mult"].bgcolor = p_col["mult_box_bg"] if precios["tiene_precio"] else p_col["card_sec"]
        slot["box_mult"].border = ft.Border.all(1, p_col["mult_box_border"] if precios["tiene_precio"] else p_col["border"])

        color_bcv = p_col["bcv_box_txt"] if precios["tiene_precio"] else p_col["muted"]
        slot["lbl_bcv_titulo"].color = color_bcv
        slot["txt_bcv_usd"].value = precios["precio_venta_bcv_usd_str"]
        slot["txt_bcv_usd"].color = color_bcv
        slot["box_bcv"].bgcolor = p_col["bcv_box_bg"] if precios["tiene_precio"] else p_col["card_sec"]
        slot["box_bcv"].border = ft.Border.all(1, p_col["bcv_box_border"] if precios["tiene_precio"] else p_col["border"])

        slot["lbl_stock_titulo"].color = p_col["muted"]
        slot["txt_cant_rapida"].value = str(cant)
        slot["txt_cant_rapida"].color = p_col["text"]
        slot["btn_menos"].icon_color = p_col["muted"]
        slot["btn_mas"].icon_color = p_col["accent"]

        slot["tarjeta"].bgcolor = p_col["card"]
        slot["tarjeta"].border = ft.Border.all(1, p_col["border"])

    empty_state_icon = ft.Icon(ft.Icons.SEARCH_OFF_ROUNDED, size=44, color="#64748B")
    empty_state_text = ft.Text("No se encontraron artículos con ese criterio", size=14, color="#64748B")
    empty_state_container = ft.Container(
        content=ft.Column(
            controls=[empty_state_icon, empty_state_text],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        padding=36,
        alignment=ft.Alignment.CENTER,
        visible=False,
    )

    for idx_slot in range(ITEMS_POR_PAGINA):
        slot_obj = crear_slot_tarjeta(idx_slot)
        pool_tarjetas.append(slot_obj)

    lista_cards_container.controls = [empty_state_container] + [s["contenedor_raiz"] for s in pool_tarjetas]

    def renderizar_pagina_actual(actualizar_ui: bool = True):
        """Actualiza los slots pre-construidos del pool sin limpiar ni recrear controles."""
        actualizar_indicadores_carrito(actualizar_ui=False)
        p_col = pal()
        t_bcv = estado["tasa_bcv"]
        t_repo = estado["tasa_reposicion"]
        prods = estado["productos_filtrados"]
        total = len(prods)
        total_pags = max(1, math.ceil(total / ITEMS_POR_PAGINA))
        estado["total_paginas"] = total_pags
        if estado["pagina_actual"] > total_pags:
            estado["pagina_actual"] = total_pags

        pag = estado["pagina_actual"]
        inicio = (pag - 1) * ITEMS_POR_PAGINA
        fin = inicio + ITEMS_POR_PAGINA
        lote = prods[inicio:fin]

        if not lote:
            empty_state_container.visible = True
            empty_state_icon.color = p_col["muted"]
            empty_state_text.color = p_col["muted"]
            for slot in pool_tarjetas:
                slot["contenedor_raiz"].visible = False
                slot["producto_id"] = None
                slot["datos"] = None
        else:
            empty_state_container.visible = False
            mostro_header_stock = False
            mostro_header_agotados = False
            for i, slot in enumerate(pool_tarjetas):
                if i >= len(lote):
                    slot["contenedor_raiz"].visible = False
                    slot["producto_id"] = None
                    slot["datos"] = None
                    continue

                p = lote[i]
                cant = p["cantidad"]
                es_disponible = cant > 0

                if es_disponible and not mostro_header_stock:
                    slot["banner_seccion"].visible = True
                    slot["banner_seccion"].bgcolor = p_col["sec_stock_bg"]
                    slot["icono_seccion"].icon = ft.Icons.CHECK_CIRCLE_ROUNDED
                    slot["icono_seccion"].color = p_col["sec_stock_txt"]
                    slot["txt_seccion"].value = "DISPONIBLES EN STOCK (Orden A-Z)"
                    slot["txt_seccion"].color = p_col["sec_stock_txt"]
                    mostro_header_stock = True
                elif not es_disponible and not mostro_header_agotados:
                    slot["banner_seccion"].visible = True
                    slot["banner_seccion"].bgcolor = p_col["sec_zero_bg"]
                    slot["icono_seccion"].icon = ft.Icons.CANCEL_OUTLINED
                    slot["icono_seccion"].color = p_col["sec_zero_txt"]
                    slot["txt_seccion"].value = "SIN STOCK / AGOTADOS (Orden A-Z)"
                    slot["txt_seccion"].color = p_col["sec_zero_txt"]
                    mostro_header_agotados = True
                else:
                    slot["banner_seccion"].visible = False

                poblar_slot_tarjeta(slot, p, p_col, t_bcv, t_repo)
                slot["contenedor_raiz"].visible = True

        lbl_contador_resultados.value = f"{total} art."
        lbl_contador_resultados.color = p_col["subtext"]
        lbl_pagina_info.value = f"Página {pag} de {total_pags} ({inicio + 1 if total else 0}-{min(fin, total)} de {total})"
        lbl_pagina_info.color = p_col["text"]
        btn_pag_ant.disabled = (pag <= 1)
        btn_pag_sig.disabled = (pag >= total_pags)
        barra_paginacion.visible = (total > ITEMS_POR_PAGINA)
        if actualizar_ui:
            page.update()

    def recargar_datos_y_renderizar(actualizar_ui: bool = True):
        """Consulta SQLite (Stock primero A-Z, Agotados al final A-Z) y actualiza la vista."""
        solo_stock = (estado["categoria_filtro"] == "stock") or estado["solo_stock"]
        solo_agotados = (estado["categoria_filtro"] == "agotados")

        estado["productos_filtrados"] = database.obtener_productos(
            filtro=estado["filtro_texto"],
            solo_stock=solo_stock,
            solo_agotados=solo_agotados,
        )
        renderizar_pagina_actual(actualizar_ui=actualizar_ui)

    # =========================================================================
    # MODAL 1: CARGA DE UN NUEVO ARTÍCULO
    # =========================================================================
    def abrir_modal_nuevo_producto(e=None):
        p_col = pal()
        sku_sugerido = database.obtener_siguiente_sku()

        in_sku = ft.TextField(label="SKU / Código", value=sku_sugerido, border_radius=8, content_padding=10, expand=True)
        in_cantidad = ft.TextField(label="Stock Inicial", value="0", keyboard_type=ft.KeyboardType.NUMBER, border_radius=8, content_padding=10, expand=True)
        in_nombre = ft.TextField(label="Nombre del Artículo *", border_radius=8, content_padding=10, autofocus=True, expand=True)
        in_desc_corta = ft.TextField(label="Descripción / Características (Opcional)", hint_text="Se genera automática si se deja vacío", border_radius=8, content_padding=10, expand=True)
        in_precio_usd = ft.TextField(label="Precio Venta ($)", hint_text="10.00", keyboard_type=ft.KeyboardType.NUMBER, border_radius=8, content_padding=10, expand=True)
        in_costo = ft.TextField(label="Costo Base ($)", hint_text="4.50", keyboard_type=ft.KeyboardType.NUMBER, border_radius=8, content_padding=10, expand=True)
        in_ubicacion = ft.TextField(label="Ubicación / Nota", hint_text="Depósito, BRIAN...", border_radius=8, content_padding=10, expand=True)

        estado_img_nuevo = {"ruta": None}
        box_prev_nuevo = ft.Container(
            content=ft.Icon(ft.Icons.IMAGE_OUTLINED, color=p_col["accent"], size=26),
            width=54,
            height=54,
            bgcolor=p_col["img_bg"],
            border=ft.Border.all(1, p_col["border"]),
            border_radius=10,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        lbl_estado_img_nuevo = ft.Text("Sin foto seleccionada", size=11, color=p_col["muted"])
        btn_quitar_img_nuevo = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
            icon_color="#DC2626",
            icon_size=18,
            visible=False,
            tooltip="Quitar foto seleccionada",
        )

        def actualizar_prev_img_nuevo(ruta_sel: Optional[str]):
            estado_img_nuevo["ruta"] = ruta_sel
            src_n = database.obtener_src_imagen_producto(ruta_sel)
            btn_quitar_img_nuevo.visible = bool(ruta_sel)
            if src_n is not None:
                box_prev_nuevo.content = ft.Image(src=src_n, width=54, height=54, fit=ft.BoxFit.COVER, border_radius=9)
                lbl_estado_img_nuevo.value = "Foto lista para guardar"
                lbl_estado_img_nuevo.color = "#0D9488"
            else:
                box_prev_nuevo.content = ft.Icon(ft.Icons.IMAGE_OUTLINED, color=p_col["accent"], size=26)
                lbl_estado_img_nuevo.value = "Sin foto seleccionada"
                lbl_estado_img_nuevo.color = p_col["muted"]
            page.update()

        btn_quitar_img_nuevo.on_click = lambda ev: actualizar_prev_img_nuevo(None)

        fila_selector_img_nuevo = ft.Container(
            content=ft.Row(
                controls=[
                    box_prev_nuevo,
                    ft.Column(
                        controls=[
                            ft.Text("Imagen del Producto", size=12, weight=ft.FontWeight.BOLD, color=p_col["text"]),
                            lbl_estado_img_nuevo,
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.FilledTonalButton(
                        content="Elegir Foto",
                        icon=ft.Icons.ADD_A_PHOTO_OUTLINED,
                        height=32,
                        style=compact_btn_style,
                        on_click=lambda ev: lanzar_selector_imagen(in_sku.value or sku_sugerido, actualizar_prev_img_nuevo),
                    ),
                    btn_quitar_img_nuevo,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p_col["card_sec"],
            border=ft.Border.all(1, p_col["border"]),
            border_radius=10,
            padding=8,
        )

        txt_preview_calc = ft.Text("Vista previa: Sin precio", size=12, color=p_col["accent"], weight=ft.FontWeight.W_600)

        def parse_float(val):
            if not val or not val.strip():
                return None
            try:
                return float(val.strip().replace(",", "."))
            except ValueError:
                return None

        def actualizar_preview_nuevo(ev=None):
            precio_val = parse_float(in_precio_usd.value)
            sim_prod = {
                "precio_detal_usd": precio_val,
                "precio_descuento_usd": precio_val,
            }
            c = database.calcular_precios_producto(sim_prod, estado["tasa_bcv"], estado["tasa_reposicion"])
            if c["tiene_precio"]:
                txt_preview_calc.value = (
                    f"Precio Venta: {c['precio_base_str']} | "
                    f"Mult. ({estado['tasa_reposicion']:,.0f}): {c['monto_bs_reposicion_str']}\n"
                    f"Ajustado BCV: {c['precio_venta_bcv_usd_str']}"
                )
            else:
                txt_preview_calc.value = "Vista previa: Sin precio"
            if ev is not None:
                page.update()

        in_precio_usd.on_change = actualizar_preview_nuevo

        def cerrar_dialogo(ev):
            page.pop_dialog()
            page.update()

        def guardar_nuevo_articulo(ev):
            nombre = (in_nombre.value or "").strip()
            sku = (in_sku.value or "").strip()

            if not nombre:
                notificar("El nombre del artículo es obligatorio", es_error=True)
                return
            if not sku:
                notificar("El SKU es obligatorio", es_error=True)
                return

            try:
                cantidad = max(0, int((in_cantidad.value or "").strip() or "0"))
            except ValueError:
                notificar("La cantidad debe ser un número entero", es_error=True)
                return

            precio_venta = parse_float(in_precio_usd.value)
            exito = database.agregar_producto(
                sku=sku,
                nombre=nombre,
                cantidad=cantidad,
                precio_detal=precio_venta,
                precio_descuento=precio_venta,
                costo=parse_float(in_costo.value),
                ubicacion=(in_ubicacion.value or "").strip() or None,
                descripcion=(in_desc_corta.value or "").strip() or None,
                imagen_ruta=estado_img_nuevo["ruta"],
            )

            if exito:
                page.pop_dialog()
                actualizar_kpis()
                recargar_datos_y_renderizar()
                ir_al_inicio_lista()
                notificar(f"Producto '{nombre}' registrado con éxito.")
            else:
                notificar(f"Error: Ya existe un producto activo con el SKU '{sku}'", es_error=True)

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row([ft.Icon(ft.Icons.ADD_BOX_ROUNDED, color="#059669"), ft.Text("Nuevo Artículo", size=16, weight=ft.FontWeight.BOLD)], spacing=8),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p_col["muted"], tooltip="Cerrar ventana de nuevo artículo", on_click=cerrar_dialogo),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        fila_selector_img_nuevo,
                        ft.Row([in_sku, in_cantidad], spacing=8),
                        ft.Row([in_nombre], spacing=8),
                        ft.Row([in_desc_corta], spacing=8),
                        ft.Row([in_precio_usd, in_costo], spacing=8),
                        ft.Container(
                            content=txt_preview_calc,
                            bgcolor=p_col["repo_box_bg"],
                            border=ft.Border.all(1, p_col["repo_box_border"]),
                            border_radius=8,
                            padding=8,
                        ),
                        ft.Row([in_ubicacion], spacing=8),
                        ft.Divider(height=12, color=p_col["border"]),
                        ft.FilledButton(
                            content="Guardar Artículo",
                            icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                            bgcolor="#059669",
                            color=ft.Colors.WHITE,
                            height=44,
                            tooltip="Registrar el nuevo artículo en el inventario",
                            on_click=guardar_nuevo_articulo,
                        ),
                        ft.TextButton(content="Cancelar", tooltip="Descartar y cerrar", on_click=cerrar_dialogo),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL 2: EDICIÓN Y DETALLES COMPLETOS (SIN DESAJUSTE DE TECLADO)
    # =========================================================================
    def abrir_modal_detalle(producto_id: int):
        p = database.obtener_producto_por_id(producto_id)
        if not p:
            return
        p_col = pal()

        precio_inicial = (
            p["precio_descuento_usd"]
            if (p.get("precio_descuento_usd") is not None and float(p["precio_descuento_usd"]) > 0)
            else p.get("precio_detal_usd")
        )

        ed_sku = ft.TextField(label="SKU / Código", value=p["sku"], border_radius=8, content_padding=10, expand=True)
        ed_cantidad = ft.TextField(label="Stock Actual", value=str(p["cantidad"]), keyboard_type=ft.KeyboardType.NUMBER, border_radius=8, content_padding=10, expand=True)
        ed_nombre = ft.TextField(label="Nombre del Producto", value=p["nombre"], border_radius=8, content_padding=10, expand=True)
        ed_desc_corta = ft.TextField(
            label="Descripción / Características",
            value=p.get("descripcion") or "",
            hint_text=p.get("descripcion_corta") or "Se genera automática si se deja vacío",
            border_radius=8,
            content_padding=10,
            expand=True,
        )
        ed_precio_usd = ft.TextField(
            label="Precio Venta ($)",
            value=str(precio_inicial) if precio_inicial is not None else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            border_radius=8,
            content_padding=10,
            expand=True,
        )
        ed_costo = ft.TextField(label="Costo Base ($)", value=str(p["costo_usd"]) if p["costo_usd"] is not None else "", keyboard_type=ft.KeyboardType.NUMBER, border_radius=8, content_padding=10, expand=True)
        ed_ubicacion = ft.TextField(label="Ubicación / Nota", value=p["ubicacion_nota"] or "", border_radius=8, content_padding=10, expand=True)

        estado_img_ed = {"ruta": p.get("imagen_ruta")}
        box_prev_ed = ft.Container(
            width=54,
            height=54,
            bgcolor=p_col["img_bg"],
            border=ft.Border.all(1, p_col["border"]),
            border_radius=10,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        lbl_estado_img_ed = ft.Text("", size=11)
        btn_quitar_img_ed = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
            icon_color="#DC2626",
            icon_size=18,
            tooltip="Quitar foto del producto",
        )

        def refrescar_prev_ed():
            src_e = database.obtener_src_imagen_producto(estado_img_ed["ruta"])
            btn_quitar_img_ed.visible = bool(estado_img_ed["ruta"])
            if src_e is not None:
                box_prev_ed.content = ft.Image(src=src_e, width=54, height=54, fit=ft.BoxFit.COVER, border_radius=9)
                lbl_estado_img_ed.value = "Con foto asignada"
                lbl_estado_img_ed.color = "#0D9488"
            else:
                box_prev_ed.content = ft.Icon(obtener_icono_categoria_producto(p["nombre"]), color=p_col["accent"], size=26)
                lbl_estado_img_ed.value = "Sin foto personalizada"
                lbl_estado_img_ed.color = p_col["muted"]

        def actualizar_prev_img_ed(nueva_r: Optional[str]):
            estado_img_ed["ruta"] = nueva_r
            refrescar_prev_ed()
            page.update()

        btn_quitar_img_ed.on_click = lambda ev: actualizar_prev_img_ed(None)
        refrescar_prev_ed()

        fila_selector_img_ed = ft.Container(
            content=ft.Row(
                controls=[
                    box_prev_ed,
                    ft.Column(
                        controls=[
                            ft.Text("Imagen del Producto", size=12, weight=ft.FontWeight.BOLD, color=p_col["text"]),
                            lbl_estado_img_ed,
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.FilledTonalButton(
                        content="Cambiar Foto",
                        icon=ft.Icons.ADD_A_PHOTO_OUTLINED,
                        height=32,
                        style=compact_btn_style,
                        on_click=lambda ev: lanzar_selector_imagen(ed_sku.value or p["sku"], actualizar_prev_img_ed),
                    ),
                    btn_quitar_img_ed,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p_col["card_sec"],
            border=ft.Border.all(1, p_col["border"]),
            border_radius=10,
            padding=8,
        )

        lbl_info_arbitraje = ft.Text("", size=12, color=p_col["accent"], weight=ft.FontWeight.W_600)

        def parse_float(val):
            if not val or not val.strip():
                return None
            try:
                return float(val.strip().replace(",", "."))
            except ValueError:
                return None

        def actualizar_preview_edicion(ev=None):
            precio_val = parse_float(ed_precio_usd.value)
            sim_prod = {
                "precio_detal_usd": precio_val,
                "precio_descuento_usd": precio_val,
            }
            c = database.calcular_precios_producto(sim_prod, estado["tasa_bcv"], estado["tasa_reposicion"])
            if c["tiene_precio"]:
                lbl_info_arbitraje.value = (
                    f"Precio Venta: {c['precio_base_str']} | "
                    f"Mult. ({estado['tasa_reposicion']:,.0f}): {c['monto_bs_reposicion_str']}\n"
                    f"Ajustado BCV: {c['precio_venta_bcv_usd_str']}"
                )
            else:
                lbl_info_arbitraje.value = "Sin precio configurado"
            if ev is not None:
                page.update()

        actualizar_preview_edicion()
        ed_precio_usd.on_change = actualizar_preview_edicion

        def cerrar_dialogo(ev):
            page.pop_dialog()
            page.update()

        def guardar_cambios(ev):
            if not (ed_nombre.value or "").strip():
                notificar("El nombre del producto no puede estar vacío", es_error=True)
                return

            try:
                nueva_cant = max(0, int((ed_cantidad.value or "").strip() or "0"))
            except ValueError:
                notificar("La cantidad debe ser un número entero", es_error=True)
                return

            precio_venta = parse_float(ed_precio_usd.value)
            exito = database.actualizar_producto(
                producto_id=producto_id,
                sku=(ed_sku.value or "").strip(),
                nombre=(ed_nombre.value or "").strip(),
                cantidad=nueva_cant,
                precio_detal=precio_venta,
                precio_descuento=precio_venta,
                costo=parse_float(ed_costo.value),
                ubicacion=(ed_ubicacion.value or "").strip() or None,
                descripcion=(ed_desc_corta.value or "").strip() or None,
                imagen_ruta=estado_img_ed["ruta"],
            )

            if exito:
                page.pop_dialog()
                actualizar_kpis()
                recargar_datos_y_renderizar()
                notificar(f"Artículo {(ed_sku.value or '').strip()} actualizado.")
            else:
                notificar("Error al guardar: verifique que el SKU no esté duplicado.", es_error=True)

        def eliminar_desde_modal(ev):
            page.pop_dialog()
            confirmar_eliminar_producto(producto_id)

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row([ft.Icon(ft.Icons.EDIT_NOTE_ROUNDED, color="#0284C7"), ft.Text(f"Editar: {p['sku']}", size=16, weight=ft.FontWeight.BOLD)], spacing=8),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p_col["muted"], tooltip="Cerrar ventana de edición", on_click=cerrar_dialogo),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        fila_selector_img_ed,
                        ft.Row([ed_sku, ed_cantidad], spacing=8),
                        ft.Row([ed_nombre], spacing=8),
                        ft.Row([ed_desc_corta], spacing=8),
                        ft.Row([ed_precio_usd, ed_costo], spacing=8),
                        ft.Container(
                            content=lbl_info_arbitraje,
                            bgcolor=p_col["repo_box_bg"],
                            border=ft.Border.all(1, p_col["repo_box_border"]),
                            border_radius=8,
                            padding=8,
                        ),
                        ft.Row([ed_ubicacion], spacing=8),
                        ft.Divider(height=12, color=p_col["border"]),
                        ft.FilledButton(
                            content="Guardar Cambios",
                            icon=ft.Icons.SAVE_ROUNDED,
                            bgcolor="#0284C7",
                            color=ft.Colors.WHITE,
                            height=44,
                            tooltip="Guardar las modificaciones de este artículo",
                            on_click=guardar_cambios,
                        ),
                        ft.Row(
                            controls=[
                                ft.TextButton(
                                    content="Eliminar Artículo",
                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                    icon_color="#DC2626",
                                    tooltip="Eliminar este artículo del inventario",
                                    on_click=eliminar_desde_modal,
                                ),
                                ft.TextButton(content="Cancelar", tooltip="Cerrar sin guardar cambios", on_click=cerrar_dialogo),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL: VER / DESCARGAR PLANTILLA DE IMPORTACIÓN
    # =========================================================================
    def abrir_modal_plantilla(campo_texto_destino=None):
        p_col = pal()
        texto_plantilla = database.obtener_texto_plantilla_csv()

        def descargar_plantilla(ev):
            try:
                ruta_descarga = database.generar_archivo_plantilla_csv()
                notificar(f"Plantilla guardada en: {ruta_descarga}")
                try:
                    if sys.platform.startswith("win"):
                        os.startfile(os.path.dirname(ruta_descarga))
                    else:
                        webbrowser.open(f"file://{os.path.dirname(ruta_descarga)}")
                except Exception:
                    pass
            except Exception as ex:
                notificar(f"Error al descargar plantilla: {ex}", es_error=True)

        def copiar_al_editor(ev):
            if campo_texto_destino:
                campo_texto_destino.value = texto_plantilla
                page.update()
                page.pop_dialog()
                notificar("Plantilla cargada en el editor de importación.")

        txt_codigo = ft.TextField(
            value=texto_plantilla,
            multiline=True,
            read_only=True,
            min_lines=7,
            max_lines=10,
            text_size=11,
            border_radius=8,
        )

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row([ft.Icon(ft.Icons.DESCRIPTION_ROUNDED, color="#0284C7"), ft.Text("Plantilla de Importación", size=15, weight=ft.FontWeight.BOLD)], spacing=8),
                    ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=p_col["muted"], tooltip="Cerrar vista de plantilla", on_click=lambda x: page.pop_dialog()),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "Columnas admitidas (comas o punto y coma):\n"
                            "sku, nombre, cantidad, precio_detal_usd, precio_descuento_usd, costo_usd, ubicacion_nota",
                            size=12,
                            color=p_col["subtext"],
                        ),
                        txt_codigo,
                        ft.Row(
                            controls=[
                                ft.FilledTonalButton(
                                    content="Descargar CSV",
                                    icon=ft.Icons.DOWNLOAD_ROUNDED,
                                    tooltip="Guardar archivo plantilla_inventario.csv en la carpeta de exportaciones",
                                    on_click=descargar_plantilla,
                                ),
                                ft.FilledButton(
                                    content="Cargar en Editor",
                                    icon=ft.Icons.INPUT_ROUNDED,
                                    bgcolor="#0284C7",
                                    color=ft.Colors.WHITE,
                                    tooltip="Copiar plantilla de ejemplo al campo de texto de importación",
                                    on_click=copiar_al_editor,
                                    visible=(campo_texto_destino is not None),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                        ),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL: IMPORTACIÓN DE ARTÍCULOS (ASYNC FILEPICKER FLET 1.1.2 + PEGAR)
    # =========================================================================
    def abrir_modal_importar(e=None):
        p_col = pal()
        txt_import_input = ft.TextField(
            label="Pegar filas CSV / Tabla aquí",
            hint_text="INV-301,DISCO SSD 1TB,3,65.00,60.00,45.00,BRIAN",
            multiline=True,
            min_lines=5,
            max_lines=8,
            text_size=12,
            border_radius=8,
        )

        def ejecutar_importacion_texto(ev):
            raw = (txt_import_input.value or "").strip()
            if not raw:
                notificar("Pega el texto CSV o selecciona un archivo primero", es_error=True)
                return

            res = database.importar_productos_desde_csv(raw)
            if res.get("exito"):
                page.pop_dialog()
                actualizar_kpis()
                recargar_datos_y_renderizar()
                notificar(f"Importación completada: {res['nuevos']} nuevos, {res['actualizados']} actualizados.")
            else:
                notificar(f"Error al importar: {res.get('mensaje', 'Verifique el formato')}", es_error=True)

        async def seleccionar_archivo_click(ev):
            try:
                archivos = await file_picker.pick_files(
                    dialog_title="Seleccionar archivo de inventario (CSV / SVG / TXT)",
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=["csv", "svg", "txt", "tsv"],
                    with_data=True,
                )
                if not archivos:
                    return
                archivo_sel = archivos[0]
                contenido_o_ruta = None
                if getattr(archivo_sel, "path", None) and os.path.isfile(archivo_sel.path):
                    contenido_o_ruta = archivo_sel.path
                elif getattr(archivo_sel, "bytes", None):
                    for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
                        try:
                            contenido_o_ruta = archivo_sel.bytes.decode(enc)
                            break
                        except Exception:
                            continue

                if not contenido_o_ruta:
                    notificar("No se pudo leer el contenido del archivo seleccionado", es_error=True)
                    return

                res = database.importar_productos_desde_csv(contenido_o_ruta)
                if res.get("exito"):
                    page.pop_dialog()
                    actualizar_kpis()
                    recargar_datos_y_renderizar()
                    notificar(f"Importados desde {archivo_sel.name}: {res['nuevos']} nuevos, {res['actualizados']} actualizados.")
                else:
                    notificar(f"Error: {res.get('mensaje', 'Error al procesar archivo')}", es_error=True)
            except Exception as ex:
                notificar(f"Error al seleccionar archivo: {ex}", es_error=True)

        def descargar_plantilla_directa(ev):
            try:
                ruta = database.generar_archivo_plantilla_csv()
                notificar(f"Plantilla guardada: {ruta}")
                try:
                    if sys.platform.startswith("win"):
                        os.startfile(os.path.dirname(ruta))
                except Exception:
                    pass
            except Exception as ex:
                notificar(f"Error: {ex}", es_error=True)

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row([ft.Icon(ft.Icons.FILE_UPLOAD_ROUNDED, color="#0284C7"), ft.Text("Importar Artículos", size=16, weight=ft.FontWeight.BOLD)], spacing=8),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p_col["muted"], tooltip="Cerrar ventana de importación", on_click=lambda x: page.pop_dialog()),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.OutlinedButton(
                                    content="Ver Plantilla",
                                    icon=ft.Icons.VISIBILITY_OUTLINED,
                                    tooltip="Visualizar la estructura y ejemplo de plantilla CSV",
                                    on_click=lambda x: abrir_modal_plantilla(txt_import_input),
                                ),
                                ft.OutlinedButton(
                                    content="Descargar CSV",
                                    icon=ft.Icons.DOWNLOAD_ROUNDED,
                                    tooltip="Descargar plantilla base .csv en tu dispositivo",
                                    on_click=descargar_plantilla_directa,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                        ),
                        ft.Divider(height=10, color=p_col["border"]),
                        ft.FilledTonalButton(
                            content="Seleccionar Archivo (.csv, .svg, .txt)",
                            icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                            height=42,
                            tooltip="Explorar archivos del dispositivo para cargar productos masivamente",
                            on_click=seleccionar_archivo_click,
                        ),
                        ft.Text("O pegar contenido directamente:", size=11, color=p_col["muted"], weight=ft.FontWeight.W_500),
                        txt_import_input,
                        ft.Divider(height=10, color=p_col["border"]),
                        ft.FilledButton(
                            content="Procesar Importación",
                            icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                            bgcolor="#059669",
                            color=ft.Colors.WHITE,
                            height=44,
                            tooltip="Importar y actualizar artículos en la base de datos SQLite",
                            on_click=ejecutar_importacion_texto,
                        ),
                        ft.TextButton(content="Cancelar", tooltip="Cerrar sin importar", on_click=lambda x: page.pop_dialog()),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL 3: EXPORTACIÓN PARA IMPRESIÓN (PDF, HTML Y RESUMEN MÓVIL)
    # =========================================================================
    def abrir_modal_exportacion(e=None):
        p_col = pal()
        prods_a_exportar = estado["productos_filtrados"] if estado["productos_filtrados"] else database.obtener_productos()
        t_bcv = estado["tasa_bcv"]
        t_repo = estado["tasa_reposicion"]

        def generar_y_abrir_pdf(ev):
            pdf_path = export_service.exportar_inventario_pdf(
                productos=prods_a_exportar,
                tasa_bcv=t_bcv,
                tasa_reposicion=t_repo,
                filtro_aplicado=estado["filtro_texto"],
            )
            page.pop_dialog()
            notificar(f"PDF guardado en: {pdf_path}")
            try:
                if sys.platform.startswith("win"):
                    os.startfile(pdf_path)
                else:
                    webbrowser.open(f"file://{pdf_path}")
            except Exception:
                pass

        def generar_y_abrir_html(ev):
            html_path = export_service.exportar_inventario_html(
                productos=prods_a_exportar,
                tasa_bcv=t_bcv,
                tasa_reposicion=t_repo,
            )
            page.pop_dialog()
            notificar(f"Reporte imprimible guardado: {os.path.basename(html_path)}")
            try:
                webbrowser.open(f"file://{html_path}")
            except Exception:
                pass

        def ver_listado_texto_imprimible(ev):
            page.pop_dialog()
            texto_reporte = export_service.generar_resumen_texto(prods_a_exportar, t_bcv, t_repo)
            campo_texto = ft.TextField(
                value=texto_reporte,
                multiline=True,
                read_only=True,
                min_lines=10,
                max_lines=14,
                text_size=11,
                border_radius=8,
            )
            dlg_txt = ft.AlertDialog(
                title=ft.Text("Listado de Inventario para Copiar / Imprimir", size=15, weight=ft.FontWeight.BOLD),
                content=ft.Container(content=campo_texto, width=obtener_ancho_modal()),
                actions=[ft.TextButton(content="Cerrar", tooltip="Cerrar vista de texto", on_click=lambda x: page.pop_dialog())],
            )
            page.show_dialog(dlg_txt)

        dlg = ft.AlertDialog(
            title=ft.Row(
                [ft.Icon(ft.Icons.PRINT_ROUNDED, color="#0284C7"), ft.Text("Exportar / Imprimir Inventario", size=15, weight=ft.FontWeight.BOLD)],
                spacing=8,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            f"Se exportarán {len(prods_a_exportar)} artículos\n"
                            f"BCV: {database.formatear_bs(t_bcv)} | Multiplicador: {database.formatear_bs(t_repo)}",
                            size=12,
                            color=p_col["subtext"],
                        ),
                        ft.Container(
                            content=ft.Row(
                                [
                                    ft.Icon(ft.Icons.PICTURE_AS_PDF_ROUNDED, color="#DC2626", size=26),
                                    ft.Column(
                                        [
                                            ft.Text("Generar Reporte PDF Profesional", weight=ft.FontWeight.BOLD, size=13),
                                            ft.Text("Formato carta horizontal con precios Base, Ajustado BCV y Bs.", size=11, color=p_col["muted"]),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                ],
                                spacing=10,
                            ),
                            bgcolor=p_col["card_sec"],
                            border=ft.Border.all(1, p_col["border"]),
                            border_radius=8,
                            padding=10,
                            tooltip="Exportar inventario listado a un archivo PDF listo para imprimir",
                            on_click=generar_y_abrir_pdf,
                            ink=True,
                        ),
                        ft.Container(
                            content=ft.Row(
                                [
                                    ft.Icon(ft.Icons.PRINT_ROUNDED, color="#0284C7", size=26),
                                    ft.Column(
                                        [
                                            ft.Text("Impresión Directa (HTML Navegador)", weight=ft.FontWeight.BOLD, size=13),
                                            ft.Text("Abre la vista de impresión del sistema.", size=11, color=p_col["muted"]),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                ],
                                spacing=10,
                            ),
                            bgcolor=p_col["card_sec"],
                            border=ft.Border.all(1, p_col["border"]),
                            border_radius=8,
                            padding=10,
                            tooltip="Abrir reporte HTML limpio en el navegador para impresión directa",
                            on_click=generar_y_abrir_html,
                            ink=True,
                        ),
                        ft.Container(
                            content=ft.Row(
                                [
                                    ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, color="#059669", size=26),
                                    ft.Column(
                                        [
                                            ft.Text("Ver / Copiar Listado en Pantalla (Móvil)", weight=ft.FontWeight.BOLD, size=13),
                                            ft.Text("Ideal en celulares para copiar o compartir por WhatsApp.", size=11, color=p_col["muted"]),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                ],
                                spacing=10,
                            ),
                            bgcolor=p_col["card_sec"],
                            border=ft.Border.all(1, p_col["border"]),
                            border_radius=8,
                            padding=10,
                            tooltip="Mostrar listado en pantalla para copiar o compartir en móvil",
                            on_click=ver_listado_texto_imprimible,
                            ink=True,
                        ),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal(),
            ),
            actions=[ft.TextButton(content="Cerrar", tooltip="Cerrar ventana de exportación", on_click=lambda ev: page.pop_dialog())],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL 4: ACERCA DE REM (INFORMACIÓN, AUTOR, COPYRIGHT Y VERSIÓN)
    # =========================================================================
    def abrir_modal_acerca_de(e=None):
        p_col = pal()

        def cerrar(ev):
            page.pop_dialog()
            page.update()

        def fila_dato(etiqueta: str, valor: str, icono):
            return ft.Row(
                controls=[
                    ft.Icon(icono, color=p_col["accent"], size=18),
                    ft.Column(
                        controls=[
                            ft.Text(etiqueta, size=10, color=p_col["muted"], weight=ft.FontWeight.W_600),
                            ft.Text(valor, size=12, color=p_col["text"], weight=ft.FontWeight.W_600),
                        ],
                        spacing=1,
                        expand=True,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )

        dlg = ft.AlertDialog(
            title=ft.Row(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, color="#0284C7"),
                            ft.Text("Acerca de REM", size=16, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_color=p_col["muted"],
                        tooltip="Cerrar ventana",
                        on_click=cerrar,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Column(
                            controls=[
                                ft.Container(
                                    content=ft.Image(
                                        src="logo_rem.png",
                                        width=78,
                                        height=78,
                                        border_radius=14,
                                        fit=ft.BoxFit.CONTAIN,
                                        error_content=ft.Icon(ft.Icons.INVENTORY_ROUNDED, color="#0284C7", size=48),
                                    ),
                                    border=ft.Border.all(1, p_col["border"]),
                                    border_radius=16,
                                    padding=6,
                                ),
                                ft.Text(APP_NOMBRE, size=20, weight=ft.FontWeight.BOLD, color=p_col["text"]),
                                ft.Text("Sistema Inteligente de Gestión de Inventario", size=12, color=p_col["subtext"]),
                                ft.Container(
                                    content=ft.Text(
                                        f"Versión 1.3 (Build {APP_VERSION})",
                                        size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color=p_col["sku_txt"],
                                    ),
                                    bgcolor=p_col["sku_bg"],
                                    border_radius=12,
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                                ),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=4,
                        ),
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    fila_dato("Aplicación", "REM - Inventario & Arbitraje Cambiario", ft.Icons.APPS_ROUNDED),
                                    fila_dato("Versión del Sistema", f"v{APP_VERSION} (Android APK & PC Desktop)", ft.Icons.NEW_RELEASES_OUTLINED),
                                    fila_dato("Autor / Propietario", APP_AUTOR, ft.Icons.PERSON_OUTLINE_ROUNDED),
                                    fila_dato("Correo de Contacto", APP_CONTACTO, ft.Icons.EMAIL_OUTLINED),
                                    fila_dato("Motor y Tecnología", "Python 3 • Flet Material 3 • SQLite3 Offline • DolarApi BCV", ft.Icons.MEMORY_ROUNDED),
                                ],
                                spacing=8,
                            ),
                            bgcolor=p_col["card_sec"],
                            border=ft.Border.all(1, p_col["border"]),
                            border_radius=10,
                            padding=10,
                        ),
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Row(
                                        [
                                            ft.Icon(ft.Icons.COPYRIGHT_ROUNDED, color=p_col["bcv_box_txt"], size=16),
                                            ft.Text("Derechos de Autor y Copyright", size=11, weight=ft.FontWeight.BOLD, color=p_col["bcv_box_txt"]),
                                        ],
                                        spacing=6,
                                    ),
                                    ft.Text(
                                        f"Copyright {APP_COPYRIGHT}",
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=p_col["text"],
                                    ),
                                    ft.Text(
                                        "El software, su base de datos, diseño e identidad visual R·E·M "
                                        "están protegidos por derechos de autor para uso exclusivo autorizado.",
                                        size=11,
                                        color=p_col["muted"],
                                    ),
                                ],
                                spacing=4,
                            ),
                            bgcolor=p_col["bcv_box_bg"],
                            border=ft.Border.all(1, p_col["bcv_box_border"]),
                            border_radius=10,
                            padding=10,
                        ),
                        ft.FilledButton(
                            content="Cerrar",
                            icon=ft.Icons.CHECK_ROUNDED,
                            bgcolor="#0284C7",
                            color=ft.Colors.WHITE,
                            height=42,
                            tooltip="Cerrar pestaña Acerca de",
                            on_click=cerrar,
                        ),
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                width=obtener_ancho_modal(),
                padding=ft.Padding.only(top=4, bottom=6),
            ),
            actions=[],
        )
        page.show_dialog(dlg)

    # =========================================================================
    # MODAL 5: RESULTADO DE LA COMPRA (TICKET + FACTURA FISCAL +16% + IMPRIMIR)
    # =========================================================================
    def abrir_modal_resultado_compra(compra_inicial: Dict[str, Any], mostrar_fiscal_inicial: bool = False):
        p_col = pal()
        estado_vista = {
            "compra": compra_inicial,
            "ver_fiscal": bool(mostrar_fiscal_inicial and compra_inicial.get("es_fiscal")),
        }

        contenedor_dinamico = ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def cerrar_res(ev=None):
            page.pop_dialog()
            page.update()

        def ir_a_nueva_compra(ev=None):
            page.pop_dialog()
            page.update()
            abrir_modal_calculadora_productos(tab_inicial="carrito")

        def crear_o_registrar_fiscal(ev=None):
            comp = estado_vista["compra"]
            res_f = database.registrar_factura_fiscal_compra(comp["id"])
            if not res_f.get("exito") or not res_f.get("compra"):
                notificar(res_f.get("mensaje") or "No se pudo registrar la factura fiscal.", es_error=True)
                return
            estado_vista["compra"] = res_f["compra"]
            estado_vista["ver_fiscal"] = True
            reconstruir_vista_resultado()
            page.update()
            notificar(f"Factura Fiscal {estado_vista['compra']['nro_factura_fiscal']} creada (+16% por producto) y guardada en historial.")

        def cambiar_modo_vista(fiscal_activo: bool):
            estado_vista["ver_fiscal"] = fiscal_activo
            reconstruir_vista_resultado()
            page.update()

        def exportar_pdf_actual(ev=None):
            comp = estado_vista["compra"]
            es_f = estado_vista["ver_fiscal"]
            ruta = export_service.exportar_compra_pdf(comp, modo_fiscal=es_f)
            notificar(f"PDF guardado en: {os.path.basename(ruta)}")
            try:
                if sys.platform.startswith("win"):
                    os.startfile(ruta)
                else:
                    webbrowser.open(f"file://{ruta}")
            except Exception:
                pass

        def imprimir_html_actual(ev=None):
            comp = estado_vista["compra"]
            es_f = estado_vista["ver_fiscal"]
            ruta = export_service.exportar_compra_html(comp, modo_fiscal=es_f)
            notificar(f"Vista de impresión lista: {os.path.basename(ruta)}")
            try:
                webbrowser.open(f"file://{ruta}")
            except Exception:
                pass

        def copiar_texto_actual(ev=None):
            comp = estado_vista["compra"]
            es_f = estado_vista["ver_fiscal"]
            texto = export_service.generar_texto_compra(comp, modo_fiscal=es_f)
            copiar_texto_portapapeles(texto, "Factura Fiscal" if es_f else "Ticket de compra")

        def crear_caja_total(titulo: str, valor: str, bg: str, borde: str, color_txt: str):
            return ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(titulo, size=9, weight=ft.FontWeight.BOLD, color=color_txt),
                        ft.Text(valor, size=14, weight=ft.FontWeight.BOLD, color=color_txt),
                    ],
                    spacing=2,
                ),
                bgcolor=bg,
                border=ft.Border.all(1, borde),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                expand=True,
            )

        def reconstruir_vista_resultado():
            p_c = pal()
            comp = estado_vista["compra"]
            es_fisc_registrada = bool(comp.get("es_fiscal"))
            ver_fisc = bool(estado_vista["ver_fiscal"] and es_fisc_registrada)

            codigo_mostrar = (comp.get("nro_factura_fiscal") or comp.get("codigo_ticket")) if ver_fisc else comp.get("codigo_ticket")
            fecha_mostrar = (comp.get("fecha_fiscal") or comp.get("fecha_hora")) if ver_fisc else comp.get("fecha_hora")

            # 1. Banner superior amigable de confirmación
            banner_top = ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(
                            ft.Icons.RECEIPT_LONG_ROUNDED if ver_fisc else ft.Icons.CHECK_CIRCLE_ROUNDED,
                            color=p_c["fisc_txt"] if ver_fisc else p_c["cart_txt"],
                            size=26,
                        ),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    f"FACTURA FISCAL (+16% POR PRODUCTO) • {codigo_mostrar}"
                                    if ver_fisc
                                    else f"TICKET DE COMPRA • {codigo_mostrar}",
                                    size=13,
                                    weight=ft.FontWeight.BOLD,
                                    color=p_c["fisc_txt"] if ver_fisc else p_c["cart_txt"],
                                ),
                                ft.Text(
                                    f"Fecha: {fecha_mostrar} • {comp.get('total_articulos', 0)} art. ({comp.get('total_unidades', 0)} u. descontadas de stock)",
                                    size=11,
                                    color=p_c["subtext"],
                                ),
                                ft.Text(
                                    f"BCV: {database.formatear_bs(comp.get('tasa_bcv'))} | Multipl.: {database.formatear_bs(comp.get('tasa_reposicion'))}",
                                    size=10,
                                    color=p_c["muted"],
                                ),
                            ],
                            spacing=1,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=p_c["fisc_bg"] if ver_fisc else p_c["cart_bg"],
                border=ft.Border.all(1.5, p_c["fisc_border"] if ver_fisc else p_c["cart_border"]),
                border_radius=12,
                padding=10,
            )

            # 2. Selector / Acción anidada de Factura Fiscal (+16% individual por producto)
            if es_fisc_registrada:
                bloque_fiscal = ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Text(
                                "Ticket Estándar",
                                size=11,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.WHITE if not ver_fisc else p_c["subtext"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            bgcolor="#0284C7" if not ver_fisc else p_c["card_sec"],
                            border=ft.Border.all(1, "#0284C7" if not ver_fisc else p_c["border"]),
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                            alignment=ft.Alignment.CENTER,
                            ink=True,
                            expand=True,
                            tooltip="Ver ticket de compra con precios originales sin IVA",
                            on_click=lambda e: cambiar_modo_vista(False),
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"Factura Fiscal (+16%) • {comp.get('nro_factura_fiscal')}",
                                size=11,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.WHITE if ver_fisc else p_c["fisc_txt"],
                                text_align=ft.TextAlign.CENTER,
                            ),
                            bgcolor="#6D28D9" if ver_fisc else p_c["fisc_bg"],
                            border=ft.Border.all(1, "#6D28D9" if ver_fisc else p_c["fisc_border"]),
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                            alignment=ft.Alignment.CENTER,
                            ink=True,
                            expand=True,
                            tooltip="Ver factura fiscal registrada con +16% añadido a cada producto",
                            on_click=lambda e: cambiar_modo_vista(True),
                        ),
                    ],
                    spacing=6,
                )
            else:
                bloque_fiscal = ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, color="#6D28D9", size=24),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        "Crear / Registrar en Factura Fiscal (+16% por producto)",
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color=p_c["fisc_txt"],
                                    ),
                                    ft.Text(
                                        f"Suma +16% a cada artículo y guarda en historial • "
                                        f"Total Venta +16%: {database.formatear_usd(comp['total_fiscal_venta_usd'])} | "
                                        f"BCV +16%: {database.formatear_usd(comp['total_fiscal_bcv_usd'])}",
                                        size=10,
                                        color=p_c["subtext"],
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                            ft.FilledButton(
                                content="Crear +16%",
                                icon=ft.Icons.ADD_TASK_ROUNDED,
                                bgcolor="#6D28D9",
                                color=ft.Colors.WHITE,
                                height=34,
                                style=compact_btn_style,
                                tooltip="Añadir 16% a cada producto y registrar como Factura Fiscal en el historial",
                                on_click=crear_o_registrar_fiscal,
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=p_c["fisc_bg"],
                    border=ft.Border.all(1, p_c["fisc_border"]),
                    border_radius=10,
                    padding=10,
                    ink=True,
                    on_click=crear_o_registrar_fiscal,
                )

            # 3. Desglose de productos comprados
            filas_items = []
            for it in comp.get("items") or []:
                cant = int(it["cantidad"])
                if ver_fisc:
                    detalle_linea = (
                        f"Base {database.formatear_usd(it['precio_venta_unit_usd'])} + 16% ({database.formatear_usd(it['iva_unit_venta_usd'])}) "
                        f"= Unit. Fiscal {database.formatear_usd(it['unit_fiscal_venta_usd'])}"
                    )
                    subtotales_linea = (
                        f"Venta +16%: {database.formatear_usd(it['subtotal_fiscal_venta_usd'])}  •  "
                        f"Multipl. +16%: {database.formatear_bs(it['subtotal_fiscal_mult_bs'])}  •  "
                        f"BCV +16%: {database.formatear_usd(it['subtotal_fiscal_bcv_usd'])}"
                    )
                else:
                    detalle_linea = f"Precio unitario: {database.formatear_usd(it['precio_venta_unit_usd'])}"
                    subtotales_linea = (
                        f"Venta: {database.formatear_usd(it['subtotal_venta_usd'])}  •  "
                        f"Multipl.: {database.formatear_bs(it['subtotal_mult_bs'])}  •  "
                        f"Ajust. BCV: {database.formatear_usd(it['subtotal_bcv_usd'])}"
                    )

                filas_items.append(
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.Container(
                                            content=ft.Text(f"{cant}x", size=11, weight=ft.FontWeight.BOLD, color=p_c["sku_txt"]),
                                            bgcolor=p_c["sku_bg"],
                                            border_radius=6,
                                            padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                                        ),
                                        ft.Text(f"[{it['sku']}] {it['nombre']}", size=12, weight=ft.FontWeight.BOLD, color=p_c["text"], expand=True),
                                    ],
                                    spacing=6,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(detalle_linea, size=11, color=p_c["fisc_txt"] if ver_fisc else p_c["muted"], weight=ft.FontWeight.W_600 if ver_fisc else ft.FontWeight.NORMAL),
                                ft.Text(subtotales_linea, size=11, weight=ft.FontWeight.W_600, color=p_c["subtext"]),
                            ],
                            spacing=2,
                        ),
                        bgcolor=p_c["card_sec"],
                        border=ft.Border.all(1, p_c["border"]),
                        border_radius=8,
                        padding=8,
                    )
                )

            lista_items_box = ft.Container(
                content=ft.Column(controls=filas_items, spacing=6, scroll=ft.ScrollMode.ADAPTIVE),
                height=180 if es_ancho_movil() else 210,
            )

            # 4. Bloque de los 3 Totales Generales
            if ver_fisc:
                resumen_iva = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(
                                f"Subtotal Base: Venta {database.formatear_usd(comp['subtotal_venta_usd'])} | "
                                f"Multipl. {database.formatear_bs(comp['subtotal_mult_bs'])} | "
                                f"BCV {database.formatear_usd(comp['subtotal_bcv_usd'])}",
                                size=11,
                                color=p_c["subtext"],
                            ),
                            ft.Text(
                                f"IVA (+16% sumado producto por producto): +{database.formatear_usd(comp['iva_venta_usd'])} | "
                                f"+{database.formatear_bs(comp['iva_mult_bs'])} | "
                                f"+{database.formatear_usd(comp['iva_bcv_usd'])}",
                                size=11,
                                weight=ft.FontWeight.BOLD,
                                color=p_c["fisc_txt"],
                            ),
                        ],
                        spacing=2,
                    ),
                    bgcolor=p_c["card_sec"],
                    border=ft.Border.all(1, p_c["border"]),
                    border_radius=8,
                    padding=8,
                )
                c_venta = crear_caja_total("TOTAL VENTA (+16%)", database.formatear_usd(comp["total_fiscal_venta_usd"]), p_c["fisc_bg"], p_c["fisc_border"], p_c["fisc_txt"])
                c_mult = crear_caja_total("TOTAL MULTIPLI. (+16%)", database.formatear_bs(comp["total_fiscal_mult_bs"]), p_c["mult_box_bg"], p_c["mult_box_border"], p_c["mult_box_txt"])
                c_bcv = crear_caja_total("TOTAL AJUST. BCV (+16%)", database.formatear_usd(comp["total_fiscal_bcv_usd"]), p_c["bcv_box_bg"], p_c["bcv_box_border"], p_c["bcv_box_txt"])
            else:
                resumen_iva = None
                c_venta = crear_caja_total("TOTAL PRECIO VENTA ($)", database.formatear_usd(comp["subtotal_venta_usd"]), p_c["repo_box_bg"], p_c["repo_box_border"], p_c["repo_box_txt"])
                c_mult = crear_caja_total("TOTAL MULTIPLI. (Bs)", database.formatear_bs(comp["subtotal_mult_bs"]), p_c["mult_box_bg"], p_c["mult_box_border"], p_c["mult_box_txt"])
                c_bcv = crear_caja_total("TOTAL AJUSTADO BCV ($)", database.formatear_usd(comp["subtotal_bcv_usd"]), p_c["bcv_box_bg"], p_c["bcv_box_border"], p_c["bcv_box_txt"])

            if es_ancho_movil():
                grid_totales = ft.Column(
                    controls=[
                        ft.Row(controls=[c_venta, c_bcv], spacing=6),
                        ft.Row(controls=[c_mult], spacing=6),
                    ],
                    spacing=6,
                )
            else:
                grid_totales = ft.Row(controls=[c_venta, c_mult, c_bcv], spacing=6)

            def abrir_en_formato_venezuela(ev=None):
                comp_actual = estado_vista["compra"]
                items_pre = [
                    {
                        "producto_id": it.get("producto_id"),
                        "cantidad": it.get("cantidad", 1),
                        "descripcion": it.get("nombre", ""),
                        "precio_base": float(it.get("precio_venta_unit_usd") or 0.0),
                    }
                    for it in (comp_actual.get("items") or [])
                ]
                page.pop_dialog()
                page.update()
                abrir_modal_factura_venezuela(
                    items_precargados=items_pre,
                    compra_origen_id=comp_actual.get("id"),
                )

            # 5. Botones de Impresión y Acciones
            fila_impresion = ft.Row(
                controls=[
                    ft.FilledButton(
                        content="Factura Venezuela",
                        icon=ft.Icons.RECEIPT_LONG_ROUNDED,
                        bgcolor="#4F46E5",
                        color=ft.Colors.WHITE,
                        height=38,
                        style=compact_btn_style,
                        tooltip="Abrir en formato estándar de Factura de Venezuela (con datos del cliente y tabla dinámica)",
                        on_click=abrir_en_formato_venezuela,
                    ),
                    ft.FilledButton(
                        content="PDF / Guardar",
                        icon=ft.Icons.PICTURE_AS_PDF_ROUNDED,
                        bgcolor="#DC2626",
                        color=ft.Colors.WHITE,
                        height=38,
                        style=compact_btn_style,
                        tooltip="Generar y abrir PDF listo para guardar o compartir",
                        on_click=exportar_pdf_actual,
                    ),
                    ft.FilledButton(
                        content="Imprimir",
                        icon=ft.Icons.PRINT_ROUNDED,
                        bgcolor="#0284C7",
                        color=ft.Colors.WHITE,
                        height=38,
                        style=compact_btn_style,
                        tooltip="Abrir vista HTML optimizada para impresora",
                        on_click=imprimir_html_actual,
                    ),
                    ft.FilledTonalButton(
                        content="Copiar Texto",
                        icon=ft.Icons.CONTENT_COPY_ROUNDED,
                        height=38,
                        style=compact_btn_style,
                        tooltip="Copiar comprobante en texto para enviar por WhatsApp o impresora móvil",
                        on_click=copiar_texto_actual,
                    ),
                ],
                spacing=6,
                run_spacing=6,
                wrap=True,
                alignment=ft.MainAxisAlignment.CENTER,
            )

            fila_pie = ft.Row(
                controls=[
                    ft.OutlinedButton(
                        content="Nueva Compra",
                        icon=ft.Icons.ADD_SHOPPING_CART_ROUNDED,
                        height=38,
                        tooltip="Volver a la Calculadora de productos para armar otro carrito",
                        on_click=ir_a_nueva_compra,
                    ),
                    ft.FilledTonalButton(
                        content="Cerrar",
                        icon=ft.Icons.CHECK_ROUNDED,
                        height=38,
                        tooltip="Cerrar comprobante",
                        on_click=cerrar_res,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            )

            controles_vista = [banner_top, bloque_fiscal, lista_items_box]
            if resumen_iva is not None:
                controles_vista.append(resumen_iva)
            controles_vista.extend([grid_totales, fila_impresion, fila_pie])
            contenedor_dinamico.controls = controles_vista

        reconstruir_vista_resultado()

        dlg_res = ft.AlertDialog(
            inset_padding=ft.Padding.symmetric(horizontal=10, vertical=14),
            title=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.RECEIPT_ROUNDED, color="#059669"),
                            ft.Text("Resultado de Compra", size=16, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_color=p_col["muted"],
                        tooltip="Cerrar comprobante",
                        on_click=cerrar_res,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[contenedor_dinamico],
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal_amplio(),
            ),
            actions=[],
        )
        page.show_dialog(dlg_res)

    # =========================================================================
    # MODAL 6: CALCULADORA DE PRODUCTOS (CARRITO DE COMPRAS + HISTORIAL)
    # =========================================================================
    def abrir_modal_calculadora_productos(e=None, tab_inicial: str = "carrito"):
        p_col = pal()
        depurar_carrito_contra_stock()

        estado_calc = {
            "tab": tab_inicial,
            "busqueda": "",
        }

        cuerpo_modal = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def cerrar_calc(ev=None):
            page.pop_dialog()
            actualizar_indicadores_carrito(actualizar_ui=False)
            renderizar_pagina_actual(actualizar_ui=True)

        input_buscar_calc = ft.TextField(
            hint_text="Buscar producto disponible en stock (nombre, SKU, marca)...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            border_radius=10,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            text_size=13,
            height=40,
            bgcolor=p_col["card"],
            border_color=p_col["border"],
            focused_border_color="#059669",
            expand=True,
        )

        def limpiar_busqueda_calc(ev=None):
            input_buscar_calc.value = ""
            estado_calc["busqueda"] = ""
            refrescar_vista_calculadora()
            page.update()

        input_buscar_calc.suffix = ft.IconButton(
            icon=ft.Icons.CLEAR_ROUNDED,
            icon_size=16,
            padding=0,
            tooltip="Limpiar búsqueda de productos",
            on_click=limpiar_busqueda_calc,
        )

        def on_cambio_busqueda_calc(ev):
            estado_calc["busqueda"] = input_buscar_calc.value or ""
            actualizar_lista_disponibles()
            page.update()

        input_buscar_calc.on_change = on_cambio_busqueda_calc

        col_disponibles = ft.Column(spacing=5, scroll=ft.ScrollMode.ADAPTIVE)
        col_carrito_items = ft.Column(spacing=5, scroll=ft.ScrollMode.ADAPTIVE)
        lbl_carrito_header = ft.Text("", size=12, weight=ft.FontWeight.BOLD, color=p_col["text"])

        txt_tot_venta = ft.Text("$0.00", size=15, weight=ft.FontWeight.BOLD, color=p_col["repo_box_txt"])
        txt_tot_mult = ft.Text("Bs. 0,00", size=14, weight=ft.FontWeight.BOLD, color=p_col["mult_box_txt"])
        txt_tot_bcv = ft.Text("$0.00", size=15, weight=ft.FontWeight.BOLD, color=p_col["bcv_box_txt"])

        def modificar_cantidad_item(pid: int, delta: int, stock_max: int):
            actual = int(estado["carrito"].get(pid, 0))
            nuevo = actual + delta
            if nuevo <= 0:
                estado["carrito"].pop(pid, None)
            elif nuevo > stock_max:
                notificar(f"Stock máximo disponible alcanzado ({stock_max} u.).", es_error=True)
                return
            else:
                estado["carrito"][pid] = nuevo
            actualizar_lista_disponibles()
            actualizar_seccion_carrito()
            actualizar_indicadores_carrito(actualizar_ui=False)
            page.update()

        def quitar_item_carrito(pid: int):
            estado["carrito"].pop(pid, None)
            actualizar_lista_disponibles()
            actualizar_seccion_carrito()
            actualizar_indicadores_carrito(actualizar_ui=False)
            page.update()

        def vaciar_todo_en_modal(ev=None):
            if not estado["carrito"]:
                return
            estado["carrito"].clear()
            actualizar_lista_disponibles()
            actualizar_seccion_carrito()
            actualizar_indicadores_carrito(actualizar_ui=False)
            page.update()

        def actualizar_lista_disponibles():
            p_c = pal()
            prods_stock = database.obtener_productos(
                filtro=estado_calc["busqueda"],
                solo_stock=True,
                solo_agotados=False,
            )
            t_bcv = estado["tasa_bcv"]
            t_repo = estado["tasa_reposicion"]

            controles_disp = []
            mostrados = 0
            for p in prods_stock:
                calc = database.calcular_precios_producto(p, t_bcv, t_repo)
                if not calc["tiene_precio"]:
                    continue
                pid = p["id"]
                disp = int(p["cantidad"])
                en_carr = int(estado["carrito"].get(pid, 0))

                if en_carr > 0:
                    accion_derecha = ft.Row(
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.REMOVE_CIRCLE_OUTLINE_ROUNDED,
                                icon_color="#DC2626",
                                icon_size=20,
                                width=28,
                                height=28,
                                padding=0,
                                tooltip="Quitar 1 unidad del carrito",
                                on_click=lambda ev, _id=pid, _m=disp: modificar_cantidad_item(_id, -1, _m),
                            ),
                            ft.Text(str(en_carr), size=12, weight=ft.FontWeight.BOLD, color="#059669"),
                            ft.IconButton(
                                icon=ft.Icons.ADD_CIRCLE_ROUNDED,
                                icon_color="#059669",
                                icon_size=20,
                                width=28,
                                height=28,
                                padding=0,
                                tooltip="Sumar 1 unidad al carrito",
                                on_click=lambda ev, _id=pid, _m=disp: modificar_cantidad_item(_id, 1, _m),
                            ),
                        ],
                        spacing=2,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )
                else:
                    accion_derecha = ft.FilledButton(
                        content="Añadir",
                        icon=ft.Icons.ADD_SHOPPING_CART_ROUNDED,
                        bgcolor="#059669",
                        color=ft.Colors.WHITE,
                        height=30,
                        style=compact_btn_style,
                        tooltip="Añadir este producto al carrito",
                        on_click=lambda ev, _id=pid, _m=disp: modificar_cantidad_item(_id, 1, _m),
                    )

                controles_disp.append(
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                construir_miniatura_producto(p, tamano=42),
                                ft.Column(
                                    controls=[
                                        ft.Row(
                                            controls=[
                                                ft.Text(p["sku"], size=10, weight=ft.FontWeight.BOLD, color=p_c["sku_txt"]),
                                                ft.Text(f"• Disp: {disp}", size=10, weight=ft.FontWeight.BOLD, color="#059669"),
                                            ],
                                            spacing=4,
                                        ),
                                        ft.Text(p["nombre"], size=12, weight=ft.FontWeight.W_600, color=p_c["text"]),
                                        ft.Text(
                                            f"Venta: {calc['precio_base_str']} • Mult.: {calc['monto_bs_reposicion_str']} • BCV: {calc['precio_venta_bcv_usd_str']}",
                                            size=10,
                                            color=p_c["muted"],
                                        ),
                                    ],
                                    spacing=1,
                                    expand=True,
                                ),
                                accion_derecha,
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=p_c["cart_bg"] if en_carr > 0 else p_c["card_sec"],
                        border=ft.Border.all(1, p_c["cart_border"] if en_carr > 0 else p_c["border"]),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    )
                )
                mostrados += 1
                if mostrados >= 25:
                    break

            if not controles_disp:
                controles_disp.append(
                    ft.Container(
                        content=ft.Text("No hay artículos en stock con ese criterio de búsqueda.", size=12, color=p_c["muted"]),
                        padding=14,
                        alignment=ft.Alignment.CENTER,
                    )
                )
            col_disponibles.controls = controles_disp

        btn_confirmar_compra = ft.FilledButton(
            content="Confirmar Compra y Descontar Stock",
            icon=ft.Icons.SHOPPING_BAG_ROUNDED,
            bgcolor="#059669",
            color=ft.Colors.WHITE,
            height=42,
            tooltip="Descontar productos automáticamente del inventario y generar Ticket / Factura Fiscal",
        )

        def actualizar_seccion_carrito():
            p_c = pal()
            res = database.calcular_resumen_carrito(
                estado["carrito"],
                estado["tasa_bcv"],
                estado["tasa_reposicion"],
            )
            lineas = res["lineas"]
            lbl_carrito_header.value = f"Carrito actual ({res['total_articulos']} art. • {res['total_unidades']} unidades)"

            filas_carr = []
            for l in lineas:
                pid = l["producto_id"]
                disp = l["stock_disponible"]
                cant = l["cantidad"]
                filas_carr.append(
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.Text(f"[{l['sku']}] {l['nombre']}", size=11, weight=ft.FontWeight.BOLD, color=p_c["text"], expand=True),
                                        ft.Row(
                                            controls=[
                                                ft.IconButton(
                                                    icon=ft.Icons.REMOVE_ROUNDED,
                                                    icon_size=16,
                                                    width=26,
                                                    height=26,
                                                    padding=0,
                                                    tooltip="Restar 1 unidad",
                                                    on_click=lambda ev, _id=pid, _m=disp: modificar_cantidad_item(_id, -1, _m),
                                                ),
                                                ft.Text(f"{cant}/{disp}", size=11, weight=ft.FontWeight.BOLD, color=p_c["accent"]),
                                                ft.IconButton(
                                                    icon=ft.Icons.ADD_ROUNDED,
                                                    icon_size=16,
                                                    width=26,
                                                    height=26,
                                                    padding=0,
                                                    tooltip="Sumar 1 unidad",
                                                    on_click=lambda ev, _id=pid, _m=disp: modificar_cantidad_item(_id, 1, _m),
                                                ),
                                                ft.IconButton(
                                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                                    icon_color="#DC2626",
                                                    icon_size=17,
                                                    width=26,
                                                    height=26,
                                                    padding=0,
                                                    tooltip="Quitar artículo del carrito",
                                                    on_click=lambda ev, _id=pid: quitar_item_carrito(_id),
                                                ),
                                            ],
                                            spacing=1,
                                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        ),
                                    ],
                                    spacing=4,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(
                                    f"Subt. Venta: {database.formatear_usd(l['subtotal_venta_usd'])}  |  "
                                    f"Multipl.: {database.formatear_bs(l['subtotal_mult_bs'])}  |  "
                                    f"Ajust. BCV: {database.formatear_usd(l['subtotal_bcv_usd'])}",
                                    size=10,
                                    weight=ft.FontWeight.W_600,
                                    color=p_c["subtext"],
                                ),
                            ],
                            spacing=2,
                        ),
                        bgcolor=p_c["card"],
                        border=ft.Border.all(1, p_c["border"]),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=5),
                    )
                )

            if not filas_carr:
                filas_carr.append(
                    ft.Container(
                        content=ft.Text(
                            "Tu carrito está vacío. Busca y pulsa «Añadir» en los productos de arriba.",
                            size=11,
                            color=p_c["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        padding=12,
                        alignment=ft.Alignment.CENTER,
                    )
                )

            col_carrito_items.controls = filas_carr
            txt_tot_venta.value = database.formatear_usd(res["subtotal_venta_usd"])
            txt_tot_mult.value = database.formatear_bs(res["subtotal_mult_bs"])
            txt_tot_bcv.value = database.formatear_usd(res["subtotal_bcv_usd"])
            btn_confirmar_compra.disabled = (len(lineas) == 0)

        def ejecutar_compra_carrito(ev=None):
            if not estado["carrito"]:
                notificar("Añade al menos un producto al carrito antes de confirmar.", es_error=True)
                return
            res_compra = database.registrar_compra_carrito(
                carrito_cantidades=estado["carrito"],
                tasa_bcv=estado["tasa_bcv"],
                tasa_reposicion=estado["tasa_reposicion"],
                registrar_fiscal=False,
            )
            if not res_compra.get("exito") or not res_compra.get("compra"):
                notificar(res_compra.get("mensaje") or "Error al procesar la compra.", es_error=True)
                return

            estado["carrito"].clear()
            actualizar_kpis()
            actualizar_indicadores_carrito(actualizar_ui=False)
            recargar_datos_y_renderizar(actualizar_ui=False)
            page.pop_dialog()
            page.update()
            notificar("Compra realizada: unidades descontadas automáticamente del inventario.")
            abrir_modal_resultado_compra(res_compra["compra"], mostrar_fiscal_inicial=False)

        btn_confirmar_compra.on_click = ejecutar_compra_carrito

        def abrir_compra_historial(compra_id: int):
            det = database.obtener_compra_detalle(compra_id)
            if not det:
                notificar("No se encontró el detalle de esa compra.", es_error=True)
                return
            page.pop_dialog()
            page.update()
            abrir_modal_resultado_compra(det, mostrar_fiscal_inicial=bool(det.get("es_fiscal")))

        def cambiar_tab_calc(nuevo_tab: str):
            estado_calc["tab"] = nuevo_tab
            refrescar_vista_calculadora()
            page.update()

        def refrescar_vista_calculadora():
            p_c = pal()
            es_tab_carrito = (estado_calc["tab"] == "carrito")
            historial = database.obtener_historial_compras(limite=60)

            selector_tabs = ft.Row(
                controls=[
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.SHOPPING_CART_ROUNDED, size=16, color=ft.Colors.WHITE if es_tab_carrito else p_c["subtext"]),
                                ft.Text("Carrito y Productos", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE if es_tab_carrito else p_c["subtext"]),
                            ],
                            spacing=6,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        bgcolor="#059669" if es_tab_carrito else p_c["card_sec"],
                        border=ft.Border.all(1, "#059669" if es_tab_carrito else p_c["border"]),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        expand=True,
                        ink=True,
                        on_click=lambda ev: cambiar_tab_calc("carrito"),
                    ),
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.HISTORY_ROUNDED, size=16, color=ft.Colors.WHITE if not es_tab_carrito else p_c["subtext"]),
                                ft.Text(f"Historial ({len(historial)})", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE if not es_tab_carrito else p_c["subtext"]),
                            ],
                            spacing=6,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        bgcolor="#0284C7" if not es_tab_carrito else p_c["card_sec"],
                        border=ft.Border.all(1, "#0284C7" if not es_tab_carrito else p_c["border"]),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        expand=True,
                        ink=True,
                        on_click=lambda ev: cambiar_tab_calc("historial"),
                    ),
                ],
                spacing=6,
            )

            if es_tab_carrito:
                actualizar_lista_disponibles()
                actualizar_seccion_carrito()

                caja_t_venta = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text("TOTAL PRECIO VENTA", size=9, weight=ft.FontWeight.BOLD, color=p_c["repo_box_txt"]),
                            txt_tot_venta,
                        ],
                        spacing=1,
                    ),
                    bgcolor=p_c["repo_box_bg"],
                    border=ft.Border.all(1, p_c["repo_box_border"]),
                    border_radius=10,
                    padding=8,
                    expand=True,
                )
                caja_t_mult = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(f"TOTAL MULTIPLI. (×{estado['tasa_reposicion']:,.0f})", size=9, weight=ft.FontWeight.BOLD, color=p_c["mult_box_txt"]),
                            txt_tot_mult,
                        ],
                        spacing=1,
                    ),
                    bgcolor=p_c["mult_box_bg"],
                    border=ft.Border.all(1, p_c["mult_box_border"]),
                    border_radius=10,
                    padding=8,
                    expand=True,
                )
                caja_t_bcv = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text("TOTAL AJUSTADO BCV", size=9, weight=ft.FontWeight.BOLD, color=p_c["bcv_box_txt"]),
                            txt_tot_bcv,
                        ],
                        spacing=1,
                    ),
                    bgcolor=p_c["bcv_box_bg"],
                    border=ft.Border.all(1, p_c["bcv_box_border"]),
                    border_radius=10,
                    padding=8,
                    expand=True,
                )

                if es_ancho_movil():
                    bloque_tres_totales = ft.Column(
                        controls=[
                            ft.Row(controls=[caja_t_venta, caja_t_bcv], spacing=6),
                            ft.Row(controls=[caja_t_mult], spacing=6),
                        ],
                        spacing=6,
                    )
                else:
                    bloque_tres_totales = ft.Row(controls=[caja_t_venta, caja_t_mult, caja_t_bcv], spacing=6)

                cuerpo_modal.controls = [
                    selector_tabs,
                    ft.Row(controls=[input_buscar_calc], spacing=4),
                    ft.Container(
                        content=col_disponibles,
                        height=155 if es_ancho_movil() else 180,
                        border=ft.Border.all(1, p_c["border"]),
                        border_radius=10,
                        padding=6,
                        bgcolor=p_c["card"],
                    ),
                    ft.Row(
                        controls=[
                            lbl_carrito_header,
                            ft.TextButton(
                                content="Vaciar",
                                icon=ft.Icons.REMOVE_SHOPPING_CART_OUTLINED,
                                icon_color="#DC2626",
                                tooltip="Vaciar todos los productos añadidos",
                                on_click=vaciar_todo_en_modal,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Container(
                        content=col_carrito_items,
                        height=130 if es_ancho_movil() else 150,
                        border=ft.Border.all(1, p_c["border"]),
                        border_radius=10,
                        padding=6,
                        bgcolor=p_c["card_sec"],
                    ),
                    bloque_tres_totales,
                    btn_confirmar_compra,
                ]
            else:
                filas_hist = []
                for h in historial:
                    es_f = bool(h.get("es_fiscal"))
                    cod = f"{h['codigo_ticket']} • {h['nro_factura_fiscal']} (+16%)" if es_f else h["codigo_ticket"]
                    v_usd = h["total_fiscal_venta_usd"] if es_f else h["subtotal_venta_usd"]
                    m_bs = h["total_fiscal_mult_bs"] if es_f else h["subtotal_mult_bs"]
                    b_usd = h["total_fiscal_bcv_usd"] if es_f else h["subtotal_bcv_usd"]

                    filas_hist.append(
                        ft.Container(
                            content=ft.Row(
                                controls=[
                                    ft.Icon(
                                        ft.Icons.RECEIPT_LONG_ROUNDED if es_f else ft.Icons.SHOPPING_BAG_OUTLINED,
                                        color="#6D28D9" if es_f else "#0284C7",
                                        size=22,
                                    ),
                                    ft.Column(
                                        controls=[
                                            ft.Text(cod, size=12, weight=ft.FontWeight.BOLD, color=p_c["fisc_txt"] if es_f else p_c["text"]),
                                            ft.Text(f"{h['fecha_hora']} • {h['total_articulos']} art. ({h['total_unidades']} u.)", size=10, color=p_c["muted"]),
                                            ft.Text(
                                                f"Venta: {database.formatear_usd(v_usd)} | Mult.: {database.formatear_bs(m_bs)} | BCV: {database.formatear_usd(b_usd)}",
                                                size=11,
                                                weight=ft.FontWeight.W_600,
                                                color=p_c["subtext"],
                                            ),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                                        icon_color=p_c["accent"],
                                        tooltip="Abrir ticket o factura fiscal para ver o imprimir",
                                        on_click=lambda ev, _cid=h["id"]: abrir_compra_historial(_cid),
                                    ),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            bgcolor=p_c["fisc_bg"] if es_f else p_c["card_sec"],
                            border=ft.Border.all(1, p_c["fisc_border"] if es_f else p_c["border"]),
                            border_radius=10,
                            padding=8,
                            ink=True,
                            on_click=lambda ev, _cid=h["id"]: abrir_compra_historial(_cid),
                        )
                    )

                if not filas_hist:
                    filas_hist.append(
                        ft.Container(
                            content=ft.Text("Aún no se han registrado compras en el historial.", size=12, color=p_c["muted"]),
                            padding=24,
                            alignment=ft.Alignment.CENTER,
                        )
                    )

                cuerpo_modal.controls = [
                    selector_tabs,
                    ft.Container(
                        content=ft.Column(controls=filas_hist, spacing=6, scroll=ft.ScrollMode.ADAPTIVE),
                        height=360 if es_ancho_movil() else 410,
                    ),
                ]

        refrescar_vista_calculadora()

        dlg_calc = ft.AlertDialog(
            inset_padding=ft.Padding.symmetric(horizontal=10, vertical=12),
            title=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.SHOPPING_CART_CHECKOUT_ROUNDED, color="#059669"),
                            ft.Text("Calculadora de Productos", size=16, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_color=p_col["muted"],
                        tooltip="Cerrar Calculadora de productos",
                        on_click=cerrar_calc,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[cuerpo_modal],
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal_amplio(),
            ),
            actions=[],
        )
        page.show_dialog(dlg_calc)

    # =========================================================================
    # MODAL 7: FACTURACIÓN FORMATO ESTÁNDAR DE VENEZUELA (CELDAS DINÁMICAS)
    # =========================================================================
    def abrir_vista_factura_emitida(factura: Dict[str, Any]):
        """Muestra la vista previa moderna de una Factura Venezolana guardada con opciones de PDF e Impresión."""
        p_c = pal()
        moneda = (factura.get("moneda") or "USD").upper()
        fmt = lambda m: database.formatear_moneda_factura(m, moneda)
        aplica_iva = bool(factura.get("aplica_iva"))
        es_mov = es_ancho_movil()

        def cerrar_prev(ev=None):
            page.pop_dialog()
            page.update()

        def abrir_pdf_fac(ev=None):
            ruta = export_service.exportar_factura_vzla_pdf(factura)
            pdf_bytes = export_service.generar_factura_vzla_pdf_bytes(factura)
            guardar_pdf_nativo(f"Factura_{factura.get('nro_factura', 'REM')}.pdf", pdf_bytes, ruta)

        def imprimir_html_fac(ev=None):
            ruta = export_service.exportar_factura_vzla_html(factura)
            notificar(f"Factura lista para imprimir: {os.path.basename(ruta)}")
            try:
                webbrowser.open(f"file://{ruta}")
            except Exception:
                pass

        def copiar_fac(ev=None):
            txt = export_service.generar_texto_factura_vzla(factura)
            copiar_texto_portapapeles(txt, f"Factura {factura.get('nro_factura')}")

        def nueva_fac_blanco(ev=None):
            page.pop_dialog()
            page.update()
            abrir_modal_factura_venezuela()

        filas_vista = []
        for idx_i, it in enumerate(factura.get("items") or []):
            filas_vista.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                content=ft.Text(str(it.get("cantidad", 1)), size=12, weight=ft.FontWeight.BOLD, color="#4F46E5", text_align=ft.TextAlign.CENTER),
                                width=46 if es_mov else 64,
                            ),
                            ft.Text(str(it.get("descripcion", "")), size=12, weight=ft.FontWeight.W_600, color=p_c["text"], expand=True),
                            ft.Container(
                                content=ft.Text(fmt(it.get("precio_base", 0.0)), size=12, color=p_c["subtext"], text_align=ft.TextAlign.RIGHT),
                                width=76 if es_mov else 100,
                            ),
                            ft.Container(
                                content=ft.Text(fmt(it.get("precio_total", 0.0)), size=12, weight=ft.FontWeight.BOLD, color=p_c["text"], text_align=ft.TextAlign.RIGHT),
                                width=82 if es_mov else 108,
                            ),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=p_c["card_sec"] if idx_i % 2 == 1 else p_c["card"],
                    padding=ft.Padding.symmetric(horizontal=8, vertical=7),
                    border=ft.Border.only(bottom=ft.BorderSide(1, p_c["border"])),
                )
            )

        filas_cierre = []
        if aplica_iva:
            filas_cierre.append(
                ft.Row(
                    controls=[
                        ft.Container(expand=True),
                        ft.Text("Subtotal (Base Imponible):", size=11, weight=ft.FontWeight.W_600, color=p_c["muted"]),
                        ft.Container(
                            content=ft.Text(fmt(factura.get("subtotal", 0.0)), size=12, weight=ft.FontWeight.BOLD, color=p_c["text"], text_align=ft.TextAlign.RIGHT),
                            width=92 if es_mov else 115,
                        ),
                    ],
                    spacing=8,
                )
            )
            filas_cierre.append(
                ft.Row(
                    controls=[
                        ft.Container(expand=True),
                        ft.Text("IVA (16%):", size=11, weight=ft.FontWeight.BOLD, color="#4F46E5"),
                        ft.Container(
                            content=ft.Text("+" + fmt(factura.get("monto_iva", 0.0)), size=12, weight=ft.FontWeight.BOLD, color="#4F46E5", text_align=ft.TextAlign.RIGHT),
                            width=92 if es_mov else 115,
                        ),
                    ],
                    spacing=8,
                )
            )

        filas_cierre.append(
            ft.Row(
                controls=[
                    ft.Container(expand=True),
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Text("VALOR TOTAL", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                                ft.Text(fmt(factura.get("valor_total", 0.0)), size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            spacing=14,
                        ),
                        bgcolor="#059669",
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=9),
                        width=215 if es_mov else 250,
                    ),
                ],
            )
        )

        dlg_f = ft.AlertDialog(
            inset_padding=ft.Padding.symmetric(horizontal=10, vertical=12),
            title=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.VERIFIED_ROUNDED, color="#4F46E5"),
                            ft.Text(f"Factura Emitida • {factura.get('nro_factura')}", size=15, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=p_c["muted"], on_click=cerrar_prev),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        # Encabezado Empresa
                        ft.Container(
                            content=ft.Row(
                                controls=[
                                    ft.Column(
                                        controls=[
                                            ft.Text(factura.get("empresa_nombre", "REM"), size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                                            ft.Text("Formato Estándar de Venezuela", size=11, color="#E0E7FF"),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                    ft.Column(
                                        controls=[
                                            ft.Text(f"FACTURA: {factura.get('nro_factura')}", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                                            ft.Text(f"CONTROL: {factura.get('nro_control')}", size=10, color="#E0E7FF"),
                                            ft.Text(f"{factura.get('fecha_emision')}", size=10, color="#E0E7FF"),
                                        ],
                                        spacing=1,
                                        horizontal_alignment=ft.CrossAxisAlignment.END,
                                    ),
                                ],
                                spacing=8,
                            ),
                            bgcolor="#4F46E5",
                            border_radius=12,
                            padding=12,
                        ),
                        # Datos del cliente
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Text("DATOS DEL CLIENTE", size=10, weight=ft.FontWeight.BOLD, color="#4F46E5"),
                                    ft.Row(
                                        controls=[
                                            ft.Text(f"Nombre: {factura.get('cliente_nombre', '')}", size=12, weight=ft.FontWeight.W_600, color=p_c["text"], expand=True),
                                            ft.Text(f"Apellido: {factura.get('cliente_apellido', '')}", size=12, weight=ft.FontWeight.W_600, color=p_c["text"], expand=True),
                                        ],
                                        spacing=8,
                                    ),
                                    ft.Text(f"Dirección corta: {factura.get('cliente_direccion', '')}", size=12, color=p_c["subtext"]),
                                ],
                                spacing=4,
                            ),
                            bgcolor="#1E1B4B" if estado["modo_oscuro"] else "#EEF2FF",
                            border=ft.Border.all(1, "#4338CA" if estado["modo_oscuro"] else "#C7D2FE"),
                            border_radius=10,
                            padding=10,
                        ),
                        # Tabla 4 columnas
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Container(
                                        content=ft.Row(
                                            controls=[
                                                ft.Container(content=ft.Text("Cant.", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.CENTER), width=46 if es_mov else 64),
                                                ft.Text("Descripción", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, expand=True),
                                                ft.Container(content=ft.Text("Precio Base", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.RIGHT), width=76 if es_mov else 100),
                                                ft.Container(content=ft.Text("Precio Total", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.RIGHT), width=82 if es_mov else 108),
                                            ],
                                            spacing=6,
                                        ),
                                        bgcolor="#0F172A",
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=7),
                                        border_radius=ft.BorderRadius.only(top_left=8, top_right=8),
                                    ),
                                    ft.Container(
                                        content=ft.Column(controls=filas_vista, spacing=0, scroll=ft.ScrollMode.ADAPTIVE),
                                        height=150 if es_mov else 185,
                                    ),
                                ],
                                spacing=0,
                            ),
                            border=ft.Border.all(1, p_c["border"]),
                            border_radius=8,
                        ),
                        # Cierre debajo de Precio Total
                        ft.Column(controls=filas_cierre, spacing=5),
                        # Acciones de Impresión / PDF
                        ft.Row(
                            controls=[
                                ft.FilledButton(
                                    content="Guardar PDF (Media Hoja)",
                                    icon=ft.Icons.PICTURE_AS_PDF_ROUNDED,
                                    bgcolor="#DC2626",
                                    color=ft.Colors.WHITE,
                                    height=38,
                                    style=compact_btn_style,
                                    tooltip="Guardar PDF en formato Media Hoja (Original Cliente + Copia Local)",
                                    on_click=abrir_pdf_fac,
                                ),
                                ft.FilledButton(
                                    content="Imprimir Factura",
                                    icon=ft.Icons.PRINT_ROUNDED,
                                    bgcolor="#4F46E5",
                                    color=ft.Colors.WHITE,
                                    height=38,
                                    style=compact_btn_style,
                                    on_click=imprimir_html_fac,
                                ),
                                ft.FilledTonalButton(
                                    content="Copiar",
                                    icon=ft.Icons.CONTENT_COPY_ROUNDED,
                                    height=38,
                                    style=compact_btn_style,
                                    on_click=copiar_fac,
                                ),
                            ],
                            spacing=6,
                            run_spacing=6,
                            wrap=True,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        ft.Row(
                            controls=[
                                ft.OutlinedButton(content="Nueva Factura", icon=ft.Icons.ADD_ROUNDED, height=36, on_click=nueva_fac_blanco),
                                ft.FilledTonalButton(content="Cerrar", icon=ft.Icons.CHECK_ROUNDED, height=36, on_click=cerrar_prev),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                    ],
                    spacing=8,
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal_amplio(),
            ),
            actions=[],
        )
        page.show_dialog(dlg_f)

    def abrir_modal_factura_venezuela(
        e=None,
        items_precargados: Optional[List[Dict[str, Any]]] = None,
        compra_origen_id: Optional[int] = None,
    ):
        """
        Generador interactivo de Factura con Formato Estándar de Venezuela:
        - Encabezado superior con Nombre de Empresa editable ('REM') + N° Factura/Control.
        - Campos de Datos del Cliente: Nombre, Apellido y Dirección corta.
        - Tabla dinámica de 4 columnas: Cantidad, Descripción, Precio Base y Precio Total.
        - Cierre debajo de Precio Total: Subtotal + IVA (16%) opcional + Valor Total destacado.
        """
        p_col = pal()
        es_mov = es_ancho_movil()
        correlativos = database.obtener_siguiente_correlativo_factura_vzla()

        estado_fac = {
            "tab": "nueva",
            "moneda": "USD",
            "aplica_iva": True,
            "descontar_stock": False,
            "mostrar_buscador_inv": False,
            "filtro_inv": "",
            "filas": [],  # lista de dicts con controles por fila dinámica
        }

        def cerrar_modal_fac(ev=None):
            page.pop_dialog()
            page.update()

        def parse_num_seguro(val: Optional[str], defecto: float = 0.0) -> float:
            if not val:
                return defecto
            limpio = str(val).strip().replace("$", "").replace("Bs.", "").replace(" ", "").replace(",", ".")
            try:
                return max(0.0, float(limpio))
            except ValueError:
                return defecto

        def fmt_mon(monto: float) -> str:
            return database.formatear_moneda_factura(monto, estado_fac["moneda"])

        # Controles de cabecera y cliente
        in_empresa = ft.TextField(
            value=database.obtener_nombre_empresa(),
            label="Nombre de la Empresa",
            text_size=15,
            text_style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=p_col["text"]),
            border_radius=10,
            border_color="#818CF8",
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            height=44,
            expand=True,
            tooltip="Nombre de la empresa que aparecerá en la parte superior de la factura",
        )

        in_cli_nombre = ft.TextField(
            label="Nombre *",
            hint_text="Ej. Carlos",
            text_size=13,
            border_radius=9,
            border_color="#A5B4FC" if not estado["modo_oscuro"] else p_col["border"],
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            height=42,
            expand=True,
        )
        in_cli_apellido = ft.TextField(
            label="Apellido *",
            hint_text="Ej. Rodríguez",
            text_size=13,
            border_radius=9,
            border_color="#A5B4FC" if not estado["modo_oscuro"] else p_col["border"],
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            height=42,
            expand=True,
        )
        in_cli_direccion = ft.TextField(
            label="Dirección corta *",
            hint_text="Ej. Av. Bolívar, Centro, Caracas",
            text_size=13,
            border_radius=9,
            border_color="#A5B4FC" if not estado["modo_oscuro"] else p_col["border"],
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            height=42,
            expand=True,
        )
        in_cli_ci = ft.TextField(
            label="C.I. / RIF",
            hint_text="Ej. V-12345678",
            text_size=13,
            border_radius=9,
            border_color="#A5B4FC" if not estado["modo_oscuro"] else p_col["border"],
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            height=42,
            width=125 if es_mov else 160,
        )
        in_observaciones = ft.TextField(
            label="Observaciones (Opcional)",
            hint_text="Ej. Pago móvil / Garantía...",
            text_size=12,
            border_radius=9,
            border_color=p_col["border"],
            focused_border_color="#4F46E5",
            bgcolor=p_col["card"],
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            height=38,
            expand=True,
        )

        # Controles de Cierre debajo de Precio Total
        txt_cierre_subtotal = ft.Text("$0.00", size=12, weight=ft.FontWeight.BOLD, color=p_col["text"], text_align=ft.TextAlign.RIGHT)
        txt_cierre_iva = ft.Text("+$0.00", size=12, weight=ft.FontWeight.BOLD, color="#4F46E5", text_align=ft.TextAlign.RIGHT)
        txt_cierre_valor_total = ft.Text("$0.00", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.RIGHT)
        txt_ref_bcv_pie = ft.Text("", size=10, color=p_col["muted"])

        fila_ui_subtotal = ft.Row(
            controls=[
                ft.Container(expand=True),
                ft.Text("Subtotal:", size=11, weight=ft.FontWeight.W_600, color=p_col["muted"]),
                ft.Container(content=txt_cierre_subtotal, width=92 if es_mov else 118),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        fila_ui_iva = ft.Row(
            controls=[
                ft.Container(expand=True),
                ft.Text("IVA (16%):", size=11, weight=ft.FontWeight.BOLD, color="#4F46E5"),
                ft.Container(content=txt_cierre_iva, width=92 if es_mov else 118),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        fila_ui_valor_total = ft.Row(
            controls=[
                ft.Container(expand=True),
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Text("VALOR TOTAL", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                            txt_cierre_valor_total,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10,
                    ),
                    bgcolor="#059669",
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    width=210 if es_mov else 246,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        col_filas_dinamicas = ft.Column(spacing=4, scroll=ft.ScrollMode.ADAPTIVE)

        def recalcular_totales_en_vivo():
            items_raw = []
            for f_obj in estado_fac["filas"]:
                c_num = parse_num_seguro(f_obj["in_cant"].value, 0.0)
                b_num = parse_num_seguro(f_obj["in_base"].value, 0.0)
                tot_fila = round(c_num * b_num, 2)
                f_obj["txt_total"].value = fmt_mon(tot_fila)
                items_raw.append({
                    "producto_id": f_obj.get("producto_id"),
                    "cantidad": c_num,
                    "descripcion": f_obj["in_desc"].value or "",
                    "precio_base": b_num,
                })

            res_t = database.calcular_totales_factura_vzla(items_raw, aplica_iva=estado_fac["aplica_iva"])
            fila_ui_subtotal.visible = estado_fac["aplica_iva"]
            fila_ui_iva.visible = estado_fac["aplica_iva"]
            txt_cierre_subtotal.value = fmt_mon(res_t["subtotal"])
            txt_cierre_iva.value = "+" + fmt_mon(res_t["monto_iva"])
            txt_cierre_valor_total.value = fmt_mon(res_t["valor_total"])

            t_bcv = estado["tasa_bcv"]
            if t_bcv > 0:
                if estado_fac["moneda"] == "USD":
                    txt_ref_bcv_pie.value = f"Ref. BCV ({database.formatear_bs(t_bcv)}): {database.formatear_bs(res_t['valor_total'] * t_bcv)}"
                else:
                    txt_ref_bcv_pie.value = f"Ref. BCV ({database.formatear_bs(t_bcv)}): {database.formatear_usd(res_t['valor_total'] / t_bcv)}"
            return res_t

        def eliminar_fila_dinamica(fila_ref: Dict[str, Any]):
            if len(estado_fac["filas"]) <= 1:
                fila_ref["producto_id"] = None
                fila_ref["in_cant"].value = "1"
                fila_ref["in_desc"].value = ""
                fila_ref["in_base"].value = "0.00"
            else:
                estado_fac["filas"] = [x for x in estado_fac["filas"] if x is not fila_ref]
                col_filas_dinamicas.controls = [x["contenedor"] for x in estado_fac["filas"]]
            recalcular_totales_en_vivo()
            page.update()

        def agregar_fila_dinamica(
            cantidad_ini: Any = 1,
            descripcion_ini: str = "",
            precio_base_ini: float = 0.0,
            producto_id: Optional[int] = None,
            actualizar: bool = True,
        ):
            p_c = pal()
            fila_dict: Dict[str, Any] = {"producto_id": producto_id}

            def al_editar_celda(ev=None):
                recalcular_totales_en_vivo()
                page.update()

            in_c = ft.TextField(
                value=str(cantidad_ini),
                keyboard_type=ft.KeyboardType.NUMBER,
                text_align=ft.TextAlign.CENTER,
                text_size=12,
                border_radius=6,
                border_color=p_c["border"],
                focused_border_color="#4F46E5",
                bgcolor=p_c["card"],
                content_padding=ft.Padding.symmetric(horizontal=4, vertical=6),
                height=34,
                width=48 if es_mov else 62,
                on_change=al_editar_celda,
            )
            in_d = ft.TextField(
                value=descripcion_ini,
                hint_text="Descripción del ítem...",
                text_size=12,
                border_radius=6,
                border_color=p_c["border"],
                focused_border_color="#4F46E5",
                bgcolor=p_c["card"],
                content_padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                height=34,
                expand=True,
            )
            in_b = ft.TextField(
                value=f"{float(precio_base_ini):.2f}" if float(precio_base_ini) > 0 else "",
                hint_text="0.00",
                keyboard_type=ft.KeyboardType.NUMBER,
                text_align=ft.TextAlign.RIGHT,
                text_size=12,
                border_radius=6,
                border_color=p_c["border"],
                focused_border_color="#4F46E5",
                bgcolor=p_c["card"],
                content_padding=ft.Padding.symmetric(horizontal=6, vertical=6),
                height=34,
                width=72 if es_mov else 96,
                on_change=al_editar_celda,
            )
            txt_t = ft.Text(
                fmt_mon(float(cantidad_ini or 0) * float(precio_base_ini or 0)),
                size=12,
                weight=ft.FontWeight.BOLD,
                color=p_c["text"],
                text_align=ft.TextAlign.RIGHT,
            )
            btn_quitar = ft.IconButton(
                icon=ft.Icons.CLOSE_ROUNDED,
                icon_color="#DC2626",
                icon_size=16,
                width=24,
                height=24,
                padding=0,
                tooltip="Quitar esta fila",
                on_click=lambda ev, fr=fila_dict: eliminar_fila_dinamica(fr),
            )

            cont_fila = ft.Container(
                content=ft.Row(
                    controls=[
                        in_c,
                        in_d,
                        in_b,
                        ft.Container(content=txt_t, width=78 if es_mov else 104),
                        btn_quitar,
                    ],
                    spacing=5,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=p_c["card_sec"],
                border=ft.Border.all(1, p_c["border"]),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            )

            fila_dict.update({
                "in_cant": in_c,
                "in_desc": in_d,
                "in_base": in_b,
                "txt_total": txt_t,
                "contenedor": cont_fila,
            })
            estado_fac["filas"].append(fila_dict)
            col_filas_dinamicas.controls = [x["contenedor"] for x in estado_fac["filas"]]
            recalcular_totales_en_vivo()
            if actualizar:
                page.update()

        # Inicializar filas (desde compra del carrito o 2 filas limpias listas para escribir)
        if items_precargados:
            for it_p in items_precargados:
                agregar_fila_dinamica(
                    cantidad_ini=it_p.get("cantidad", 1),
                    descripcion_ini=str(it_p.get("descripcion") or ""),
                    precio_base_ini=float(it_p.get("precio_base") or 0.0),
                    producto_id=it_p.get("producto_id"),
                    actualizar=False,
                )
        else:
            agregar_fila_dinamica(1, "", 0.0, actualizar=False)

        # Buscador rápido desplegable para insertar artículos desde el inventario REM
        col_resultados_inv_fac = ft.Column(spacing=4, scroll=ft.ScrollMode.ADAPTIVE)
        in_buscar_inv_fac = ft.TextField(
            hint_text="Filtrar inventario por nombre o SKU para insertar fila...",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            text_size=12,
            height=36,
            border_radius=8,
            content_padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            expand=True,
        )
        panel_selector_inv = ft.Container(
            content=ft.Column(
                controls=[
                    in_buscar_inv_fac,
                    ft.Container(content=col_resultados_inv_fac, height=115),
                ],
                spacing=4,
            ),
            bgcolor="#EEF2FF" if not estado["modo_oscuro"] else "#1E1B4B",
            border=ft.Border.all(1, "#818CF8"),
            border_radius=10,
            padding=8,
            visible=False,
        )

        def insertar_producto_en_tabla(p_inv: Dict[str, Any]):
            calc_p = database.calcular_precios_producto(p_inv, estado["tasa_bcv"], estado["tasa_reposicion"])
            precio_u = float(calc_p["precio_base"] or 0.0)
            if estado_fac["moneda"] == "BS":
                precio_u = round(precio_u * estado["tasa_bcv"], 2)

            # Si la primera fila está completamente vacía, reutilizarla amablemente
            if (
                len(estado_fac["filas"]) == 1
                and not (estado_fac["filas"][0]["in_desc"].value or "").strip()
                and parse_num_seguro(estado_fac["filas"][0]["in_base"].value, 0.0) == 0.0
            ):
                f0 = estado_fac["filas"][0]
                f0["producto_id"] = p_inv["id"]
                f0["in_cant"].value = "1"
                f0["in_desc"].value = p_inv["nombre"]
                f0["in_base"].value = f"{precio_u:.2f}"
                recalcular_totales_en_vivo()
                page.update()
            else:
                agregar_fila_dinamica(1, p_inv["nombre"], precio_u, producto_id=p_inv["id"], actualizar=True)

        def poblar_selector_inv():
            p_c = pal()
            prods = database.obtener_productos(filtro=estado_fac["filtro_inv"], solo_stock=True)[:18]
            filas_s = []
            for p_i in prods:
                c_i = database.calcular_precios_producto(p_i, estado["tasa_bcv"], estado["tasa_reposicion"])
                if not c_i["tiene_precio"]:
                    continue
                filas_s.append(
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                construir_miniatura_producto(p_i, tamano=34),
                                ft.Text(f"[{p_i['sku']}] {p_i['nombre']}", size=11, weight=ft.FontWeight.W_600, color=p_c["text"], expand=True),
                                ft.Text(c_i["precio_base_str"], size=11, weight=ft.FontWeight.BOLD, color="#4F46E5"),
                                ft.Icon(ft.Icons.ADD_CIRCLE_ROUNDED, color="#059669", size=18),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=p_c["card"],
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=5),
                        ink=True,
                        on_click=lambda ev, prod_sel=p_i: insertar_producto_en_tabla(prod_sel),
                    )
                )
            if not filas_s:
                filas_s.append(ft.Text("Sin coincidencias con stock.", size=11, color=p_c["muted"]))
            col_resultados_inv_fac.controls = filas_s

        def toggle_buscador_inv(ev=None):
            estado_fac["mostrar_buscador_inv"] = not estado_fac["mostrar_buscador_inv"]
            panel_selector_inv.visible = estado_fac["mostrar_buscador_inv"]
            if estado_fac["mostrar_buscador_inv"]:
                poblar_selector_inv()
            page.update()

        def on_cambio_filtro_inv(ev):
            estado_fac["filtro_inv"] = in_buscar_inv_fac.value or ""
            poblar_selector_inv()
            page.update()

        in_buscar_inv_fac.on_change = on_cambio_filtro_inv

        def cambiar_moneda_factura(nueva_mon: str):
            if estado_fac["moneda"] == nueva_mon:
                return
            t_bcv = estado["tasa_bcv"] if estado["tasa_bcv"] > 0 else 1.0
            for f_obj in estado_fac["filas"]:
                val_actual = parse_num_seguro(f_obj["in_base"].value, 0.0)
                if val_actual > 0:
                    conv = (val_actual * t_bcv) if nueva_mon == "BS" else (val_actual / t_bcv)
                    f_obj["in_base"].value = f"{conv:.2f}"
            estado_fac["moneda"] = nueva_mon
            actualizar_pills_moneda()
            recalcular_totales_en_vivo()
            page.update()

        pill_usd = ft.Container(
            content=ft.Text("USD ($)", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            bgcolor="#4F46E5",
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            ink=True,
            tooltip="Expresar precios de la factura en Dólares ($)",
            on_click=lambda ev: cambiar_moneda_factura("USD"),
        )
        pill_bs = ft.Container(
            content=ft.Text("Bs. (BCV)", size=11, weight=ft.FontWeight.BOLD, color=p_col["subtext"]),
            bgcolor=p_col["card_sec"],
            border=ft.Border.all(1, p_col["border"]),
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            ink=True,
            tooltip="Convertir y expresar precios de la factura en Bolívares a tasa BCV",
            on_click=lambda ev: cambiar_moneda_factura("BS"),
        )

        def actualizar_pills_moneda():
            p_c = pal()
            es_usd = (estado_fac["moneda"] == "USD")
            pill_usd.bgcolor = "#4F46E5" if es_usd else p_c["card_sec"]
            pill_usd.content.color = ft.Colors.WHITE if es_usd else p_c["subtext"]
            pill_usd.border = None if es_usd else ft.Border.all(1, p_c["border"])

            pill_bs.bgcolor = "#4F46E5" if not es_usd else p_c["card_sec"]
            pill_bs.content.color = ft.Colors.WHITE if not es_usd else p_c["subtext"]
            pill_bs.border = None if not es_usd else ft.Border.all(1, p_c["border"])

        sw_iva = ft.Switch(
            value=True,
            active_color="#4F46E5",
            tooltip="Mostrar u ocultar el desglose de Subtotal + IVA (16%) antes del Valor Total",
            on_change=lambda ev: (
                estado_fac.__setitem__("aplica_iva", bool(sw_iva.value)),
                recalcular_totales_en_vivo(),
                page.update(),
            ),
        )

        sw_descontar = ft.Switch(
            value=False,
            active_color="#059669",
            visible=(compra_origen_id is None),
            tooltip="Si se activa, descuenta las cantidades facturadas de los productos vinculados al inventario",
            on_change=lambda ev: estado_fac.__setitem__("descontar_stock", bool(sw_descontar.value)),
        )

        def guardar_y_procesar_factura(accion_posterior: str = "vista"):
            items_guardar = []
            for f_obj in estado_fac["filas"]:
                desc_v = (f_obj["in_desc"].value or "").strip()
                cant_v = parse_num_seguro(f_obj["in_cant"].value, 0.0)
                base_v = parse_num_seguro(f_obj["in_base"].value, 0.0)
                if desc_v and cant_v > 0:
                    items_guardar.append({
                        "producto_id": f_obj.get("producto_id"),
                        "cantidad": cant_v,
                        "descripcion": desc_v,
                        "precio_base": base_v,
                    })

            if not items_guardar:
                notificar("Completa al menos un producto en la tabla (Cantidad > 0 y Descripción).", es_error=True)
                return

            nom_c = (in_cli_nombre.value or "").strip()
            ape_c = (in_cli_apellido.value or "").strip()
            dir_c = (in_cli_direccion.value or "").strip()
            if not nom_c:
                notificar("Ingresa el nombre del cliente en el encabezado.", es_error=True)
                return

            res_g = database.guardar_factura_vzla(
                empresa_nombre=in_empresa.value or "REM",
                cliente_nombre=nom_c,
                cliente_apellido=ape_c or "",
                cliente_direccion=dir_c or "Venezuela",
                items=items_guardar,
                aplica_iva=estado_fac["aplica_iva"],
                moneda=estado_fac["moneda"],
                tasa_bcv=estado["tasa_bcv"],
                compra_id=compra_origen_id,
                descontar_stock=bool(estado_fac["descontar_stock"] and compra_origen_id is None),
                cliente_ci=(in_cli_ci.value or "").strip(),
                observaciones=(in_observaciones.value or "").strip(),
            )
            if not res_g.get("exito") or not res_g.get("factura"):
                notificar(res_g.get("mensaje") or "Error al generar la factura.", es_error=True)
                return

            fac_creada = res_g["factura"]
            if estado_fac["descontar_stock"] and compra_origen_id is None:
                actualizar_kpis()
                recargar_datos_y_renderizar(actualizar_ui=False)

            page.pop_dialog()
            page.update()

            if accion_posterior == "pdf":
                ruta_p = export_service.exportar_factura_vzla_pdf(fac_creada)
                pdf_b = export_service.generar_factura_vzla_pdf_bytes(fac_creada)
                abrir_vista_factura_emitida(fac_creada)
                guardar_pdf_nativo(f"Factura_{fac_creada['nro_factura']}.pdf", pdf_b, ruta_p)
                return
            elif accion_posterior == "html":
                ruta_h = export_service.exportar_factura_vzla_html(fac_creada)
                notificar(f"Factura {fac_creada['nro_factura']} lista para imprimir (2 mitades).")
                try:
                    webbrowser.open(f"file://{ruta_h}")
                except Exception:
                    pass
            else:
                notificar(f"Factura {fac_creada['nro_factura']} generada con éxito.")

            abrir_vista_factura_emitida(fac_creada)

        cuerpo_tabs_fac = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def abrir_factura_guardada(fac_id: int):
            det = database.obtener_factura_vzla_detalle(fac_id)
            if not det:
                return
            page.pop_dialog()
            page.update()
            abrir_vista_factura_emitida(det)

        def cambiar_tab_fac(tab_destino: str):
            estado_fac["tab"] = tab_destino
            render_cuerpo_facturacion()
            page.update()

        def render_cuerpo_facturacion():
            p_c = pal()
            es_nueva = (estado_fac["tab"] == "nueva")
            hist_facs = database.obtener_historial_facturas_vzla(limite=60)

            nav_tabs = ft.Row(
                controls=[
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.NOTE_ADD_ROUNDED, size=16, color=ft.Colors.WHITE if es_nueva else p_c["subtext"]),
                                ft.Text("Nueva Factura", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE if es_nueva else p_c["subtext"]),
                            ],
                            spacing=6,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        bgcolor="#4F46E5" if es_nueva else p_c["card_sec"],
                        border=ft.Border.all(1, "#4F46E5" if es_nueva else p_c["border"]),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        expand=True,
                        ink=True,
                        on_click=lambda ev: cambiar_tab_fac("nueva"),
                    ),
                    ft.Container(
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.FOLDER_SPECIAL_ROUNDED, size=16, color=ft.Colors.WHITE if not es_nueva else p_c["subtext"]),
                                ft.Text(f"Emitidas ({len(hist_facs)})", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE if not es_nueva else p_c["subtext"]),
                            ],
                            spacing=6,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                        bgcolor="#0284C7" if not es_nueva else p_c["card_sec"],
                        border=ft.Border.all(1, "#0284C7" if not es_nueva else p_c["border"]),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        expand=True,
                        ink=True,
                        on_click=lambda ev: cambiar_tab_fac("emitidas"),
                    ),
                ],
                spacing=6,
            )

            if es_nueva:
                recalcular_totales_en_vivo()

                # 1. ENCABEZADO: Empresa arriba + Datos del cliente debajo
                bloque_encabezado = ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    in_empresa,
                                    ft.Container(
                                        content=ft.Column(
                                            controls=[
                                                ft.Text(correlativos["nro_factura"], size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                                                ft.Text(f"Ctrl: {correlativos['nro_control']}", size=9, color="#E0E7FF"),
                                            ],
                                            spacing=1,
                                            horizontal_alignment=ft.CrossAxisAlignment.END,
                                        ),
                                        bgcolor="#4F46E5",
                                        border_radius=8,
                                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    ),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.Text("DATOS DEL CLIENTE", size=10, weight=ft.FontWeight.BOLD, color="#4F46E5"),
                            ft.Row(controls=[in_cli_nombre, in_cli_apellido], spacing=6),
                            ft.Row(controls=[in_cli_direccion, in_cli_ci], spacing=6),
                        ],
                        spacing=7,
                    ),
                    bgcolor="#1E1B4B" if estado["modo_oscuro"] else "#EEF2FF",
                    border=ft.Border.all(1, "#4338CA" if estado["modo_oscuro"] else "#C7D2FE"),
                    border_radius=12,
                    padding=10,
                )

                # 2. TABLA DE PRODUCTOS DINÁMICA (Cantidad | Descripción | Precio Base | Precio Total)
                barra_herramientas_tabla = ft.Row(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.FilledTonalButton(
                                    content="+ Agregar Ítem",
                                    icon=ft.Icons.ADD_ROUNDED,
                                    height=30,
                                    style=compact_btn_style,
                                    tooltip="Agregar una nueva fila vacía a la factura",
                                    on_click=lambda ev: agregar_fila_dinamica(1, "", 0.0, actualizar=True),
                                ),
                                ft.FilledTonalButton(
                                    content="+ Del Inventario",
                                    icon=ft.Icons.INVENTORY_2_OUTLINED,
                                    height=30,
                                    style=compact_btn_style,
                                    tooltip="Elegir productos existentes del inventario REM",
                                    on_click=toggle_buscador_inv,
                                ),
                            ],
                            spacing=5,
                            wrap=True,
                        ),
                        ft.Row(controls=[pill_usd, pill_bs], spacing=4),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                )

                encabezado_columnas = ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Container(content=ft.Text("Cantidad", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.CENTER), width=48 if es_mov else 62),
                            ft.Text("Descripción", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, expand=True),
                            ft.Container(content=ft.Text("Precio Base", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.RIGHT), width=72 if es_mov else 96),
                            ft.Container(content=ft.Text("Precio Total", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, text_align=ft.TextAlign.RIGHT), width=78 if es_mov else 104),
                            ft.Container(width=24),
                        ],
                        spacing=5,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor="#0F172A",
                    border_radius=ft.BorderRadius.only(top_left=8, top_right=8),
                    padding=ft.Padding.symmetric(horizontal=6, vertical=7),
                )

                bloque_tabla = ft.Container(
                    content=ft.Column(
                        controls=[
                            encabezado_columnas,
                            ft.Container(
                                content=col_filas_dinamicas,
                                height=135 if es_mov else 160,
                                padding=4,
                            ),
                        ],
                        spacing=0,
                    ),
                    border=ft.Border.all(1, p_c["border"]),
                    border_radius=8,
                    bgcolor=p_c["card"],
                )

                # 3. CIERRE: Opciones + Fila Valor Total debajo de Precio Total
                controles_switches = [
                    ft.Row(
                        controls=[sw_iva, ft.Text("Desglosar Subtotal + IVA (16%)", size=11, weight=ft.FontWeight.W_600, color=p_c["subtext"])],
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )
                ]
                if compra_origen_id is None:
                    controles_switches.append(
                        ft.Row(
                            controls=[sw_descontar, ft.Text("Descontar ítems del inventario", size=11, color=p_c["muted"])],
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        )
                    )

                bloque_cierre = ft.Column(
                    controls=[
                        ft.Row(controls=[in_observaciones], spacing=6),
                        ft.Row(
                            controls=controles_switches,
                            spacing=12,
                            wrap=True,
                        ),
                        fila_ui_subtotal,
                        fila_ui_iva,
                        fila_ui_valor_total,
                        ft.Row(controls=[txt_ref_bcv_pie], alignment=ft.MainAxisAlignment.END),
                    ],
                    spacing=4,
                )

                fila_botones_guardar = ft.Row(
                    controls=[
                        ft.FilledButton(
                            content="Generar PDF",
                            icon=ft.Icons.PICTURE_AS_PDF_ROUNDED,
                            bgcolor="#DC2626",
                            color=ft.Colors.WHITE,
                            height=40,
                            style=compact_btn_style,
                            tooltip="Guardar factura y generar PDF vertical formato Carta",
                            on_click=lambda ev: guardar_y_procesar_factura("pdf"),
                        ),
                        ft.FilledButton(
                            content="Imprimir HTML",
                            icon=ft.Icons.PRINT_ROUNDED,
                            bgcolor="#4F46E5",
                            color=ft.Colors.WHITE,
                            height=40,
                            style=compact_btn_style,
                            tooltip="Guardar factura y abrir vista moderna lista para imprimir",
                            on_click=lambda ev: guardar_y_procesar_factura("html"),
                        ),
                        ft.FilledButton(
                            content="Guardar Factura",
                            icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                            bgcolor="#059669",
                            color=ft.Colors.WHITE,
                            height=40,
                            style=compact_btn_style,
                            tooltip="Guardar y visualizar factura emitida",
                            on_click=lambda ev: guardar_y_procesar_factura("vista"),
                        ),
                    ],
                    spacing=6,
                    run_spacing=6,
                    wrap=True,
                    alignment=ft.MainAxisAlignment.CENTER,
                )

                cuerpo_tabs_fac.controls = [
                    nav_tabs,
                    bloque_encabezado,
                    barra_herramientas_tabla,
                    panel_selector_inv,
                    bloque_tabla,
                    bloque_cierre,
                    fila_botones_guardar,
                ]
            else:
                tarjetas_f = []
                for hf in hist_facs:
                    mon_h = (hf.get("moneda") or "USD").upper()
                    tot_h = database.formatear_moneda_factura(hf.get("valor_total", 0.0), mon_h)
                    tarjetas_f.append(
                        ft.Container(
                            content=ft.Row(
                                controls=[
                                    ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, color="#4F46E5", size=24),
                                    ft.Column(
                                        controls=[
                                            ft.Text(
                                                f"{hf['nro_factura']} • {hf['cliente_nombre']} {hf['cliente_apellido']}",
                                                size=12,
                                                weight=ft.FontWeight.BOLD,
                                                color=p_c["text"],
                                            ),
                                            ft.Text(
                                                f"{hf['fecha_emision']} • Dir.: {hf['cliente_direccion']}",
                                                size=10,
                                                color=p_c["muted"],
                                            ),
                                        ],
                                        spacing=1,
                                        expand=True,
                                    ),
                                    ft.Text(tot_h, size=13, weight=ft.FontWeight.BOLD, color="#059669"),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            bgcolor=p_c["card_sec"],
                            border=ft.Border.all(1, p_c["border"]),
                            border_radius=10,
                            padding=10,
                            ink=True,
                            on_click=lambda ev, _fid=hf["id"]: abrir_factura_guardada(_fid),
                        )
                    )
                if not tarjetas_f:
                    tarjetas_f.append(
                        ft.Container(
                            content=ft.Text("Aún no se han emitido facturas venezolanas.", size=12, color=p_c["muted"]),
                            padding=24,
                            alignment=ft.Alignment.CENTER,
                        )
                    )
                cuerpo_tabs_fac.controls = [
                    nav_tabs,
                    ft.Container(
                        content=ft.Column(controls=tarjetas_f, spacing=6, scroll=ft.ScrollMode.ADAPTIVE),
                        height=380 if es_mov else 430,
                    ),
                ]

        render_cuerpo_facturacion()

        dlg_vzla = ft.AlertDialog(
            inset_padding=ft.Padding.symmetric(horizontal=10, vertical=10),
            title=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, color="#4F46E5"),
                            ft.Text("Factura Estándar de Venezuela", size=16, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_color=p_col["muted"],
                        tooltip="Cerrar módulo de Facturación",
                        on_click=cerrar_modal_fac,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            content=ft.Container(
                content=ft.Column(
                    controls=[cuerpo_tabs_fac],
                    scroll=ft.ScrollMode.ADAPTIVE,
                    tight=True,
                ),
                width=obtener_ancho_modal_amplio(),
            ),
            actions=[],
        )
        page.show_dialog(dlg_vzla)

    # =========================================================================
    # CAMBIO DE TEMA ADAPTABLE (CLARO / OSCURO MATERIAL 3)
    # =========================================================================
    def alternar_tema(e=None):
        estado["modo_oscuro"] = not estado["modo_oscuro"]
        p_col = pal()
        page.theme_mode = ft.ThemeMode.DARK if estado["modo_oscuro"] else ft.ThemeMode.LIGHT
        page.bgcolor = p_col["bg"]
        btn_tema.icon = ft.Icons.LIGHT_MODE_OUTLINED if estado["modo_oscuro"] else ft.Icons.DARK_MODE_OUTLINED
        btn_tema.icon_color = p_col["text"]
        txt_titulo_app.color = p_col["text"]
        btn_pag_ant.icon_color = p_col["text"]
        btn_pag_sig.icon_color = p_col["text"]
        icono_toggle_compacto.color = p_col["subtext"]
        btn_toggle_compacto_box.bgcolor = p_col["card"]
        btn_toggle_compacto_box.border = ft.Border.all(1, p_col["border"])
        btn_quick_calc.icon_color = "#10B981" if estado["modo_oscuro"] else "#059669"
        btn_quick_factura.icon_color = "#818CF8" if estado["modo_oscuro"] else "#4F46E5"
        btn_quick_tasa.icon_color = p_col["mult_box_txt"]
        btn_quick_import.icon_color = p_col["accent"]
        btn_quick_export.icon_color = p_col["subtext"]
        btn_quick_info.icon_color = p_col["accent"]

        card_tasa_dolar.bgcolor = p_col["card"]
        card_tasa_dolar.border = ft.Border.all(1, p_col["border"])
        btn_editar_tasa_inline.bgcolor = p_col["sku_bg"]
        btn_editar_tasa_inline.border = ft.Border.all(1, p_col["accent"])
        for ch_t in btn_editar_tasa_inline.content.controls:
            ch_t.color = p_col["sku_txt"]
        btn_importar_top.bgcolor = p_col["card"]
        btn_importar_top.border = ft.Border.all(1, p_col["border"])
        btn_importar_top.content.controls[0].color = p_col["accent"]
        btn_importar_top.content.controls[1].color = p_col["text"]
        btn_acerca_top.icon_color = p_col["subtext"]
        barra_paginacion.bgcolor = p_col["card"]
        barra_paginacion.border = ft.Border.all(1, p_col["border"])
        input_busqueda.bgcolor = p_col["card"]
        input_busqueda.border_color = p_col["border"]
        barra_navegacion.bgcolor = p_col["card"]
        barra_navegacion.indicator_color = "#134E4A" if estado["modo_oscuro"] else "#CCFBF1"

        for cont in kpi_containers:
            cont.bgcolor = p_col["card"]
            cont.border = ft.Border.all(1, p_col["border"])
        for t_lbl in kpi_titulos:
            t_lbl.color = p_col["muted"]
        txt_kpi_total_prods.color = p_col["text"]

        actualizar_panel_tasas()
        actualizar_estilo_chips()
        renderizar_pagina_actual()

    compact_btn_style = ft.ButtonStyle(
        padding=ft.Padding.symmetric(horizontal=7, vertical=0),
        text_style=ft.TextStyle(size=11, weight=ft.FontWeight.W_600),
    )

    btn_tema = ft.IconButton(
        icon=ft.Icons.DARK_MODE_OUTLINED,
        icon_color="#0F172A",
        icon_size=18,
        width=30,
        height=30,
        padding=0,
        tooltip="Alternar entre tema Claro y tema Oscuro",
        on_click=alternar_tema,
    )

    # =========================================================================
    # CABECERA LIMPIA + CUADRÍCULA MODERNA DE MÓDULOS DE ACCIÓN (MEJOR DISTRIBUCIÓN)
    # =========================================================================
    btn_importar_top = ft.Container(
        content=ft.Row(
            controls=[
                ft.Icon(ft.Icons.UPLOAD_FILE_ROUNDED, size=15, color="#0D9488"),
                ft.Text("Importar", size=11, weight=ft.FontWeight.BOLD, color="#0F172A"),
            ],
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1, "#D8E2EE"),
        border_radius=16,
        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
        ink=True,
        tooltip="Importar productos masivamente desde CSV, SVG o TXT",
        on_click=abrir_modal_importar,
    )

    btn_acerca_top = ft.IconButton(
        icon=ft.Icons.INFO_OUTLINE_ROUNDED,
        icon_color="#334155",
        icon_size=19,
        width=32,
        height=32,
        padding=0,
        tooltip="Acerca de REM: información del sistema, autor, copyright y versión v1.3",
        on_click=abrir_modal_acerca_de,
    )

    barra_superior = ft.Row(
        controls=[
            ft.Row(
                controls=[
                    icono_app,
                    txt_titulo_app,
                    ft.Container(
                        content=ft.Text("PRO", size=9, weight=ft.FontWeight.BOLD, color="#0F766E"),
                        bgcolor="#CCFBF1",
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                controls=[btn_importar_top, btn_tema, btn_acerca_top],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    def crear_tile_modulo(texto: str, icono, color_bg: str, tooltip_txt: str, on_click_cb):
        lbl_t = ft.Text(texto, size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        tile = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(icono, color=ft.Colors.WHITE, size=19),
                    lbl_t,
                ],
                spacing=7,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=color_bg,
            border_radius=11,
            height=40,
            padding=ft.Padding.symmetric(horizontal=10, vertical=0),
            expand=True,
            scale=1.0,
            animate_scale=ft.Animation(160, ft.AnimationCurve.EASE_OUT_CUBIC),
            ink=True,
            tooltip=tooltip_txt,
            on_click=on_click_cb,
        )

        def _hover_tile(e, t_box=tile):
            is_h = (e.data is True or str(e.data).lower() == "true")
            t_box.scale = 1.03 if is_h else 1.0
            page.update()

        tile.on_hover = _hover_tile
        return tile, lbl_t

    tile_calculadora, txt_tile_calc = crear_tile_modulo(
        "Calculadora",
        ft.Icons.SHOPPING_CART_CHECKOUT_ROUNDED,
        "#0D9488",
        "Calculadora de productos: sumar artículos al carrito, descontar stock y ver historial",
        lambda e: abrir_modal_calculadora_productos(e, tab_inicial="carrito"),
    )
    estado["btn_calculadora_ref"] = txt_tile_calc

    tile_facturacion, _ = crear_tile_modulo(
        "Facturación",
        ft.Icons.RECEIPT_LONG_ROUNDED,
        "#4F46E5",
        "Generar Factura formato estándar de Venezuela con celdas dinámicas",
        lambda e: abrir_modal_factura_venezuela(e),
    )

    tile_nuevo, _ = crear_tile_modulo(
        "Nuevo Artículo",
        ft.Icons.ADD_BOX_ROUNDED,
        "#0284C7",
        "Registrar un nuevo producto con su foto y precios en el inventario",
        abrir_modal_nuevo_producto,
    )

    tile_exportar, _ = crear_tile_modulo(
        "PDF / Imprimir",
        ft.Icons.PRINT_ROUNDED,
        "#0F766E",
        "Exportar o imprimir el listado completo del inventario en PDF o HTML",
        abrir_modal_exportacion,
    )

    barra_modulos_modernos = ft.Column(controls=[], spacing=6)

    def actualizar_layout_modulos():
        if es_ancho_movil():
            barra_modulos_modernos.controls = [
                ft.Row(controls=[tile_calculadora, tile_facturacion], spacing=6),
                ft.Row(controls=[tile_nuevo, tile_exportar], spacing=6),
            ]
        else:
            barra_modulos_modernos.controls = [
                ft.Row(controls=[tile_calculadora, tile_facturacion, tile_nuevo, tile_exportar], spacing=8),
            ]

    actualizar_layout_modulos()

    panel_superior_colapsable = ft.Container(
        content=ft.Column(
            controls=[barra_modulos_modernos, card_tasa_dolar, barra_kpis],
            spacing=5,
            tight=True,
            scroll=ft.ScrollMode.HIDDEN,
        ),
        height=obtener_altura_panel_expandido(),
        opacity=1.0,
        scale=1.0,
        offset=ft.Offset(0, 0),
        animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_opacity=ft.Animation(200, ft.AnimationCurve.EASE_IN_OUT),
        animate_scale=ft.Animation(240, ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_offset=ft.Animation(240, ft.AnimationCurve.EASE_OUT_CUBIC),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )

    # =========================================================================
    # BARRA DE NAVEGACIÓN INFERIOR MODERNA (NAVBAR MATERIAL 3)
    # =========================================================================
    def on_nav_change(e):
        idx = getattr(e.control, "selected_index", 0)
        if idx == 0:
            if not (estado["filtro_texto"] or "").strip():
                aplicar_modo_compacto(False, actualizar_ui=False)
            cambiar_filtro_categoria("todos")
        elif idx == 1:
            cambiar_filtro_categoria("stock")
        elif idx == 2:
            barra_navegacion.selected_index = 1 if estado["categoria_filtro"] == "stock" else 0
            page.update()
            abrir_modal_calculadora_productos(tab_inicial="carrito")
        elif idx == 3:
            barra_navegacion.selected_index = 1 if estado["categoria_filtro"] == "stock" else 0
            page.update()
            abrir_modal_factura_venezuela()
        elif idx == 4:
            barra_navegacion.selected_index = 1 if estado["categoria_filtro"] == "stock" else 0
            page.update()
            abrir_modal_nuevo_producto()

    barra_navegacion = ft.NavigationBar(
        selected_index=0,
        bgcolor=ft.Colors.WHITE,
        indicator_color="#CCFBF1",
        height=62,
        animation_duration=300,
        destinations=[
            ft.NavigationBarDestination(
                icon=ft.Icons.INVENTORY_2_OUTLINED,
                selected_icon=ft.Icons.INVENTORY_2_ROUNDED,
                label="Inventario",
                tooltip="Ver todo el catálogo de productos con sus imágenes",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                selected_icon=ft.Icons.CHECK_CIRCLE_ROUNDED,
                label="Con Stock",
                tooltip="Mostrar únicamente productos disponibles en stock",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.SHOPPING_CART_OUTLINED,
                selected_icon=ft.Icons.SHOPPING_CART_CHECKOUT_ROUNDED,
                label="Calculadora",
                tooltip="Abrir Calculadora de productos y carrito de compras",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                selected_icon=ft.Icons.RECEIPT_LONG_ROUNDED,
                label="Facturación",
                tooltip="Generar Factura formato estándar de Venezuela",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED,
                selected_icon=ft.Icons.ADD_CIRCLE_ROUNDED,
                label="Nuevo",
                tooltip="Crear un nuevo artículo con imagen y precios",
            ),
        ],
        on_change=on_nav_change,
    )
    page.navigation_bar = barra_navegacion

    def on_page_resize(e=None):
        actualizar_layout_modulos()
        actualizar_layout_kpis()
        if not estado["modo_compacto"]:
            panel_superior_colapsable.height = obtener_altura_panel_expandido()
        page.update()

    page.on_resize = on_page_resize

    # =========================================================================
    # ENSAMBLAJE DE LA VISTA PRINCIPAL CON SAFEAREA (EVITA SOLAPAMIENTO CON STATUS BAR)
    # =========================================================================
    contenido_principal = ft.Column(
        controls=[
            barra_superior,
            fila_busqueda,
            panel_superior_colapsable,
            fila_filtros,
            barra_carrito_flotante,
            lista_cards_container,
            barra_paginacion,
        ],
        spacing=6,
        expand=True,
    )
    # Poblado inicial antes de montar la vista: evita doble renderizado al abrir
    recargar_datos_y_renderizar(actualizar_ui=False)
    page.add(ft.SafeArea(content=contenido_principal, expand=True))


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
