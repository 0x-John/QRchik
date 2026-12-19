"""Opt-in, ephemeral public-data demo. Does not discover or open existing vaults."""
from __future__ import annotations
import sys,base64,hashlib,tempfile
from pathlib import Path
from dataclasses import replace
from PySide6.QtWidgets import QApplication
from .typography import load_fonts
from .ui import Window,STYLE,icon
from .otp import Entry
from .vault import Vault

DEMO_PASSWORD="Keylock demo preview 2026"

def demo_entries():
    return [replace(Entry.make(service,account,base64.b32encode(hashlib.sha256(("PUBLIC KEYLOCK GLASS DEMO "+service).encode()).digest()[:20]).decode()),group=group)
        for service,account,group in [
            ("Cloudflare","team@example.com","Работа"),("GitHub","alex.dev","Работа"),
            ("Google","alex@example.com","Личное"),("Демо Банк","Личный кабинет","Финансы"),
            ("Telegram","user@example.com","Личное"),("AWS","dev@example.com","Работа")]]

class DemoWindow(Window):
    def show_lock(self):
        super().show_lock()
        self.lock_description.setText("Это демо с вымышленными записями. Пароль: "+DEMO_PASSWORD)

def run():
    app=QApplication(sys.argv);app.setApplicationName("QRchik Demo")
    app.setOrganizationName("QRchik");app.setStyle("Fusion");load_fonts()
    app.setStyleSheet(STYLE);app.setWindowIcon(icon())
    with tempfile.TemporaryDirectory(prefix="Keylock-Glass-Demo-") as directory:
        path=Path(directory)/"demo.kvault";vault=Vault(path);vault.create(DEMO_PASSWORD)
        entries=demo_entries();vault.save(entries,["Личное","Работа","Финансы"]);vault.lock()
        window=DemoWindow(path);window.password.setText(DEMO_PASSWORD);window.unlock()
        window.prefs.favorites={entries[1].id,entries[2].id};window.prefs.save();window.refresh()
        window.setWindowTitle("КуАрчик — демо с вымышленными записями")
        window.titlebar.title.setText("КуАрчик · Демо")
        window.notice.setText("Демо: изменения удаляются при закрытии. Не добавляйте настоящие ключи.")
        window.show();result=app.exec();window.vault.lock()
    return result
