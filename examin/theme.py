"""Colors, fonts and appearance settings for Examin.

Each color is a (light mode, dark mode) pair so it changes automatically with the theme.
"""
import os
import sys
import tkinter.font as tkfont

import customtkinter as ctk

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(BASE_DIR, "assets")

# ---- Brand colors
PURPLE = "#7C3AED"
PURPLE_HOVER = "#6D28D9"
BLUE = "#3B82F6"
BLUE_HOVER = "#2563EB"
HEADER_BG = "#0A0A22"       # app header bar (dark in both themes so the logo stays visible)
HEADER_LINE = "#4C3BD6"

# ---- Page colors
BG = ("#F2F3FA", "#0A0A1F")
CARD = ("#FFFFFF", "#14142B")
CARD_ALT = ("#F6F6FD", "#1B1B38")
SIDEBAR = ("#FFFFFF", "#101026")
BORDER = ("#DFE0F0", "#2B2B52")
TEXT = ("#17173A", "#F0F0FF")
MUTED = ("#62628A", "#A3A3CC")
ROW_A = ("#FFFFFF", "#14142B")
ROW_B = ("#F5F5FC", "#191935")
HEAD_ROW = ("#ECEBFB", "#23234A")
INPUT_BG = ("#FFFFFF", "#0F0F26")

GREEN = ("#15803D", "#4ADE80")
GREEN_BG = ("#DCFCE7", "#12351F")
YELLOW = ("#B45309", "#FBBF24")
YELLOW_BG = ("#FEF3C7", "#3A2E0B")
RED = ("#B91C1C", "#F87171")
RED_BG = ("#FEE2E2", "#3D1414")
BLUE_BG = ("#DBEAFE", "#14264A")
PURPLE_BG = ("#EDE9FE", "#2A1F55")

# ---- Fonts
_FAMILIES = ["Segoe UI", "SF Pro Text", "Helvetica Neue", "Roboto", "Ubuntu", "DejaVu Sans", "Arial"]
FAMILY = "TkDefaultFont"
_cache = {}


def init_fonts():
    """Called after the main window exists; picks the first available font."""
    global FAMILY
    available = {f.lower(): f for f in tkfont.families()}
    for fam in _FAMILIES:
        if fam.lower() in available:
            FAMILY = available[fam.lower()]
            break
    _cache.clear()


def font(size=15, bold=False):
    key = (size, bold)
    if key not in _cache:
        _cache[key] = ctk.CTkFont(family=FAMILY, size=size, weight="bold" if bold else "normal")
    return _cache[key]


def grade_colors(avg20):
    """Performance color for a score out of 20: green > 14, yellow > 8 up to 14, red 8 or less."""
    if avg20 is None:
        return MUTED, CARD_ALT
    if avg20 > 14:
        return GREEN, GREEN_BG
    if avg20 > 8:
        return YELLOW, YELLOW_BG
    return RED, RED_BG
