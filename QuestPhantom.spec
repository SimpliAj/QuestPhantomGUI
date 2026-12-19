# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ['src\\main.py'],
    datas=[('logo.png', '.'), ('logo.ico', '.')] + collect_data_files('customtkinter'),
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name='QuestPhantom',
    console=False,
    icon='logo.ico',
    upx=False,
)
