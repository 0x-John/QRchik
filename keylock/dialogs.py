"""Unified local dialogs; existing vault / OTP contracts are preserved."""
from __future__ import annotations
from .i18n import tr, get_language
from .glass import GlassPanel
from .theme import TOKENS
from .typography import css
import io
import sys
from dataclasses import replace
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QEvent, QSize, QRect, QPoint
from PySide6.QtGui import QImage, QPixmap, QKeySequence, QPainter
from PySide6.QtWidgets import (QApplication, QDialog, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit,
    QComboBox, QSpinBox, QListWidget, QPlainTextEdit, QFileDialog, QFrame, QCheckBox, QProgressBar, QSizePolicy)
from .components import (Modal, Field, PasswordField, label, button, outline_icon,
    Select as QComboBox, NumberField as QSpinBox, CheckBox as QCheckBox, Switch)
from .otp import Entry, InputError, ImportCollector, decode_secret
from .vault import VaultError, password_policy, password_advice
from .preferences import AUTO_LOCK_OPTIONS,CLIPBOARD_OPTIONS
from .screen_qr import pick_region, MAX_PIXELS


class URIInput(QLineEdit):
    """Single-line URI control preserving the import handler's text contract."""
    def setPlainText(self,text):self.setText(text)
    def toPlainText(self):return self.text()


def group_combo(groups,current=""):
    combo=QComboBox();combo.addItem(tr('Без группы'),"")
    for group in groups:
        combo.addItem(group,group)
        combo.setItemData(combo.count()-1,group,Qt.ItemDataRole.ToolTipRole)
    combo.setCurrentIndex(max(0,combo.findData(current)))
    return combo


class PasswordDialog(Modal):
    def __init__(self,parent,title,description,confirm=False):
        super().__init__(parent,title,tr('ЗАЩИТА ХРАНИЛИЩА'),description,width=500)
        self.password=PasswordField(tr('Пароль от 12 символов') if confirm else tr('Мастер-пароль'))
        self.body.addWidget(Field(tr('Новый пароль') if confirm else tr('Мастер-пароль'),self.password))
        self.confirm=PasswordField(tr('Повторите пароль')) if confirm else None
        if self.confirm:
            self.advice=label("", "small", True)
            self.advice.setMinimumHeight(18)
            self.body.addWidget(self.advice)
            self.password.textChanged.connect(lambda text: self.advice.setText(tr(password_advice(text))))
            self.body.addWidget(Field(tr('Повторите пароль'),self.confirm))
        self.error=label("","error",True);self.error.hide();self.body.addWidget(self.error)
        self.footer.addWidget(button(tr('Отмена'),self.reject));self.submit_button=button(tr('Продолжить'),self.submit,"primary","arrow");self.footer.addWidget(self.submit_button)
        self.password.returnPressed.connect(self.submit)
        if self.confirm:self.confirm.returnPressed.connect(self.submit)
    def submit(self):
        if self.confirm:
            try:
                password_policy(self.password.text())
                if self.password.text()!=self.confirm.text():raise VaultError(tr('Пароли не совпадают.'))
            except VaultError as exc:self.error.setText(tr(str(exc)));self.error.show();return
        self.accept()
    def take(self):
        value=self.password.text();self.password.clear()
        if self.confirm:self.confirm.clear()
        return value
    def reject(self):
        self.password.clear()
        if self.confirm:self.confirm.clear()
        super().reject()


class EntryDialog(Modal):
    def __init__(self,parent,groups,entry=None,group=""):
        super().__init__(parent,tr('Изменить запись') if entry else tr('Добавить аутентификатор'),
                         tr('РЕДАКТИРОВАНИЕ') if entry else tr('НОВАЯ ЗАПИСЬ'),
                         "",width=640)
        self.entry=entry;self.result_entry=None
        self.issuer=QLineEdit();self.account=QLineEdit();self.issuer.setMaxLength(256);self.account.setMaxLength(256)
        self.issuer.setPlaceholderText(tr('Например, Google'));self.account.setPlaceholderText("name@example.com")
        self.group=group_combo(groups,entry.group if entry else group)
        grid=QGridLayout();grid.setHorizontalSpacing(18);grid.setVerticalSpacing(16);grid.setColumnStretch(0,1);grid.setColumnStretch(1,1)
        self.issuer_field=Field(tr('Название сервиса'),self.issuer);self.account_field=Field(tr('Аккаунт'),self.account)
        grid.addWidget(self.issuer_field,0,0);grid.addWidget(self.account_field,0,1)
        self.secret=None
        self.algorithm=QComboBox();self.algorithm.addItems(["SHA1","SHA256","SHA512"])
        self.digits=QComboBox();self.digits.addItems(["6","8"])
        self.period=QSpinBox();self.period.setRange(1,86400);self.period.setValue(30);self.period.setSuffix(tr(' с'))
        row=1
        if entry:
            self.issuer.setText(entry.issuer);self.account.setText(entry.account)
            self.algorithm.setCurrentText(entry.algorithm);self.digits.setCurrentText(str(entry.digits));self.period.setValue(entry.period)
            for control in (self.algorithm,self.digits,self.period):control.setEnabled(False)
        else:
            self.secret=PasswordField(tr('Введите или вставьте секретный ключ'),secret=True);self.secret.setMaxLength(2048)
            self.secret_field=Field(tr('Секретный ключ (Base32)'),self.secret);grid.addWidget(self.secret_field,row,0,1,2);row+=1
        grid.addWidget(Field(tr('Группа'),self.group),row,0);grid.addWidget(Field(tr('Алгоритм'),self.algorithm),row,1);row+=1
        grid.addWidget(Field(tr('Количество цифр'),self.digits),row,0);grid.addWidget(Field(tr('Период обновления'),self.period),row,1)
        self.body.addLayout(grid)
        self.body.addWidget(label(tr('Ключ хранится зашифрованным на этом ПК.') if not entry else tr('Ключ и параметры кода при редактировании не изменяются.'),"accent",True))
        self.error=self.issuer_field.error
        self.footer.addWidget(button(tr('Отмена'),self.reject));self.save_button=button(tr('Сохранить запись'),self.submit,"primary","check");self.footer.addWidget(self.save_button)
        for control in (self.issuer,self.account,self.secret):
            if control is not None:control.textChanged.connect(self.update_validity);control.returnPressed.connect(self.submit)
        self.algorithm.currentTextChanged.connect(self.update_validity);self.digits.currentTextChanged.connect(self.update_validity);self.period.valueChanged.connect(self.update_validity)
        self.update_validity()
    def candidate(self):
        if self.entry:return replace(self.entry,issuer=self.issuer.text().strip(),account=self.account.text().strip(),group=self.group.currentData()).validated()
        result=Entry.make(self.issuer.text(),self.account.text(),self.secret.text(),self.algorithm.currentText(),int(self.digits.currentText()),self.period.value())
        return replace(result,group=self.group.currentData())
    def update_validity(self,*args,submitted=False):
        message=""
        try:self.candidate()
        except InputError as exc:message=tr(str(exc))
        self.save_button.setEnabled(not message)
        # Entry.make checks Base32 first. Report each error once at its source.
        field=self.issuer_field
        if message and any(ord(c)<32 for c in self.account.text().strip()):field=self.account_field
        if message and self.secret:
            try:decode_secret(self.secret.text())
            except InputError:field=self.secret_field
        show=bool(message and (submitted or self.error.text()))
        for item in (self.issuer_field,self.account_field,getattr(self,'secret_field',None)):
            if item:item.set_error(message if show and field is item else "")
        self.error=field.error
        if show and self.isVisible():
            self.fit_content()
            if submitted:field.control.setFocus()
            self.scroller.ensureWidgetVisible(field,0,10)
    def submit(self):
        try:
            result=self.candidate();self.result_entry=result
            if self.secret:self.secret.clear()
            self.accept()
        except InputError:self.update_validity(submitted=True)
    def reject(self):
        if self.secret:self.secret.clear()
        self.result_entry=None;self.entry=None;super().reject()


class CameraPreview(QLabel):
    """Keep the incoming frame's pixel dimensions out of the dialog layout."""
    def __init__(self):
        super().__init__(tr('Открытие камеры…'))
        self.setObjectName("muted")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image = QImage()

    def sizeHint(self):
        return QSize(360, 280)

    def minimumSizeHint(self):
        return QSize(0, self.fontMetrics().height())

    def set_frame(self, image):
        self.image = image
        self.update()

    def clear(self):
        self.set_frame(QImage())
        super().clear()

    def frame_rect(self):
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(QPoint(), size)
        target.moveCenter(self.rect().center())
        return target

    def paintEvent(self, event):
        if self.image.isNull():
            return super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.frame_rect(), self.image)
        painter.end()


class CameraDialog(Modal):
    def __init__(self,parent,on_scan):
        super().__init__(parent,tr('Сканирование QR-кода'),tr('ДОБАВЛЕНИЕ'),tr('Покажите QR-код в камеру компьютера.'),width=680,scrollable=False)
        self.on_scan=on_scan;self.capture=None;self.previous=set()
        self.body.setAlignment(Qt.AlignmentFlag(0))
        self.body.setContentsMargins(24, 4, 24, 16)
        self.body.setSpacing(12)
        self.preview=CameraPreview()
        self.body.addWidget(self.preview,1)
        self.status=label(tr('Изображение обрабатывается только на этом ПК.'),"small",True);self.body.addWidget(self.status)
        self.footer.addWidget(button(tr('Готово'),self.accept,"primary"))
        self.timer=QTimer(self);self.timer.timeout.connect(self.frame);QTimer.singleShot(100,self.start)
    def start(self):
        import cv2
        if not self.isVisible():return
        self.capture=cv2.VideoCapture(0,cv2.CAP_DSHOW if sys.platform=="win32" else cv2.CAP_ANY)
        if not self.capture.isOpened():
            self.preview.clear()
            self.status.setText(tr('Камера недоступна. Проверьте разрешения Windows или импортируйте изображение QR-кода.'))
            return
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH,960);self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT,720);self.timer.start(140)
    def frame(self):
        import cv2
        import zxingcpp
        ok,frame=self.capture.read()
        if not ok:self.status.setText(tr('Не удалось получить изображение камеры.'));return
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB);img=QImage(rgb.data,rgb.shape[1],rgb.shape[0],rgb.strides[0],QImage.Format.Format_RGB888).copy()
        self.preview.set_frame(img)
        for result in zxingcpp.read_barcodes(rgb,formats=zxingcpp.BarcodeFormat.QRCode):
            if result.text in self.previous:continue
            try:message=self.on_scan(result.text);self.previous.add(result.text);self.status.setText(message)
            except (InputError,VaultError) as exc:self.status.setText(tr(str(exc)))
    def done(self,result):
        self.timer.stop()
        if self.capture:self.capture.release();self.capture=None
        self.previous.clear();self.preview.clear();super().done(result)


class ImportDialog(Modal):
    def __init__(self,parent,groups,group="",service=False):
        super().__init__(parent,tr('Добавить по QR-коду') if service else tr('Перенос кодов с телефона'),tr('НОВАЯ ЗАПИСЬ') if service else tr('ИМПОРТ'),
                         "",width=680)
        self.manual_requested=False
        self.collector=ImportCollector();self.result_entries=[]
        self.setAcceptDrops(True)
        sources=QGridLayout();sources.setSpacing(10)
        self.screen_button=button(tr('Выделить на экране'),self.from_screen,"sourceButton","screen")
        self.clipboard_button=button(tr('Вставить из буфера  ·  Ctrl+V'),self.from_clipboard,"sourceButton","clipboard")
        self.file_button=button(tr('Открыть изображения QR'),self.image,"sourceButton","image")
        self.camera_button=button(tr('Сканировать камерой'),self.camera,"sourceButton","camera")
        for i,control in enumerate((self.screen_button,self.clipboard_button,self.file_button,self.camera_button)):
            sources.addWidget(control,i//2,i%2)
        sources.setColumnStretch(0,1);sources.setColumnStretch(1,1)
        self.body.addLayout(sources)
        self.body.addWidget(label(tr('Можно перетащить файлы сюда. Для переноса из Google Authenticator добавьте все QR серии.'),"small",True))
        summary=GlassPanel();summary.setObjectName("summary");box=QVBoxLayout(summary);box.setContentsMargins(15,14,15,14);box.setSpacing(10)
        summary.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Maximum);box.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.status=label(tr('Нет прочитанных QR-кодов.'),None,True);box.addWidget(self.status)
        self.batch_progress=QProgressBar();self.batch_progress.setTextVisible(False);self.batch_progress.setFixedHeight(3);self.batch_progress.setRange(0,1);self.batch_progress.setValue(0);box.addWidget(self.batch_progress)
        self.preview=QListWidget();self.preview.setObjectName("previewList");self.preview.setMinimumHeight(60);self.preview.setMaximumHeight(94);self.preview.hide();box.addWidget(self.preview)
        self.body.addWidget(summary)
        row=QHBoxLayout();row.setSpacing(16)
        self.text=URIInput();self.text.setMaxLength(128*1024);self.text.setPlaceholderText("otpauth://…" if service else "otpauth-migration://…")
        self.text.setAcceptDrops(False)
        read=self.text.addAction(outline_icon("arrow"),QLineEdit.ActionPosition.TrailingPosition);read.setToolTip(tr('Прочитать ссылку'));read.triggered.connect(self.paste);self.text.returnPressed.connect(self.paste)
        row.addWidget(Field(tr('Вставить ссылку вручную'),self.text),3);self.group=group_combo(groups,group);row.addWidget(Field(tr('Добавить в группу'),self.group),2);self.body.addLayout(row)
        self.allow_partial=QCheckBox(tr('Импортировать только записи из прочитанных QR'));self.allow_partial.hide();self.allow_partial.toggled.connect(self.update_commit);self.body.addWidget(self.allow_partial)
        self.partial_note=label(tr('Перенесутся только показанные записи. Другие QR можно добавить позже.'),"small",True);self.partial_note.hide();self.body.addWidget(self.partial_note)
        self.error=label("","error",True);self.error.hide();self.body.addWidget(self.error)
        self.body.addWidget(label(tr('QR обрабатываются только на этом ПК.'),"accent"))
        if service:
            self.manual_button=button(tr('Ввести ключ вручную'),self.request_manual,"quiet","edit");self.footer.insertWidget(0,self.manual_button)
        self.footer.addWidget(button(tr('Отмена'),self.reject));self.commit=button(tr('Добавить') if service else tr('Импортировать'),self.submit,"primary","check");self.commit.setEnabled(False);self.footer.addWidget(self.commit)
        self.service=service
        self.preview.setAcceptDrops(False)
        self.text.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (obj is getattr(self, "text", None) and event.type()==QEvent.Type.KeyPress
                and event.matches(QKeySequence.StandardKey.Paste)):
            if not event.isAutoRepeat():
                self.from_clipboard(editing=True)
            return True
        return super().eventFilter(obj,event)

    def keyPressEvent(self,event):
        if event.matches(QKeySequence.StandardKey.Paste):
            if not event.isAutoRepeat():
                self.from_clipboard()
            event.accept()
            return
        super().keyPressEvent(event)

    def show_problem(self,message):
        self.error.setText(message)
        self.error.show()
        if self.isVisible():
            self.fit_content()
            self.scroller.ensureWidgetVisible(self.error,0,8)

    def from_clipboard(self,checked=False,*,editing=False):
        if not self.isVisible():return
        clipboard=QApplication.clipboard()
        data=clipboard.mimeData()
        if data and data.hasImage():
            self.read_image(clipboard.image())
            return
        if data and data.hasText():
            text=data.text()
            if text.strip().lower().startswith(('otpauth://','otpauth-migration://')):
                self.read_link(text)
                return
            if editing:
                self.text.insert(text)
                return
        self.show_problem(tr('Скопируйте изображение QR-кода или ссылку otpauth.'))

    def from_screen(self):
        if not self.isVisible():return
        try:
            image=pick_region(self)
        except ValueError:
            self.show_problem(tr('Максимальное разрешение изображения — 25 мегапикселей.'))
            return
        except RuntimeError:
            image=QImage()
        if image is None or not self.isVisible():return
        if image.isNull():
            self.show_problem(tr('Не удалось прочитать область экрана. Попробуйте ещё раз.'))
            return
        self.read_image(image)

    def read_image(self,image):
        if image.isNull():
            self.show_problem(tr('Не удалось прочитать изображение QR-кода.'))
            return
        if image.width()*image.height()>MAX_PIXELS:
            self.show_problem(tr('Максимальное разрешение изображения — 25 мегапикселей.'))
            return
        try:
            if image.hasAlphaChannel():
                rgb=QImage(image.size(),QImage.Format.Format_RGB32)
                rgb.fill(Qt.GlobalColor.white)
                painter=QPainter(rgb)
                painter.drawImage(rgb.rect(),image)
                painter.end()
            else:
                rgb=image.convertToFormat(QImage.Format.Format_RGB32)
            self.decode_qr(rgb)
        except InputError as exc:
            self.show_problem(tr(str(exc)))
        except (ValueError,RuntimeError,TypeError):
            self.show_problem(tr('Не удалось прочитать изображение QR-кода.'))

    def decode_qr(self,image):
        import zxingcpp
        results=zxingcpp.read_barcodes(image,formats=zxingcpp.BarcodeFormat.QRCode)
        if not results:
            raise InputError(tr('QR-код не найден. Попробуйте захватить его целиком с небольшим отступом.'))
        errors=[]
        for result in results:
            try:self.scan(result.text)
            except InputError as exc:errors.append(exc)
        if errors:raise errors[0]

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self,event):
        data=event.mimeData()
        if data.hasUrls():
            urls=data.urls()
            paths=[Path(u.toLocalFile()) for u in urls if u.isLocalFile() and not u.host()]
            if (not paths or len(paths)!=len(urls) or
                any(not p.is_absolute() or p.drive.startswith("\\") or
                    p.suffix.lower() not in ('.png','.jpg','.jpeg','.bmp','.webp') for p in paths)):
                self.show_problem(tr('Перетащите изображения с локального диска.'))
                return
            self.read_files(paths)
        elif data.hasImage():
            image=data.imageData()
            self.read_image(image.toImage() if isinstance(image,QPixmap) else QImage(image))
        else:return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def request_manual(self):
        self.manual_requested=True;self.reject()
    def scan(self,text):
        arrived,total=self.collector.add(text);self.text.clear();self.error.clear();self.error.hide();self.preview.clear()
        entries=self.collector.available_entries
        for entry in entries:
            parts=[entry.issuer,entry.account] if entry.issuer and entry.account and entry.issuer!=entry.account else [entry.issuer or entry.account]
            self.preview.addItem('  ·  '.join(parts))
        self.preview.setFixedHeight(52 if len(entries)==1 else 94)
        self.preview.show();self.batch_progress.setRange(0,total);self.batch_progress.setValue(arrived)
        incomplete=arrived<total;self.allow_partial.setVisible(incomplete);self.partial_note.setVisible(incomplete)
        if not incomplete:self.allow_partial.setChecked(False)
        self.update_commit()
        message=tr('Прочитано QR-кодов: {0} из {1}. Записей: {2}.', arrived, total, len(entries))
        self.status.setText(message);self.commit.setText(f'{tr('Добавить') if self.service else tr('Импортировать')} ({len(entries)})')
        if self.isVisible():self.fit_content()
        return message
    def update_commit(self):
        complete=self.collector.identity is not None and len(self.collector.parts)==self.collector.identity[2]
        self.commit.setEnabled(complete or (bool(self.collector.parts) and self.allow_partial.isChecked()))
    def paste(self):
        self.read_link(self.text.toPlainText())
    def read_link(self,text):
        try:self.scan(text.strip())
        except InputError as exc:self.show_problem(tr(str(exc)))
        except ValueError:self.show_problem(tr('Нужен otpauth://totp/. Счётчиковые HOTP-коды не поддерживаются.'))
    def image(self):
        paths,_=QFileDialog.getOpenFileNames(self,tr('Выберите одно или несколько изображений QR'),"",tr('Изображения (*.png *.jpg *.jpeg *.bmp *.webp)'))
        vault=getattr(self.parentWidget(),'vault',None)
        if vault is None or vault.unlocked:
            self.read_files(paths)
    def read_files(self,paths):
        if not paths:return
        if len(paths)>100:self.show_problem(tr('Выберите не более 100 изображений за один раз.'));return
        from PIL import Image
        failures=[]
        for path in paths:
            try:
                if Path(path).stat().st_size>25*1024*1024:raise InputError(tr('Изображение слишком большое: максимум 25 МБ.'))
                with Image.open(path) as source:
                    if source.width*source.height>MAX_PIXELS:raise InputError(tr('Максимальное разрешение изображения — 25 мегапикселей.'))
                    self.decode_qr(source.convert("RGB"))
            except (OSError,ValueError,RuntimeError,Image.DecompressionBombError) as exc:failures.append(tr(str(exc)) if isinstance(exc,InputError) else tr('Не удалось прочитать изображение QR-кода.'))
        if failures:self.show_problem((tr('Не обработано изображений: {0}. ', len(failures)) if len(paths)>1 else "")+failures[0])
    def camera(self):
        dialog=CameraDialog(self,self.scan);dialog.exec();dialog.deleteLater()
    def submit(self):
        try:
            entries=self.collector.available_entries if self.allow_partial.isChecked() else self.collector.entries
            self.result_entries=[replace(e,group=self.group.currentData()) for e in entries];self.text.clear();self.collector=ImportCollector();self.accept()
        except InputError as exc:self.error.setText(tr(str(exc)));self.error.show()
    def reject(self):
        self.text.clear();self.preview.clear();self.collector=ImportCollector();self.result_entries=[];super().reject()


class QRDialog(Modal):
    def __init__(self,parent,entry):
        if parent is not None and hasattr(parent,"vault") and not parent.vault.unlocked:raise VaultError(tr('Хранилище заблокировано.'))
        super().__init__(parent,tr('Экспорт в QR-код'),tr('ПЕРЕНОС НА ТЕЛЕФОН'),f"{entry.issuer or tr('Сервис')} · {entry.account}",width=490)
        import qrcode
        self.body.addWidget(label(tr('В Google Authenticator: + → Сканировать QR-код.'),"small",True))
        buf=io.BytesIO();qrcode.make(entry.uri(),box_size=8,border=4).save(buf,format="PNG");pixmap=QPixmap();pixmap.loadFromData(buf.getvalue())
        self.qr=label();self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter);self.qr.setPixmap(pixmap.scaled(300,300,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.FastTransformation));self.body.addWidget(self.qr)
        self.body.addWidget(label(tr('QR содержит секретный ключ. Сканируйте только своим устройством и не передавайте изображение другим людям.'),"accent",True))
        self.body.addWidget(label(tr('Предпросмотр закроется через 90 секунд. Группы через QR не переносятся.'),"small",True))
        self.footer.addWidget(button(tr('Закрыть'),self.accept,"primary"))
        self.expiry=QTimer(self);self.expiry.setSingleShot(True);self.expiry.timeout.connect(self.reject);self.expiry.start(90000)
    def done(self,result):
        self.expiry.stop();self.qr.clear();super().done(result)


class SettingsDialog(Modal):
    def __init__(self,parent,dense=False,auto_lock_seconds=120,clipboard_seconds=15):
        super().__init__(parent,tr('Настройки'),width=520)
        self.body.setSpacing(12)
        self.body.setContentsMargins(24,6,24,16)
        section=GlassPanel();section.setObjectName("settingsSection");row=QHBoxLayout(section);row.setContentsMargins(16,15,16,15);row.setSpacing(18)
        titles=QVBoxLayout();titles.setSpacing(5);titles.addWidget(label(tr('Плотный список'),"settingsTitle"));titles.addWidget(label(tr('Больше записей на экране'),"small"));row.addLayout(titles,1)
        self.dense=Switch();self.dense.setChecked(dense);row.addWidget(self.dense);self.body.addWidget(section)
        self.language=QComboBox();self.language.addItem('Русский','ru');self.language.addItem('English','en')
        self.language.setCurrentIndex(self.language.findData(get_language()));self.language.setAccessibleName(tr('Язык / Language'))
        language_row=QHBoxLayout();language_row.addWidget(label(tr('Язык / Language'),'muted'),1)
        self.language.setFixedWidth(176);language_row.addWidget(self.language);self.body.addLayout(language_row)
        self.change_password_requested=False
        self.body.addWidget(label(tr('ЗАЩИТА'),"eyebrow"))
        self.auto_lock=QComboBox();self.auto_lock.setAccessibleName(tr('Автоблокировка после бездействия'))
        for seconds in AUTO_LOCK_OPTIONS:
            self.auto_lock.addItem({0:tr('Не блокировать'),30:tr('30 секунд'),60:tr('1 минута'),120:tr('2 минуты'),300:tr('5 минут'),600:tr('10 минут'),900:tr('15 минут'),1800:tr('30 минут')}[seconds],seconds)
        self.auto_lock.setCurrentIndex(self.auto_lock.findData(auto_lock_seconds))
        self.clipboard_timeout=QComboBox();self.clipboard_timeout.setAccessibleName(tr('Очистка буфера обмена'))
        for seconds in CLIPBOARD_OPTIONS:self.clipboard_timeout.addItem(tr('{0} секунд', seconds),seconds)
        self.clipboard_timeout.setCurrentIndex(self.clipboard_timeout.findData(clipboard_seconds))
        for title,control in ((tr('Автоблокировка'),self.auto_lock),(tr('Очистка буфера обмена'),self.clipboard_timeout)):
            row=QHBoxLayout();row.addWidget(label(title,"muted"),1);control.setFixedWidth(176);row.addWidget(control);self.body.addLayout(row)
        self.change_password_button=button(tr('Изменить мастер-пароль'),self.request_password_change,None,"lock")
        self.body.addWidget(self.change_password_button)
        rule=QFrame();rule.setObjectName("rule");rule.setFixedHeight(1);self.body.addWidget(rule)
        self.body.addWidget(label(tr('ГОРЯЧИЕ КЛАВИШИ'),"eyebrow"))
        grid=QGridLayout();grid.setHorizontalSpacing(18);grid.setVerticalSpacing(8)
        for index,(title,key) in enumerate(((tr('Поиск'),"Ctrl+K / Ctrl+F"),(tr('Выбрать запись'),"↑ / ↓"),(tr('Скопировать код'),"Enter"),(tr('Заблокировать'),"Ctrl+L"))):
            grid.addWidget(label(title,"muted"),index,0);grid.addWidget(label(key,"shortcutKey"),index,1,Qt.AlignmentFlag.AlignRight)
        self.body.addLayout(grid)
        self.body.addWidget(label(tr('Избранное и недавние сохраняются локально в зашифрованных настройках и не входят в резервную копию ключей.'),"small",True))
        self.footer.addWidget(button(tr('Отмена'),self.reject));self.footer.addWidget(button(tr('Сохранить'),self.accept,"primary"))

    def request_password_change(self):
        self.change_password_requested=True;self.accept()


class GroupDialog(Modal):
    def __init__(self,parent,current=""):
        super().__init__(parent,tr('Переименовать группу') if current else tr('Новая группа'),tr('ГРУППЫ'),width=440)
        self.name=QLineEdit(current);self.name.setMaxLength(64);self.name.setPlaceholderText(tr('Например, Работа'))
        self.body.addWidget(Field(tr('Название группы'),self.name));self.error=label("","error",True);self.body.addWidget(self.error)
        self.footer.addWidget(button(tr('Отмена'),self.reject));self.save_button=button(tr('Сохранить'),self.submit,"primary","check");self.footer.addWidget(self.save_button)
        self.name.textChanged.connect(lambda text:self.save_button.setEnabled(bool(text.strip())));self.save_button.setEnabled(bool(current));self.name.returnPressed.connect(self.submit)
    def submit(self):
        name=self.name.text().strip()
        if not name or len(name)>64 or any(ord(c)<32 for c in name):self.error.setText(tr('Укажите название от 1 до 64 символов.'));return
        self.accept()
