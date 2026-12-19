"""Offline packaged-runtime smoke check, using only public synthetic test keys."""
import json
import os
import tempfile
import traceback
from dataclasses import replace
from pathlib import Path


def run(report):
    checks = []
    try:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        if os.name == "nt":
            os.environ["QT_QPA_FONTDIR"] = str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts")
        from PySide6.QtWidgets import QApplication
        import qrcode
        import zxingcpp
        import cv2
        from .otp import Entry, parse_uri, parse_import
        from .vault import Vault, VaultError, unpack, read_bytes, wipe
        from .ui import Window, STYLE

        entry = Entry.make("Test", "Public RFC vector", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        assert entry.code(59) == "287082"
        checks.append("RFC6238 TOTP")
        qr = qrcode.make(entry.uri()).get_image().convert("RGB")
        decoded = zxingcpp.read_barcodes(qr)
        assert len(decoded) == 1 and parse_uri(decoded[0].text).fingerprint == entry.fingerprint
        checks.append("QR generation and decoding")
        import base64
        token = b"\x0a\x14" + b"12345678901234567890" + b"\x12\x06Public\x20\x01\x28\x01\x30\x02"
        payload = bytes([10, len(token)]) + token + b"\x10\x02\x18\x01\x20\x00\x28\x2a"
        part = parse_import("otpauth-migration://offline?data=" + base64.b64encode(payload).decode())
        assert len(part.entries) == 1 and part.entries[0].code(59) == "287082"
        checks.append("Google Authenticator version 2 migration")
        assert cv2.__version__
        checks.append("Camera runtime loaded")
        with tempfile.TemporaryDirectory(prefix="keylock-selftest-") as directory:
            path = Path(directory) / "vault.kvault"
            vault = Vault(path)
            vault.create("public selftest password")
            header = json.loads(read_bytes(path))
            assert header["version"] == 2 and header["kdf"]["memlimit"] == 256 * 1024**2
            assert header["kdf"]["opslimit"] == 3
            vault.merge([replace(entry, group="Тестовая группа")])
            vault.lock()
            try:
                vault.unlock("wrong public password")
                raise AssertionError("Incorrect password accepted")
            except VaultError:
                pass
            vault.unlock("public selftest password")
            assert vault.entries[0].code(59) == "287082" and vault.groups == ["Тестовая группа"]
            vault.lock()
            checks.append("Argon2id / AES-GCM vault roundtrip and password rejection")
            from .preferences import Preferences
            from .vault import canonical, b64, derive, AAD_PREFIX
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            # Produce an isolated fixture in the exact 1.1.4 format.
            legacy = Vault(path.parent / "legacy.kvault")
            legacy.salt = os.urandom(16)
            legacy.key = derive("public selftest password", legacy.salt, 1)
            legacy.entries = [entry]
            head = {"format":"keylock","version":1,"kdf":{"name":"argon2id","opslimit":3,
                    "memlimit":67108864,"salt":b64(legacy.salt)}}
            nonce = os.urandom(12)
            plain = canonical({"schema":1,"entries":[entry.to_dict()],"groups":["Empty"]})
            ciphertext = AESGCM(bytes(legacy.key)).encrypt(nonce, plain, AAD_PREFIX + canonical(head))
            legacy.path.write_bytes(canonical({**head,"nonce":b64(nonce),"ciphertext":b64(ciphertext)}))
            prefs = Preferences(legacy)
            prefs.dense = True
            prefs.favorites = {entry.id}
            prefs.save()
            legacy.lock()
            assert legacy.unlock("public selftest password")
            assert legacy.entries == [entry] and legacy.groups == ["Empty"]
            assert prefs.load() and prefs.favorites == {entry.id} and prefs.dense
            assert json.loads(read_bytes(legacy.path))["kdf"]["memlimit"] == 268435456
            legacy.lock()
            checks.append("First unlock upgrades a 64 MiB vault and encrypted preferences to 256 MiB")
            app = QApplication.instance() or QApplication([])
            app.setStyle("Fusion")
            app.setStyleSheet(STYLE)
            window = Window(path)
            sizes = {s.width() for s in window.windowIcon().availableSizes()}
            assert {16, 24, 32, 48, 256} <= sizes
            assert not window.brand_logo.pixmap().isNull() and not window.lock_symbol.pixmap().isNull()
            window.password.eye.click()
            assert window.password.eye.isChecked() and window.password.echoMode() == window.password.EchoMode.Normal
            window.password.clear()
            assert not window.password.eye.isChecked() and window.password.echoMode() == window.password.EchoMode.Password
            checks.append("Bundled chick icon and password visibility toggle")
            window.password.setText("public selftest password")
            window.unlock()
            assert len(window.cards) == 1
            from .i18n import save_language
            save_language(path,'en');window.rebuild_language()
            assert window.heading.full_text=='All accounts'
            assert window.password.placeholderText()=='Enter master password'
            save_language(path,'ru');window.rebuild_language()
            assert window.heading.full_text=='Все записи'
            checks.append('Bundled RU/EN catalog and live language switching')
            window.prefs.favorites.add(window.vault.entries[0].id)
            window.prefs.save()
            window.prefs.clear()
            assert window.prefs.load() and window.prefs.favorites
            window.select_entry(window.vault.entries[0].id)
            assert not hasattr(window, "detail")
            from .components import DetailPane
            detail = DetailPane(window)
            detail.bind(window.vault.entries[0])
            window.cards[0].tick(59)
            detail.tick(59)
            assert window.cards[0].code.text() == detail.code.text() == "287 082"
            extra=Entry.make('Another public test','example.invalid','JBSWY3DPEHPK3PXP')
            window.vault.merge([extra]);window.refresh()
            first,last=window.cards[0].entry.id,window.cards[-1].entry.id
            assert window.reorder_entry(last,first) and window.cards[0].entry.id==last
            window.select_all_visible();assert len(window.selected_ids)==2
            window.show();app.processEvents()
            focused=window.cards[0]
            assert callable(focused.window) and focused.window() is window
            focused.setFocus();app.processEvents();focused.repaint();app.processEvents()
            window.select_entry(focused.entry.id);app.processEvents()
            assert focused.selector.isChecked()==bool(focused.property('selected'))
            window.set_selection_mode(False)
            checks.append('Encrypted manual order, sorting, focused-card painting and bulk selection')
            from .dialogs import EntryDialog, ImportDialog, QRDialog
            add = EntryDialog(window, window.vault.groups)
            imported = ImportDialog(window, window.vault.groups)
            from PySide6.QtGui import QImage
            rgb=qr.tobytes()
            imported.read_image(QImage(rgb,qr.width,qr.height,qr.width*3,QImage.Format.Format_RGB888))
            assert imported.commit.isEnabled() and imported.collector.entries[0].fingerprint == entry.fingerprint
            checks.append("Synthetic QImage QR import through the screen and clipboard decoder")
            preview = QRDialog(window, entry)
            preview.show()
            app.processEvents()
            window.lock()
            assert not window.vault.unlocked and not window.cards
            assert detail.entry is None and not detail.code.text()
            assert preview.qr.pixmap().isNull()
            for dialog in (add, imported, preview):
                dialog.reject()
                dialog.deleteLater()
            window.close()
            app.processEvents()
            checks.append("Wide list, selected code, encrypted UI preferences, dialogs, QR cleanup and lock")
        Path(report).write_text(json.dumps({"ok": True, "checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0
    except Exception:
        Path(report).write_text(json.dumps({"ok": False, "checks": checks, "error": traceback.format_exc()}, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1
