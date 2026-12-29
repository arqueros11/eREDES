"""Identidad visual de eREDES: paletas claro/oscuro y hoja de estilos Qt (QSS)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    sidebar: str
    sidebar_text: str
    sidebar_muted: str
    sidebar_active: str
    surface: str
    surface2: str
    border: str
    text: str
    muted: str
    primary: str
    primary_hover: str
    primary_text: str
    accent: str
    success: str
    warning: str
    danger: str
    info: str
    selection: str


# Colores del sistema de Apple (Human Interface Guidelines) — modo oscuro
DARK = Palette(
    name="dark", bg="#17181B", sidebar="#212327", sidebar_text="#ECEEF1", sidebar_muted="#9DA3AB",
    sidebar_active="#2D3036", surface="#212327", surface2="#2D3036", border="#383C43", text="#ECEEF1",
    muted="#A4AAB3", primary="#4488CF", primary_hover="#5A99DA", primary_text="#FFFFFF", accent="#7FB2E5",
    success="#6DBB8C", warning="#D9A45B", danger="#E08780", info="#7FB2E5", selection="#3A3F47",
)

# Colores del sistema de Apple — modo claro (por defecto)
LIGHT = Palette(
    name="light", bg="#F4F5F7", sidebar="#FFFFFF", sidebar_text="#23272E", sidebar_muted="#66707C",
    sidebar_active="#E7EAEE", surface="#FFFFFF", surface2="#F0F2F5", border="#E1E4E9", text="#23272E",
    muted="#66707C", primary="#2F74B8", primary_hover="#3C82C7", primary_text="#FFFFFF", accent="#9CC3E8",
    success="#2F7D54", warning="#9A661B", danger="#B4483F", info="#2F74B8", selection="#E3E8EE",
)

_current: Palette = LIGHT


def current() -> Palette:
    return _current


def set_current(name: str) -> Palette:
    global _current
    _current = LIGHT if name == "light" else DARK
    return _current


def status_color(status: str) -> str:
    p = _current
    s = (status or "").upper()
    if s in ("OK", "CORRECTO", "ACTIVO", "EN LÍNEA", "VALIDA", "VÁLIDA", "COMPATIBLE"):
        return p.success
    if s in ("ERROR", "INVALIDA", "INVÁLIDA", "BLOQUEADO", "EN_USO"):
        return p.danger
    if s in ("DESCONECTADO", "SIN RESPUESTA", "SIN_FIRMA", "AVISO", "NO_CONFIRMADA"):
        return p.warning
    return p.muted


def tint(color: str, alpha: int) -> str:
    c = color.lstrip("#")
    return f"rgba({int(c[0:2], 16)},{int(c[2:4], 16)},{int(c[4:6], 16)},{alpha})"


def qss(p: Palette, check_img: str = "", arrow_img: str = "") -> str:
    btn, btn_over = ("#E5EAF0", "#D9E0E8") if p.name == "light" else ("#333840", "#3F454E")
    check = f'image: url("{check_img}");' if check_img else "image: none;"
    arrow = f'image: url("{arrow_img}"); width: 14px; height: 14px;' if arrow_img else "image: none;"
    return f"""
* {{ outline: 0; }}
QWidget {{ color: {p.text}; font-size: 16px; }}
QMainWindow, QDialog, #PageRoot, QStackedWidget, QScrollArea, #ScrollContent {{ background: {p.bg}; }}
QScrollArea {{ border: none; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {p.surface}; color: {p.text}; border: 1px solid {p.border}; padding: 6px; }}

/* ---------- Barra superior ---------- */
#NavBar {{ background: {p.bg}; }}
#BackButton {{ background: transparent; border: none; color: {p.primary}; font-size: 18px; font-weight: 500;
    padding: 6px 10px 6px 2px; text-align: left; }}
#BackButton:hover {{ color: {p.primary_hover}; }}
#BackButton:focus {{ background: {p.surface2}; border-radius: 10px; }}
#BrandName {{ font-size: 21px; font-weight: 700; }}
#RoundButton {{ background: {p.surface}; border: none; border-radius: 20px; padding: 0; }}
#RoundButton:hover, #RoundButton:focus {{ background: {p.selection}; }}
#Pill {{ background: {p.surface}; border: none; border-radius: 20px; padding: 0 16px; color: {p.primary};
    font-size: 15px; font-weight: 600; }}
#Pill:hover, #Pill:focus {{ background: {p.selection}; }}
#Pill[hot="true"] {{ background: {p.primary}; color: #FFFFFF; }}
#LargeTitle {{ font-size: 27px; font-weight: 700; }}
#PageHint {{ color: {p.muted}; font-size: 16px; }}
#SectionTitle {{ font-size: 20px; font-weight: 700; }}
#SectionFooter {{ color: {p.muted}; font-size: 15px; }}

/* ---------- Tarjetas y filas ---------- */
#Card, #Group {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 18px; }}
#CardTitle {{ font-size: 18px; font-weight: 600; }}
#Row {{ background: transparent; border: none; }}
#Row[tap="true"]:hover, #Row[tap="true"]:focus {{ background: {p.surface2}; }}
#Row[pos="first"] {{ border-top-left-radius: 18px; border-top-right-radius: 18px; }}
#Row[pos="last"] {{ border-bottom-left-radius: 18px; border-bottom-right-radius: 18px; }}
#Row[pos="only"] {{ border-radius: 18px; }}
#RowTitle {{ font-size: 17px; font-weight: 500; }}
#RowSub {{ font-size: 15px; color: {p.muted}; }}
#RowValue {{ font-size: 16px; color: {p.muted}; }}
#Line {{ background: {p.border}; border: none; }}
#FieldLabel, #FormLabel {{ font-size: 16px; font-weight: 500; }}
#Muted, #StatLabel, #StatHint {{ color: {p.muted}; font-size: 15px; }}
#StatValue {{ font-size: 28px; font-weight: 700; }}
#BigStatus {{ font-size: 24px; font-weight: 700; }}
QLabel[tone="ok"], #RowValue[tone="ok"], #StatValue[tone="ok"], #RowTitle[tone="ok"] {{ color: {p.success}; font-weight: 600; }}
QLabel[tone="bad"], #RowValue[tone="bad"], #StatValue[tone="bad"], #RowTitle[tone="bad"] {{ color: {p.danger}; font-weight: 600; }}
QLabel[tone="warn"], #RowValue[tone="warn"], #StatValue[tone="warn"], #RowTitle[tone="warn"] {{ color: {p.warning}; font-weight: 600; }}
QLabel[tone="info"], #RowValue[tone="info"], #StatValue[tone="info"], #RowTitle[tone="info"] {{ color: {p.primary}; font-weight: 600; }}
QLabel[tone="muted"], #RowValue[tone="muted"], #StatValue[tone="muted"], #RowTitle[tone="muted"] {{ color: {p.muted}; }}
#Notice {{ border-radius: 16px; }}
#Notice[tone="ok"] {{ background: {tint(p.success, 24)}; }}
#Notice[tone="bad"] {{ background: {tint(p.danger, 24)}; }}
#Notice[tone="warn"] {{ background: {tint(p.warning, 26)}; }}
#Notice[tone="info"] {{ background: {tint(p.primary, 20)}; }}
#Badge {{ border-radius: 12px; padding: 4px 12px; font-size: 15px; font-weight: 600; }}
#Banner {{ border-radius: 14px; padding: 12px 16px; }}

/* ---------- Botones ---------- */
QPushButton {{ background: {btn}; color: {"#235E99" if p.name == "light" else "#8DBBEA"}; border: 2px solid transparent; border-radius: 13px;
    padding: 9px 16px; font-weight: 600; font-size: 16px; }}
QPushButton:hover {{ background: {btn_over}; }}
QPushButton:pressed {{ background: {p.border}; }}
QPushButton:focus {{ border-color: {tint(p.primary, 130)}; }}
QPushButton:disabled {{ color: {p.muted}; background: {p.surface2}; }}
QPushButton::menu-indicator {{ image: none; width: 0px; }}
QPushButton#Primary {{ background: {p.primary}; color: #FFFFFF; }}
QPushButton#Primary:hover {{ background: {p.primary_hover}; }}
QPushButton#Primary:focus {{ border-color: {p.accent}; }}
QPushButton#Primary:disabled {{ background: {p.surface2}; color: {p.muted}; }}
QPushButton#Danger {{ background: {tint(p.danger, 30)}; color: {p.danger}; }}
QPushButton#Danger:hover {{ background: {tint(p.danger, 60)}; }}
QPushButton#Danger:disabled {{ background: {p.surface2}; color: {p.muted}; }}
QPushButton#Ghost {{ background: transparent; }}
QPushButton#Ghost:hover {{ background: {p.surface2}; }}
QPushButton#Chip {{ background: {p.surface2}; color: {p.text}; border-radius: 17px; padding: 5px 14px; font-weight: 500; }}
QPushButton#Chip:hover {{ background: {p.selection}; }}

/* ---------- Campos ---------- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background: {p.surface2}; border: 2px solid transparent;
    border-radius: 12px; padding: 8px 12px; font-size: 17px; selection-background-color: {p.primary};
    selection-color: white; }}
QLineEdit, QSpinBox, QComboBox {{ min-height: 24px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {p.primary}; }}
QLineEdit[invalid="true"], QComboBox[invalid="true"] {{ border-color: {p.danger}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {p.muted}; }}
QComboBox QLineEdit {{ background: transparent; border: none; padding: 0; }}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox::down-arrow {{ {arrow} }}
QComboBox QAbstractItemView {{ background: {p.surface}; border: 1px solid {p.border}; padding: 4px;
    selection-background-color: {p.primary}; selection-color: #FFFFFF; }}
QComboBox QAbstractItemView::item {{ min-height: 36px; padding: 2px 8px; }}
QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 22px; height: 22px; border-radius: 11px; border: 2px solid {p.muted};
    background: transparent; }}
QCheckBox::indicator:checked {{ background: {p.primary}; border-color: {p.primary}; {check} }}

/* ---------- Tablas (compatibilidad) ---------- */
QTableWidget, QListWidget {{ background: {p.surface}; alternate-background-color: {p.surface2}; border: none;
    border-radius: 14px; gridline-color: transparent; selection-background-color: {p.selection};
    selection-color: {p.text}; }}
QHeaderView::section {{ background: {p.surface}; color: {p.muted}; border: none; padding: 8px 6px; font-weight: 600; }}

/* ---------- Desplazamiento ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border}; border-radius: 3px; min-width: 36px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- Hojas y avisos ---------- */
#Sheet {{ background: {p.bg}; border-radius: 24px; }}
#SheetTitle {{ font-size: 20px; font-weight: 700; }}
#SheetScroll, #SheetBody {{ background: transparent; border: none; }}
#CloseButton {{ background: {p.selection}; border: none; border-radius: 16px; padding: 0; }}
#CloseButton:hover, #CloseButton:focus {{ background: {p.border}; }}
#Toast {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 20px; }}
#Mono {{ font-family: "SF Mono", "Menlo", "Consolas", monospace; font-size: 14px; background: {p.surface};
    border-radius: 12px; }}
"""
