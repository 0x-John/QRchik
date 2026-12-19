from __future__ import annotations
from .i18n import tr, get_language, load_language, save_language
from .glass import GlassPanel, GlassCanvas, AmbientBackdrop
import sys
import time
import uuid
import json
from dataclasses import replace
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QEvent, QLockFile, QAbstractNativeEventFilter, QMimeData
from PySide6.QtGui import QIcon, QShortcut, QKeySequence, QDrag
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QLineEdit, QStackedWidget, QListWidget, QListWidgetItem,
    QScrollArea, QDialog, QFileDialog, QMessageBox, QMenu, QSizePolicy)
from . import __version__
from .theme import STYLE, TOKENS
from .typography import load_fonts
from .hints import handle_hint
from .preferences import Preferences
from .chrome import TitleBar, resize_hit
from .components import (label, button, PasswordField, Field, Modal, IconButton,
    outline_icon, AccountRow, DetailPane, GroupDelegate, ElidedLabel, MessageBox as QMessageBox,
    GlassMenu as QMenu, SearchField)
from .components import Select,CheckBox
from .collection import AccountList,ENTRY_MIME,sorted_entries,moved_order
from .dialogs import PasswordDialog, EntryDialog, CameraDialog, ImportDialog, QRDialog, GroupDialog, SettingsDialog, group_combo
from .otp import Entry, InputError, ImportCollector
from .vault import Vault, VaultError, unpack, read_bytes, wipe, password_advice
from .windows import private_clipboard, clipboard_sequence, register_session_notifications, unregister_session_notifications

password_field=PasswordField
CodeCard=AccountRow


def icon():
    root=Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
    return QIcon(str(root/'assets/keylock.ico'))


class NativeEvents(QAbstractNativeEventFilter):
    def __init__(self, window):
        super().__init__()
        self.window = window

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            hit=resize_hit(self.window,msg)
            if hit is not None:return True,hit
            if (msg.message == 0x02B1 and msg.wParam in (3, 4, 6, 7)) or (msg.message == 0x218 and msg.wParam in (4, 7, 18)):
                self.window.lock()
        return False, 0


class Window(QMainWindow):
    def __init__(self, vault_path):
        super().__init__()
        load_fonts()
        load_language(vault_path)
        self.vault = Vault(vault_path)
        self.prefs = Preferences(self.vault)
        self.quick_filter = "all"
        self.cards = []
        self.empty_state=None
        self.current_group = None
        self.selected_id = None
        self.selected_ids=set();self.selection_mode=False;self.selection_anchor=None
        self.selection_context=None;self.drag_token=uuid.uuid4().hex
        self.detail_dialog = None
        self.last_activity = time.monotonic()
        self.last_wall = time.time()
        self.last_tick = time.monotonic()
        self.clipboard_id = None
        self.clipboard_deadline = 0
        self.clipboard_copied_at=0
        self.failures = 0
        self.blocked_until = 0
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(tr('КуАрчик — ваши коды 2FA · {0}', __version__))
        self.setWindowIcon(icon())
        available=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1400,max(760,available.width()-40)),min(860,max(420,available.height()-48)))
        self.setMinimumSize(760, 420)
        self.build_interface()
        self.show_lock()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        self.active_hint = None
        QApplication.instance().installEventFilter(self)
        self.native_events = NativeEvents(self)
        QApplication.instance().installNativeEventFilter(self.native_events)
        register_session_notifications(int(self.winId()))
        self.shortcut_lock = QShortcut(QKeySequence("Ctrl+L"), self, activated=self.lock)
        self.shortcut_lock.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_search = QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda:self.search.setFocus())
        self.shortcut_palette = QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda:self.search.setFocus())
        self.shortcut_escape = QShortcut(QKeySequence("Escape"), self, activated=self.escape_main)
        self.shortcut_all=QShortcut(QKeySequence('Ctrl+A'),self,activated=self.select_all_shortcut)

    def build_interface(self):
        self.stack = QStackedWidget()
        self.chrome_root=QWidget();self.chrome_root.setObjectName("chromeRoot")
        self.ambient_backdrop=AmbientBackdrop(self.chrome_root);self.ambient_backdrop.lower();self.ambient_backdrop.show()
        chrome_layout=QVBoxLayout(self.chrome_root);chrome_layout.setContentsMargins(0,0,0,0);chrome_layout.setSpacing(0)
        self.titlebar=TitleBar(self);chrome_layout.addWidget(self.titlebar);chrome_layout.addWidget(self.stack,1)
        self.setCentralWidget(self.chrome_root)
        self.build_lock_page()
        self.build_home()

    def rebuild_language(self):
        """Recreate presentation only; preserve the unlocked vault and user selection."""
        query=self.search.text();scroll=self.scroll.verticalScrollBar().value()
        self.groups.blockSignals(True);self.search.blockSignals(True)
        self.scroll.verticalScrollBar().blockSignals(True)
        self.toast_timer.stop();self.toast_timer.deleteLater();self.toast.hide();self.toast.deleteLater()
        self.clear_cards()
        previous=self.takeCentralWidget()
        self.build_interface()
        previous.hide();previous.deleteLater()
        self.setWindowTitle(tr('КуАрчик — ваши коды 2FA · {0}',__version__))
        QApplication.setApplicationDisplayName(tr('КуАрчик'))
        if self.vault.unlocked:
            self.search.blockSignals(True);self.search.setText(query);self.search.blockSignals(False)
            self.stack.setCurrentIndex(1);self.refresh()
            QTimer.singleShot(0,lambda:self.scroll.verticalScrollBar().setValue(scroll))
            self.search.setFocus()
        else:self.show_lock()

    def build_lock_page(self):
        page=QWidget();page.setObjectName("lockCanvas")
        outer=QVBoxLayout(page);outer.setContentsMargins(20,16,20,16)
        self.lock_outer=outer;self.lock_page=page;outer.addStretch()
        card=GlassPanel("frosted",24);self.lock_card=card;card.setObjectName("setupCard");card.setFixedWidth(520)
        form=QVBoxLayout(card);form.setContentsMargins(40,40,40,40);form.setSpacing(20)
        symbol=label();self.lock_symbol=symbol;symbol.setObjectName("lockSymbol");symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        form.addWidget(symbol,0,Qt.AlignmentFlag.AlignHCenter)
        self.lock_title=label("","hero",True);self.lock_title.setAlignment(Qt.AlignmentFlag.AlignCenter);form.addWidget(self.lock_title)
        self.lock_description=label("","muted",True);self.lock_description.setObjectName("lockDescription");self.lock_description.setStyleSheet(f'color:{TOKENS["muted"]};');self.lock_description.setAlignment(Qt.AlignmentFlag.AlignCenter);form.addWidget(self.lock_description)
        self.password=PasswordField(tr('Введите мастер-пароль'));self.confirm=PasswordField(tr('Повторите мастер-пароль'))
        self.password.setFixedHeight(56);self.confirm.setFixedHeight(56)
        self.password.setObjectName("masterPassword")
        self.password_field=Field(tr('Мастер-пароль'),self.password);self.confirm_field=Field(tr('Повторите пароль'),self.confirm)
        self.password.textChanged.connect(self.setup_advice)
        form.addWidget(self.password_field);form.addWidget(self.confirm_field)
        self.lock_error=label("","error",True);self.lock_error.hide();form.addWidget(self.lock_error)
        self.unlock_button=button("",self.unlock,"primary","arrow");self.unlock_button.setFixedHeight(50);form.addWidget(self.unlock_button)
        self.recover_button=button(tr('Восстановить резервную копию'),self.restore_at_setup,"quiet");form.addWidget(self.recover_button)
        self.lock_foot=label(tr('Все данные остаются зашифрованными'),"small");self.lock_foot.setAlignment(Qt.AlignmentFlag.AlignCenter);form.addWidget(self.lock_foot)
        outer.addWidget(card,0,Qt.AlignmentFlag.AlignHCenter);outer.addStretch()
        self.password.returnPressed.connect(self.unlock);self.confirm.returnPressed.connect(self.unlock)
        self.stack.addWidget(page)

    def build_home(self):
        page=QWidget();page.setObjectName("root");outer=QHBoxLayout(page);self.home_layout=outer;outer.setContentsMargins(16,0,16,16);outer.setSpacing(14)
        self.sidebar=GlassPanel("sidebar",24);self.sidebar.setObjectName("sidebar");self.sidebar.setFixedWidth(228)
        side=QVBoxLayout(self.sidebar);self.side_layout=side;side.setContentsMargins(16,24,16,18);side.setSpacing(12)
        brand=QHBoxLayout();brand.setSpacing(12);logo=label();self.brand_logo=logo;brand.addWidget(logo)
        names=QVBoxLayout();names.setSpacing(3);names.addWidget(label(tr('КуАрчик'),"brand"));self.brand_subtitle=ElidedLabel(tr('Коды всегда под рукой'),"small");names.addWidget(self.brand_subtitle);brand.addLayout(names,1);side.addLayout(brand)
        self.groups=QListWidget();self.groups.setItemDelegate(GroupDelegate(self.groups));self.groups.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.groups.setMouseTracking(True)
        self.groups.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.groups.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.groups.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.groups.setMinimumHeight(130)
        self.groups.currentItemChanged.connect(self.group_selected);self.groups.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.groups.customContextMenuRequested.connect(self.group_menu)
        self.groups.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);side.addWidget(self.groups,1)
        self.side_actions=[]
        self.side_commands=QVBoxLayout()
        self.side_commands.setContentsMargins(0,0,0,0)
        side.addLayout(self.side_commands)
        for title,callback,glyph in ((tr('Создать группу'),self.add_group,"plus"),(tr('Резервные копии'),self.backup_menu,"shield"),(tr('Настройки'),self.settings,"settings")):
            action=button(title,callback,"quiet",glyph);self.side_actions.append(action);self.side_commands.addWidget(action)
        self.lock_action=button(tr('Заблокировать   Ctrl+L'),self.lock,None,"lock");side.addWidget(self.lock_action);outer.addWidget(self.sidebar)
        self.list_pane=GlassCanvas();self.list_pane.setObjectName("listPane");self.list_pane.setMinimumWidth(480)
        # Keep the status fill and scrollbar inside the glass panel's hairline.
        content=QVBoxLayout(self.list_pane);content.setContentsMargins(1,1,1,1);content.setSpacing(0)
        self.list_header=QWidget();head=QVBoxLayout(self.list_header);head.setContentsMargins(32,28,32,18);head.setSpacing(16)
        row=QHBoxLayout();titles=QVBoxLayout();titles.setSpacing(5);self.heading=ElidedLabel(tr('Все записи'),"mainHeading");titles.addWidget(self.heading)
        self.subtitle=label("","muted");titles.addWidget(self.subtitle);row.addLayout(titles,1)
        add=button(tr('Добавить'),self.add_entry,"primary","plus");add.setFixedSize(138,44);row.addWidget(add);head.addLayout(row)
        self.search=SearchField();self.search.setAccessibleName(tr('Поиск записей'));self.search.setClearButtonEnabled(True)
        self.search.addAction(outline_icon("search"),QLineEdit.ActionPosition.LeadingPosition);self.search.textChanged.connect(self.render_cards);self.search.returnPressed.connect(self.copy_selected);head.addWidget(self.search)
        self.collection_tools=QStackedWidget();self.collection_tools.setFixedHeight(40)
        normal=QWidget();tools=QHBoxLayout(normal);tools.setContentsMargins(0,0,0,0);tools.setSpacing(10)
        self.select_button=button(tr('Выбрать'),lambda:self.set_selection_mode(True),None,'select');self.select_button.setProperty('compact',True);self.select_button.setFixedHeight(36);tools.addWidget(self.select_button);tools.addStretch()
        self.sort_label=label(tr('Сортировка'),'muted');tools.addWidget(self.sort_label)
        self.sort_control=Select();self.sort_control.setAccessibleName(tr('Сортировка записей'));self.sort_control.setFixedWidth(220);self.sort_control.setFixedHeight(36)
        self.sort_control.setObjectName('sortControl');self.sort_control.currentIndexChanged.connect(self.change_sort);tools.addWidget(self.sort_control)
        bulk=QWidget();bar=QHBoxLayout(bulk);bar.setContentsMargins(0,0,0,0);bar.setSpacing(10)
        self.select_all=CheckBox();self.select_all.setTristate(True);self.select_all.setAccessibleName(tr('Выбрать все видимые записи'));self.select_all.setFixedWidth(26)
        self.select_all.clicked.connect(lambda:self.select_all_visible(not self.all_visible_selected()))
        bar.addWidget(self.select_all);self.selection_count=label('','muted');bar.addWidget(self.selection_count,1)
        self.bulk_move=button(tr('В группу'),self.move_selected,None,'folder');self.bulk_delete=button(tr('Удалить'),self.delete_selected,'danger','trash')
        for control in (self.bulk_move,self.bulk_delete):control.setProperty('compact',True);control.setFixedHeight(36);bar.addWidget(control)
        self.cancel_selection=IconButton('close',tr('Отменить выделение'),lambda:self.set_selection_mode(False),32);bar.addWidget(self.cancel_selection)
        self.collection_tools.addWidget(normal);self.collection_tools.addWidget(bulk);head.addWidget(self.collection_tools)
        content.addWidget(self.list_header)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_viewport=self.scroll.viewport()
        self.list_widget=AccountList(self);self.list_layout=QVBoxLayout(self.list_widget);self.list_layout.setContentsMargins(24,0,24,18);self.list_layout.setSpacing(6);self.scroll.setWidget(self.list_widget);content.addWidget(self.scroll,1)
        self.scroll.verticalScrollBar().valueChanged.connect(lambda _:self.tick_visible_cards(time.time()))
        foot=QWidget();self.status_bar=foot;foot.setObjectName("statusBar");footrow=QHBoxLayout(foot);footrow.setContentsMargins(32,12,24,12)
        self.notice=ElidedLabel(tr('Коды обновляются автоматически'),"small");footrow.addWidget(self.notice,1);self.keyboard_hint=label(tr('↑ ↓ Выбрать   Enter Копировать'),"small");footrow.addWidget(self.keyboard_hint);content.addWidget(foot)
        outer.addWidget(self.list_pane,1);self.stack.addWidget(page)
        self.toast=GlassPanel("frosted",18,self);self.toast.setObjectName("toast");toastrow=QHBoxLayout(self.toast);toastrow.setContentsMargins(14,10,14,10)
        self.toast_text=label(tr('Код скопирован'));toastrow.addWidget(self.toast_text);self.toast.hide();self.toast_timer=QTimer(self);self.toast_timer.setSingleShot(True);self.toast_timer.timeout.connect(self.toast.hide)

    def update_responsive(self):
        narrow=self.width()<1050;short=self.height()<700;compact=self.height()<560
        squared=self.isMaximized() or self.isFullScreen()
        self.titlebar.layout().setContentsMargins(14,0,0 if squared else 10,0)
        # The title bar supplies the top inset; panels keep their side/bottom gutter.
        self.home_layout.setContentsMargins(16,0,16,16)
        self.home_layout.setSpacing(14)
        for panel in (self.sidebar,self.list_pane):
            radius=24
            if panel.radius!=radius:panel.radius=radius;panel.setProperty("cornerRadius",radius)
        self.sidebar.setFixedWidth(250 if not narrow else 224)
        self.lock_action.setText(tr('Заблокировать') if narrow else tr('Заблокировать   Ctrl+L'))
        self.side_layout.setContentsMargins(12 if narrow else 16,12 if short else 24,12 if narrow else 16,12 if short else 18)
        self.side_layout.setSpacing(5 if short else 10)
        self.brand_subtitle.setVisible(not narrow and not short)
        logo_size=38 if short else 48 if narrow else 56
        self.brand_logo.setFixedSize(logo_size,logo_size)
        self.brand_logo.setPixmap(self.windowIcon().pixmap(self.brand_logo.size(),self.devicePixelRatioF()))
        if bool(self.groups.property("compact"))!=short:self.groups.setProperty("compact",short);self.groups.doItemsLayout()
        self.groups.setMinimumHeight(102 if short else 130)
        self.side_commands.setSpacing(3 if short else 4)
        for action in self.side_actions:
            action.setFixedHeight(30 if compact else 32 if short else 36)
        self.lock_action.setStyleSheet("padding:4px 10px;min-height:0px;" if short else "")
        self.lock_action.setFixedHeight(30 if compact else 34 if short else 42)
        self.keyboard_hint.setVisible(bool(self.cards) and not narrow and not short)
        self.sort_label.setVisible(not narrow)
        self.status_bar.setFixedHeight(32 if short else 40)
        self.status_bar.layout().setContentsMargins(20 if narrow else 32,6,20 if narrow else 24,6)
        self.ambient_backdrop.setGeometry(self.chrome_root.rect());self.ambient_backdrop.lower()
        self.ambient_backdrop.configure(self.vault.unlocked,self.sidebar.width(),squared)
        self.titlebar.update()
        self.list_header.layout().setContentsMargins(20 if narrow else 32,12 if short else 24,20 if narrow else 32,12 if short else 18)
        self.list_header.layout().setSpacing(10 if short else 16)
        inset=20 if narrow else 32
        scrollbar=self.scroll.verticalScrollBar()
        right=inset-(scrollbar.sizeHint().width() if scrollbar.isVisible() else 0)
        self.list_layout.setContentsMargins(inset,2,right,12 if compact else 24)
        if self.empty_state is not None:
            layout=self.empty_state.layout()
            layout.setContentsMargins(6 if narrow else 8,10 if compact else 32,12,8 if compact else 24)
            layout.setSpacing(10 if compact else 16)
        for card in self.cards:card.configure(self.prefs.dense,self.list_pane.width())
        column=max((card.otp_width for card in self.cards),default=0)
        for card in self.cards:card.otp.setFixedWidth(column)
        self.update_lock_layout()

    def update_lock_layout(self):
        if not hasattr(self,"lock_card"):return
        compact=self.height()<650;tiny=self.height()<520;exists=self.vault.path.exists()
        self.lock_outer.setContentsMargins(16,8 if compact else 16,16,8 if compact else 16)
        self.lock_card.setFixedWidth(min(520,self.width()-48))
        form=self.lock_card.layout();form.setContentsMargins(*( (24,18,24,18) if compact else (40,40,40,40)))
        form.setSpacing(8 if tiny else 12 if compact else 20)
        self.lock_symbol.setVisible(not tiny);self.lock_symbol.setFixedSize(48 if compact else 84,48 if compact else 84)
        self.lock_symbol.setPixmap(self.windowIcon().pixmap(self.lock_symbol.size(),self.devicePixelRatioF()))
        self.lock_description.setVisible(not exists or not compact)
        self.lock_foot.hide();self.password_field.caption.setVisible(not exists and not compact);self.confirm_field.caption.setVisible(not compact)
        for control in (self.password,self.confirm):
            control.setStyleSheet("padding:8px 13px;min-height:0px;" if compact else "")
            control.setFixedHeight(42 if compact else 56)
        self.unlock_button.setFixedHeight(42 if compact else 50)
        self.recover_button.setStyleSheet("padding:4px 10px;min-height:0px;" if compact else "")
        self.recover_button.setFixedHeight(30 if compact else 42)
        self.lock_card.setMinimumHeight(0);self.lock_card.setMaximumHeight(16777215);form.invalidate();form.activate()
        natural=max(form.minimumSize().height(),form.heightForWidth(self.lock_card.width()) if form.hasHeightForWidth() else form.sizeHint().height())
        self.lock_card.setFixedHeight(natural)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"list_pane"):self.update_responsive()

    def select_entry(self,entry_id,modifiers=Qt.KeyboardModifier.NoModifier):
        if not self.vault.unlocked:return
        if not any(e.id==entry_id for e in self.vault.entries):return
        self.selected_id=entry_id
        if self.selection_mode or modifiers & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier):
            self.selection_mode=True
            ids=[c.entry.id for c in self.cards if c.entry]
            if modifiers & Qt.KeyboardModifier.ShiftModifier and self.selection_anchor in ids:
                a,b=sorted((ids.index(self.selection_anchor),ids.index(entry_id)));self.selected_ids.update(ids[a:b+1])
            else:
                if entry_id in self.selected_ids:self.selected_ids.remove(entry_id)
                else:self.selected_ids.add(entry_id)
                self.selection_anchor=entry_id
            self.update_selection_ui()
        else:
            self.selection_anchor=entry_id
            for card in self.cards:card.set_selected(card.entry is not None and card.entry.id==entry_id)

    def open_details(self,entry_id):
        if not self.vault.unlocked or self.detail_dialog is not None:return
        entry=next((e for e in self.vault.entries if e.id==entry_id),None)
        if entry is None:return
        self.select_entry(entry_id)
        dialog=Modal(self,tr('Детали записи'),tr('АККАУНТ'),width=580,scrollable=False);dialog.body.setContentsMargins(0,0,0,0)
        dialog.panel=DetailPane(self);dialog.panel.bind(entry);dialog.panel.set_compact(self.height()<640);dialog.body.addWidget(dialog.panel)
        dialog.footer.addWidget(button(tr('Закрыть'),dialog.reject));self.detail_dialog=dialog
        dialog.exec();dialog.panel.clear();dialog.deleteLater();self.detail_dialog=None

    def move_selection(self,delta):
        if not self.vault.unlocked or not self.cards:return
        ids=[card.entry.id for card in self.cards]
        index=ids.index(self.selected_id) if self.selected_id in ids else -1
        index=max(0,min(len(ids)-1,index+delta))
        if not self.selection_mode:self.select_entry(ids[index])
        else:self.selected_id=ids[index]
        if self.selection_mode or not self.search.hasFocus():
            self.cards[index].setFocus(Qt.FocusReason.TabFocusReason)
        self.scroll.ensureWidgetVisible(self.cards[index])

    def copy_selected(self):
        if not self.vault.unlocked or self.selection_mode:return
        entry=next((card.entry for card in self.cards if card.entry.id==self.selected_id),None)
        if entry:self.copy_code(entry)

    def escape_main(self):
        if self.detail_dialog is not None:self.detail_dialog.reject()
        elif self.selection_mode:self.set_selection_mode(False)
        elif self.vault.unlocked:self.search.clear();self.search.setFocus()

    def sort_scope(self):return 'group' if self.current_group is not None else self.quick_filter

    def sync_sort_control(self):
        mode=self.prefs.sort_modes[self.sort_scope()];control=self.sort_control
        control.blockSignals(True);control.clear()
        choices=[('name_asc',tr('По имени: А → Я')),('name_desc',tr('По имени: Я → А')),('newest',tr('Сначала новые')),('oldest',tr('Сначала старые')),('manual',tr('Вручную'))]
        if self.quick_filter=='recent':choices.insert(0,('used',tr('Недавно использованные')))
        for key,title in choices:control.addItem(title,key)
        control.setCurrentIndex(control.findData(mode));control.blockSignals(False)

    def change_sort(self,*args):
        if not self.vault.unlocked:return
        mode=self.sort_control.currentData()
        if mode is None:return
        scope=self.sort_scope();previous=self.prefs.sort_modes[scope];self.prefs.sort_modes[scope]=mode
        if not self.save_preferences():self.prefs.sort_modes[scope]=previous
        self.render_cards()
        if self.prefs.sort_modes[scope]=='manual':self.notice.setText(tr('Перетаскивайте записи мышью, чтобы изменить порядок.'))

    def set_selection_mode(self,enabled):
        if not self.vault.unlocked:return
        self.selection_mode=bool(enabled)
        if not enabled:self.selected_ids.clear();self.selection_anchor=None
        self.update_selection_ui()
        if enabled and self.cards:
            current=next((card for card in self.cards if card.entry.id==self.selected_id),self.cards[0])
            if not self.scroll.viewport().rect().intersects(current.geometry().translated(self.list_widget.pos())):
                current=next((card for card in self.cards if card.y()+self.list_widget.y()>=0),current)
            self.selected_id=current.entry.id
            current.setFocus(Qt.FocusReason.TabFocusReason)
        elif not enabled and self.select_button.isEnabled():
            self.select_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def all_visible_selected(self):
        ids={c.entry.id for c in self.cards if c.entry}
        return bool(ids) and ids<=self.selected_ids

    def select_all_shortcut(self):
        if self.vault.unlocked and self.cards and QApplication.activeModalWidget() is None and not isinstance(QApplication.focusWidget(),QLineEdit):self.select_all_visible(True)

    def select_all_visible(self,checked=True):
        if not self.vault.unlocked:return
        self.selection_mode=True;self.selected_ids={c.entry.id for c in self.cards if c.entry} if checked else set();self.update_selection_ui()

    def update_selection_ui(self):
        self.collection_tools.setCurrentIndex(1 if self.selection_mode else 0)
        self.keyboard_hint.setText(tr('Пробел Выбрать   Esc Выйти') if self.selection_mode else tr('↑ ↓ Выбрать   Enter Копировать'))
        self.select_button.setEnabled(bool(self.cards))
        self.sort_control.setEnabled(bool(self.cards))
        self.selection_count.setText(tr('Выбрано: {0}',len(self.selected_ids)))
        self.select_all.blockSignals(True)
        self.select_all.setCheckState(Qt.CheckState.Checked if self.all_visible_selected() else Qt.CheckState.PartiallyChecked if self.selected_ids else Qt.CheckState.Unchecked)
        self.select_all.blockSignals(False);self.select_all.setEnabled(bool(self.cards))
        for action in (self.bulk_move,self.bulk_delete):action.setEnabled(bool(self.selected_ids))
        for card in self.cards:
            if card.entry:card.set_bulk_state(self.selection_mode,card.entry.id in self.selected_ids)

    def chosen_ids(self):return self.selected_ids & {c.entry.id for c in self.cards if c.entry}

    def delete_selected(self):
        if not self.vault.unlocked:return
        chosen=self.chosen_ids()
        if not chosen:return
        answer=QMessageBox.question(self,tr('Удалить выбранные записи?'),tr('Удалить записи ({0}) с ПК? Убедитесь, что они доступны на телефоне или в резервной копии.',len(chosen)))
        if answer!=QMessageBox.StandardButton.Yes or not self.vault.unlocked:return
        try:self.vault.save([e for e in self.vault.entries if e.id not in chosen])
        except (OSError,VaultError,InputError) as exc:self.error(tr(str(exc)));return
        self.prefs.favorites.difference_update(chosen)
        self.prefs.recent={i:t for i,t in self.prefs.recent.items() if i not in chosen};self.prefs.order=[i for i in self.prefs.order if i not in chosen]
        self.save_preferences();self.selected_ids.clear();self.selection_mode=False;self.refresh()
        self.notice.setText(tr('Удалено записей: {0}.',len(chosen)))

    def move_selected(self):
        if not self.vault.unlocked:return
        chosen=self.chosen_ids()
        if not chosen:return
        dialog=Modal(self,tr('Переместить выбранные записи'),width=440,scrollable=False)
        combo=group_combo(self.vault.groups);dialog.body.addWidget(Field(tr('Группа'),combo));dialog.body.addWidget(label(tr('Выбрано: {0}',len(chosen)),'muted'))
        dialog.footer.addWidget(button(tr('Отмена'),dialog.reject));dialog.footer.addWidget(button(tr('Переместить'),dialog.accept,'primary','folder'))
        accepted=dialog.exec()==QDialog.DialogCode.Accepted;group=combo.currentData();dialog.deleteLater()
        if not accepted or not self.vault.unlocked:return
        try:self.vault.save([replace(e,group=group) if e.id in chosen else e for e in self.vault.entries])
        except (OSError,VaultError,InputError) as exc:self.error(tr(str(exc)));return
        self.selected_ids.clear();self.selection_mode=False;self.refresh();self.notice.setText(tr('Перемещено записей: {0}.',len(chosen)))

    def start_entry_drag(self,entry_id,source):
        if not self.vault.unlocked or self.selection_mode or not any(c.entry and c.entry.id==entry_id for c in self.cards):return
        mime=QMimeData();mime.setData(ENTRY_MIME,json.dumps({'id':entry_id,'token':self.drag_token}).encode())
        drag=QDrag(source);drag.setMimeData(mime);drag.setPixmap(outline_icon('sort',TOKENS['focus'],28).pixmap(28,28))
        drag.exec(Qt.DropAction.MoveAction)
        self.list_widget.clear_drag()

    def reorder_entry(self,source_id,before_id):
        if not self.vault.unlocked or self.selection_mode:return False
        order=moved_order([e.id for e in self.vault.entries],self.prefs.order,[c.entry.id for c in self.cards if c.entry],source_id,before_id)
        if order is None:return False
        scope=self.sort_scope();old_order=self.prefs.order;old_sort=self.prefs.sort_modes[scope]
        self.prefs.order=order;self.prefs.sort_modes[scope]='manual'
        if not self.save_preferences():self.prefs.order=old_order;self.prefs.sort_modes[scope]=old_sort;return False
        self.selected_id=source_id;scroll=self.scroll.verticalScrollBar().value();self.render_cards()
        self.scroll.verticalScrollBar().setValue(scroll)
        self.notice.setText(tr('Порядок сохранён. Сортировка: вручную.'));return True

    def filter_selected(self,key):
        if not self.vault.unlocked:return
        if key not in ("all","favorites","recent"):return
        self.quick_filter=key;self.current_group=None;self.refresh()

    def save_preferences(self):
        try:self.prefs.save();return True
        except (OSError,VaultError):
            self.notice.setText(tr('Не удалось сохранить настройки интерфейса. Ключи и коды доступны.'));return False

    def toggle_favorite(self,entry):
        if not self.vault.unlocked:return
        if entry.id in self.prefs.favorites:self.prefs.favorites.remove(entry.id)
        else:self.prefs.favorites.add(entry.id)
        self.save_preferences();self.refresh()

    def settings(self):
        if not self.vault.unlocked:return
        dialog=SettingsDialog(self,self.prefs.dense,self.prefs.auto_lock_seconds,self.prefs.clipboard_seconds)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.vault.unlocked:
            previous=(self.prefs.dense,self.prefs.auto_lock_seconds,self.prefs.clipboard_seconds)
            self.prefs.dense=dialog.dense.isChecked();self.prefs.auto_lock_seconds=dialog.auto_lock.currentData();self.prefs.clipboard_seconds=dialog.clipboard_timeout.currentData()
            if not self.save_preferences():self.prefs.dense,self.prefs.auto_lock_seconds,self.prefs.clipboard_seconds=previous
            if self.clipboard_id is not None:self.clipboard_deadline=self.clipboard_copied_at+self.prefs.clipboard_seconds
            requested_language=dialog.language.currentData()
            if requested_language!=get_language():
                try:save_language(self.vault.path,requested_language)
                except OSError:self.error(tr('Не удалось сохранить язык. Проверьте доступ к папке данных.'))
                else:self.rebuild_language()
            self.refresh()
        change_password=dialog.change_password_requested and self.vault.unlocked
        dialog.deleteLater()
        if change_password:self.change_password()

    def show_toast(self,message):
        self.toast_text.setText(message);self.toast.adjustSize();self.toast.move(max(12,self.width()-self.toast.width()-24),self.height()-self.toast.height()-22);self.toast.show();self.toast.raise_();self.toast_timer.start(2200)

    def setup_advice(self, text):
        if self.confirm_field.isHidden():
            return
        advice = tr(password_advice(text))
        self.lock_description.setText(advice or tr('Пароль от 12 символов защитит ваши ключи. Забытый пароль восстановить нельзя.'))
        self.update_lock_layout()

    def show_lock(self):
        exists=self.vault.path.exists()
        self.lock_title.setText(tr('Хранилище заблокировано') if exists else tr('Создайте мастер-пароль'))
        self.lock_description.setText(tr('Введите мастер-пароль, чтобы продолжить') if exists else tr('Пароль от 12 символов защитит ваши ключи. Забытый пароль восстановить нельзя.'))
        self.password_field.caption.setVisible(not exists);self.lock_foot.setVisible(not exists)
        self.confirm_field.setVisible(not exists);self.recover_button.setVisible(not exists)
        self.unlock_button.setText(tr('Разблокировать') if exists else tr('Создать хранилище'))
        self.lock_error.clear();self.lock_error.hide()
        self.password.clear();self.confirm.clear();self.stack.setCurrentIndex(0);self.password.setFocus();self.titlebar.update()
        self.update_responsive()

    def unlock(self):
        if time.monotonic() < self.blocked_until or self.vault.unlocked:
            return
        password = self.password.text()
        upgraded = False
        title = self.unlock_button.text()
        self.unlock_button.setText(tr('Проверка…'))
        self.unlock_button.repaint()
        try:
            if not self.vault.path.exists():
                if password != self.confirm.text():
                    raise VaultError(tr('Пароли не совпадают.'))
                self.vault.create(password)
            else:
                upgraded = self.vault.unlock(password)
            preferences_ok=self.prefs.load()
            self.password.clear()
            self.confirm.clear()
            self.lock_error.clear()
            self.lock_error.hide()
            self.failures = 0
            self.last_activity = time.monotonic()
            self.quick_filter="all"
            self.search.clear()
            self.current_group = None
            self.refresh()
            self.stack.setCurrentIndex(1)
            self.titlebar.update()
            self.search.setFocus()
            if not preferences_ok:self.notice.setText(tr('Настройки интерфейса не прочитаны. Коды доступны; избранное и недавние сброшены.'))
            elif upgraded:self.notice.setText(tr('Защита обновлена. Сохраните новую резервную копию.'))
        except (VaultError, OSError) as exc:
            self.failures += 1
            self.blocked_until = time.monotonic() + min(30, 2 ** max(0, self.failures - 2))
            self.password.clear()
            self.confirm.clear()
            self.lock_error.setText(tr(str(exc)) if isinstance(exc, VaultError) else tr('Не удалось прочитать или записать хранилище. Проверьте доступ к папке приложения.'))
            self.lock_error.show()
        finally:
            password = None
            self.unlock_button.setText(title)
            if not self.vault.unlocked:self.update_lock_layout()

    def lock(self):
        if self.active_hint is not None:
            self.active_hint.dismiss()
            self.active_hint = None
        if not self.vault.unlocked and self.stack.currentIndex()==0:
            return
        for control in self.findChildren(Select):
            if control.view().isVisible():control.hidePopup()
        for menu in self.findChildren(QMenu):menu.close()
        for dialog in reversed(self.findChildren(QDialog)):
            if dialog.isVisible():
                dialog.reject()
        for panel in self.findChildren(GlassPanel):panel.clear_backdrop()
        QDrag.cancel();self.list_widget.clear_drag();self.drag_token=uuid.uuid4().hex
        self.selected_ids.clear();self.selection_mode=False;self.selection_anchor=None;self.selection_context=None
        self.update_selection_ui()
        self.clear_clipboard()
        self.selected_id = None
        self.toast.hide()
        self.toast_timer.stop()
        for pane in self.findChildren(DetailPane):
            pane.clear()
        for card in self.cards:
            card.clear()
        self.vault.lock()
        self.prefs.clear()
        self.quick_filter="all"
        self.current_group = None
        self.clear_cards()
        self.groups.clear()
        self.search.clear()
        self.notice.setText(tr('Коды совпадают с телефоном при одинаковых ключах и точном времени.'))
        self.show_lock()

    def eventFilter(self, obj, event):
        if self.active_hint is not None or event.type()==QEvent.Type.ToolTip:
            if handle_hint(self,obj,event):return True
        if event.type() in (QEvent.Type.Leave,QEvent.Type.HoverMove,QEvent.Type.MouseButtonRelease) and obj is self.groups.viewport():
            obj.update()
        if event.type()==QEvent.Type.Resize and obj in (getattr(self,'chrome_root',None),getattr(self,'list_pane',None),getattr(self,'list_viewport',None)) and hasattr(self,'list_pane'):
            if not getattr(self,'_responsive_queued',False):
                self._responsive_queued=True;QTimer.singleShot(0,self.finish_responsive)
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel, QEvent.Type.TouchBegin):
            self.last_activity = time.monotonic()
        if event.type()==QEvent.Type.KeyPress and obj is self.search and self.vault.unlocked and QApplication.activeModalWidget() is None:
            if event.key() in (Qt.Key.Key_Up,Qt.Key.Key_Down):
                self.move_selection(1 if event.key()==Qt.Key.Key_Down else -1);return True
        return False

    def finish_responsive(self):
        self._responsive_queued=False;self.update_responsive()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            self.lock()
        if hasattr(self,"titlebar"):self.titlebar.maximize.update()
        if hasattr(self,"list_pane") and event.type() in (QEvent.Type.WindowStateChange,QEvent.Type.DevicePixelRatioChange):self.update_responsive()
        super().changeEvent(event)

    def tick(self):
        now, wall = time.monotonic(), time.time()
        if self.clipboard_id is not None and now >= self.clipboard_deadline:
            self.clear_clipboard()
        # Wall clock gaps catch sleep even on platforms whose monotonic clock pauses.
        if self.vault.unlocked and ((self.prefs.auto_lock_seconds>0 and now - self.last_activity >= self.prefs.auto_lock_seconds) or now - self.last_tick > 10 or abs((wall - self.last_wall) - (now - self.last_tick)) > 10):
            self.lock()
        self.last_tick, self.last_wall = now, wall
        if self.vault.unlocked:
            try:
                self.tick_visible_cards(wall)
                if self.detail_dialog is not None:
                    self.detail_dialog.panel.tick(wall)
            except InputError:
                self.lock()
                self.lock_error.setText(tr('Проверьте дату и время Windows.'))
                self.lock_error.show()
        self.unlock_button.setEnabled(now >= self.blocked_until)

    def tick_visible_cards(self,wall):
        if not self.vault.unlocked:return
        top=-self.list_widget.y();bottom=top+self.scroll.viewport().height()
        for card in self.cards:
            if card.y()+card.height()>=top and card.y()<=bottom:card.tick(wall)

    def clear_clipboard(self):
        if self.clipboard_id is not None:
            if sys.platform != "win32" or clipboard_sequence() == self.clipboard_id:
                QApplication.clipboard().clear()
            self.clipboard_id = None

    def copy_code(self, entry):
        if not self.vault.unlocked:
            return
        try:
            text = entry.code()
            if not private_clipboard(text, int(self.winId())):
                QApplication.clipboard().setText(text)
            self.clipboard_id = clipboard_sequence()
            self.clipboard_copied_at=time.monotonic();self.clipboard_deadline=self.clipboard_copied_at+self.prefs.clipboard_seconds
            self.prefs.recent[entry.id]=int(time.time()*1000)
            self.prefs.recent=dict(sorted(self.prefs.recent.items(),key=lambda item:item[1],reverse=True)[:20])
            self.save_preferences()
            for card in self.cards:
                if card.entry is not None and card.entry.id==entry.id:card.mark_copied()
            self.refresh_navigation()
            self.show_toast(tr('Код скопирован · буфер очистится через {0} с', self.prefs.clipboard_seconds))
        except (OSError, InputError) as exc:
            self.error(tr(str(exc)))

    def error(self, message):
        QMessageBox.warning(self, tr('КуАрчик'), message)

    def perform(self, callback):
        if not self.vault.unlocked:
            return
        try:
            result = callback()
            self.refresh()
            return result
        except (VaultError, InputError, OSError) as exc:
            self.error(tr(str(exc)) if not isinstance(exc, OSError) else tr('Не удалось записать файл. Проверьте права и свободное место.'))

    def refresh(self):
        if not self.vault.unlocked:return
        if self.current_group and self.current_group not in self.vault.groups:self.current_group=None
        self.refresh_navigation();self.render_cards()
        if self.detail_dialog is not None and self.detail_dialog.panel.entry is not None:
            current=next((e for e in self.vault.entries if e.id==self.detail_dialog.panel.entry.id),None)
            if current:self.detail_dialog.panel.bind(current)
            else:self.detail_dialog.panel.clear();self.detail_dialog.reject()

    def refresh_navigation(self):
        if not self.vault.unlocked:return
        self.groups.blockSignals(True);self.groups.clear()
        known={e.id for e in self.vault.entries}
        rows=[(tr('Все записи'),None,"all",len(known)),(tr('Избранные'),None,"favorites",len(self.prefs.favorites & known)),
              (tr('Недавние'),None,"recent",len(set(self.prefs.recent) & known)),(tr('ГРУППЫ'),None,"heading",None),
              (tr('Без группы'),"","group",sum(not e.group for e in self.vault.entries))]
        rows += [(group,group,"group",sum(e.group==group for e in self.vault.entries)) for group in self.vault.groups]
        selected=None
        for title,group,kind,count in rows:
            item=QListWidgetItem(title);item.setData(Qt.ItemDataRole.UserRole,group);item.setData(Qt.ItemDataRole.UserRole+1,count);item.setData(Qt.ItemDataRole.UserRole+2,kind)
            if kind=="heading":item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.groups.addItem(item)
            if (kind=="group" and group==self.current_group) or (self.current_group is None and kind==(self.quick_filter if self.quick_filter in ("favorites","recent") else "all")):selected=item
        self.groups.setCurrentItem(selected or self.groups.item(0));self.groups.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.groups.blockSignals(False)

    def group_selected(self,current,previous):
        if not current:return
        self.groups.viewport().update()
        kind=current.data(Qt.ItemDataRole.UserRole+2)
        if kind=="heading":return
        self.current_group=current.data(Qt.ItemDataRole.UserRole) if kind=="group" else None
        self.quick_filter=kind if kind in ("favorites","recent") else "all";self.render_cards()

    def clear_cards(self):
        self.empty_state=None
        self.cards.clear()
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                widget = item.widget()
                if isinstance(widget, CodeCard):
                    widget.clear()
                widget.hide()
                widget.deleteLater()

    def render_cards(self):
        previous=self.selected_id
        self.clear_cards()
        if not self.vault.unlocked:
            self.update_responsive();return
        query=self.search.text().strip().casefold()
        entries=[e for e in self.vault.entries if (self.current_group is None or e.group==self.current_group) and (not query or query in " ".join((e.issuer,e.account,e.group)).casefold())]
        if self.quick_filter=="favorites":entries=[e for e in entries if e.id in self.prefs.favorites]
        elif self.quick_filter=="recent":entries=[e for e in entries if e.id in self.prefs.recent]
        entries=sorted_entries(entries,self.vault.entries,self.prefs.sort_modes[self.sort_scope()],self.prefs)
        context=(query,self.current_group,self.quick_filter)
        if self.selection_context!=context:self.selected_ids.clear();self.selection_anchor=None
        self.selection_context=context;self.selected_ids.intersection_update(e.id for e in entries)
        self.sync_sort_control()
        title={"favorites":tr('Избранные'),"recent":tr('Недавние')}.get(self.quick_filter,tr('Все записи'))
        self.heading.setText(title if self.current_group is None else self.current_group or tr('Без группы'))
        def counted(n,forms):
            if get_language()=="en":return f"{n} "+forms[0 if n==1 else 2]
            return f"{n} "+forms[2 if 11<=n%100<=14 else 0 if n%10==1 else 1 if 2<=n%10<=4 else 2]
        self.subtitle.setText(counted(len(entries),(tr('запись'),tr('записи'),tr('записей')))+" · "+counted(len(self.vault.groups),(tr('группа'),tr('группы'),tr('групп'))))
        if not entries:
            self.selected_id=None;empty=QFrame();self.empty_state=empty;layout=QVBoxLayout(empty)
            empty_title={"favorites":tr('Пока нет избранных записей'),"recent":tr('Пока нет недавних записей')}.get(self.quick_filter,tr('Здесь будут ваши коды'))
            layout.addWidget(label(tr('Ничего не найдено') if query else empty_title,"heading",True))
            layout.addWidget(label(tr('Попробуйте изменить запрос') if query else tr('Здесь появятся отмеченные записи') if self.quick_filter=="favorites" else tr('Здесь появятся недавно скопированные записи') if self.quick_filter=="recent" else tr('Добавьте запись по QR-коду или перенесите аккаунты с телефона.'),"muted",True))
            if query:layout.addWidget(button(tr('Очистить поиск'),self.search.clear,None,"close"),0,Qt.AlignmentFlag.AlignLeft)
            self.list_layout.addWidget(empty)
        for entry in entries:
            card=CodeCard(self,entry);self.cards.append(card);self.list_layout.addWidget(card)
        self.list_layout.addStretch()
        if entries:
            self.selected_id=previous if any(e.id==previous for e in entries) else entries[0].id
            if not self.selection_mode:self.select_entry(self.selected_id)
        self.update_selection_ui();self.update_responsive()

    def add_entry(self):
        if not self.vault.unlocked:return
        dialog=ImportDialog(self,self.vault.groups,self.current_group or "",service=True)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.vault.unlocked:
            count=self.perform(lambda:self.vault.merge(dialog.result_entries))
            if count is not None:self.notice.setText(tr('Добавлено записей: {0}. Совпадающие ключи пропущены.', count))
        manual=dialog.manual_requested and self.vault.unlocked
        dialog.result_entries=[];dialog.collector=ImportCollector();dialog.deleteLater()
        if manual:self.add_manual_entry()

    def add_manual_entry(self):
        if not self.vault.unlocked:
            return
        dialog = EntryDialog(self, self.vault.groups, group=self.current_group or "")
        if dialog.exec() == QDialog.DialogCode.Accepted and self.vault.unlocked:
            count = self.perform(lambda: self.vault.merge([dialog.result_entry]))
            if count == 0:
                self.notice.setText(tr('Запись с таким ключом и параметрами уже есть. Повторно она не добавлена.'))
        dialog.result_entry = None
        dialog.deleteLater()

    def edit_entry(self,entry):
        if not self.vault.unlocked:return
        dialog=EntryDialog(self,self.vault.groups,entry)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.vault.unlocked:
            self.perform(lambda:self.vault.save([dialog.result_entry if e.id==entry.id else e for e in self.vault.entries]))
        dialog.result_entry=dialog.entry=None;dialog.deleteLater()

    def export_entry(self,entry):
        if not self.vault.unlocked or not self.authorize(tr('Экспорт секретного ключа')):return
        if not self.vault.unlocked:return
        import qrcode.exceptions
        try:
            dialog=QRDialog(self,entry);dialog.exec();dialog.deleteLater()
        except qrcode.exceptions.DataOverflowError:self.error(tr('Эта запись слишком велика для QR-кода. Сохраните зашифрованную резервную копию.'))

    def move_entry(self,entry):
        if not self.vault.unlocked:return
        dialog=Modal(self,tr('Переместить в группу'),tr('ГРУППИРОВКА'),width=440)
        group=group_combo(self.vault.groups,entry.group);dialog.body.addWidget(Field(tr('Группа'),group));dialog.footer.addWidget(button(tr('Отмена'),dialog.reject));dialog.footer.addWidget(button(tr('Переместить'),dialog.accept,"primary"))
        if dialog.exec()==QDialog.DialogCode.Accepted and self.vault.unlocked:
            self.perform(lambda:self.vault.save([replace(e,group=group.currentData()) if e.id==entry.id else e for e in self.vault.entries]))
        dialog.deleteLater()

    def delete_entry(self,entry):
        if not self.vault.unlocked:return
        answer=QMessageBox.question(self,tr('Удалить запись?'),tr('Удалить «{0}» с ПК? Убедитесь, что у вас есть код на телефоне или резервная копия.', entry.issuer or entry.account),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer==QMessageBox.StandardButton.Yes:self.perform(lambda:self.vault.save([e for e in self.vault.entries if e.id!=entry.id]))

    def entry_menu(self,entry,anchor):
        if not self.vault.unlocked:return
        self.select_entry(entry.id);menu=QMenu(self)
        details=menu.addAction(outline_icon("info"),tr('Показать детали'))
        edit=menu.addAction(outline_icon("edit"),tr('Редактировать'))
        qr=menu.addAction(outline_icon("qr"),tr('Экспорт QR'));move=menu.addAction(outline_icon("folder"),tr('Переместить в группу'))
        menu.addSeparator();delete=menu.addAction(outline_icon('trash',TOKENS['danger']),tr('Удалить запись'))
        delete.setProperty("danger",True)
        action=menu.exec_at(anchor)
        if not self.vault.unlocked:menu.deleteLater();return
        if action==details:self.open_details(entry.id)
        elif action==edit:self.edit_entry(entry)
        elif action==qr:self.export_entry(entry)
        elif action==move:self.move_entry(entry)
        elif action==delete:self.delete_entry(entry)
        menu.deleteLater()

    def authorize(self, title):
        if not self.vault.unlocked:
            return False
        if time.monotonic() < self.blocked_until:
            self.error(tr('Подождите перед следующей попыткой ввода пароля.'))
            return False
        dialog = PasswordDialog(self, title, tr('Введите мастер-пароль для подтверждения.'))
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        password = dialog.take()
        dialog.deleteLater()
        if not accepted or not self.vault.unlocked:
            return False
        try:
            correct = self.vault.verify(password)
        except VaultError as exc:
            self.error(tr(str(exc)))
            return False
        finally:
            password = None
        if not correct:
            self.failures += 1
            self.blocked_until = time.monotonic() + min(30, 2 ** max(0, self.failures - 2))
            self.error(tr('Неверный мастер-пароль.'))
        else:
            self.failures = 0
        return correct

    def add_group(self):
        if not self.vault.unlocked:return
        dialog=GroupDialog(self)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.vault.unlocked:
            name=dialog.name.text().strip()
            if name in self.vault.groups or name in ('Все записи','Без группы','All accounts','Ungrouped'):self.error(tr('Такая группа уже существует.'))
            else:
                self.perform(lambda:self.vault.save(self.vault.entries,self.vault.groups+[name]))
                if name in self.vault.groups:self.current_group=name;self.refresh()
        dialog.name.clear();dialog.deleteLater()

    def group_menu(self, point):
        item = self.groups.itemAt(point)
        group = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not group:
            return
        menu = QMenu(self)
        rename = menu.addAction(tr('Переименовать группу'))
        remove = menu.addAction(tr('Удалить группу, оставив записи'))
        action = menu.exec(self.groups.mapToGlobal(point))
        if not self.vault.unlocked:
            return
        if action == rename:
            dialog = GroupDialog(self, group)
            ok = dialog.exec() == QDialog.DialogCode.Accepted and self.vault.unlocked
            name = dialog.name.text().strip()
            dialog.name.clear()
            dialog.deleteLater()
            if ok and name and name != group:
                if name in self.vault.groups or name in ('Все записи','Без группы','All accounts','Ungrouped'):
                    self.error(tr('Такая группа уже существует.'))
                    return
                result = self.perform(lambda: self.vault.save([replace(e, group=name) if e.group == group else e for e in self.vault.entries], [name if g == group else g for g in self.vault.groups]))
                if name in self.vault.groups:
                    self.current_group = name
                    self.refresh()
        elif action == remove:
            self.perform(lambda: self.vault.save([replace(e, group="") if e.group == group else e for e in self.vault.entries], [g for g in self.vault.groups if g != group]))
        menu.deleteLater()

    def import_phone(self):
        if not self.vault.unlocked:
            return
        dialog = ImportDialog(self, self.vault.groups, self.current_group or "")
        if dialog.exec() == QDialog.DialogCode.Accepted and self.vault.unlocked:
            count = self.perform(lambda: self.vault.merge(dialog.result_entries))
            if count is not None:
                self.notice.setText(tr('Добавлено записей: {0}. Совпадающие ключи пропущены. Сравните коды с телефоном.', count))
        dialog.result_entries = []
        dialog.collector = ImportCollector()
        dialog.deleteLater()

    def backup_menu(self):
        menu = QMenu(self)
        export = menu.addAction(outline_icon('shield'),tr('Сохранить зашифрованную копию'))
        restore = menu.addAction(outline_icon('download'),tr('Импортировать зашифрованную копию'))
        anchor=self.side_actions[1]
        action = menu.exec_at(anchor)
        if action == export:
            self.export_backup()
        elif action == restore:
            self.restore_backup()
        menu.deleteLater()

    def export_backup(self):
        if not self.authorize(tr('Создание резервной копии')):
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Сохранить резервную копию'), "QRchik-backup.kvault", tr('КуАрчик')+" (*.kvault)")
        if not path or not self.vault.unlocked:
            return
        dialog = PasswordDialog(self, tr('Пароль резервной копии'), tr('Задайте отдельный пароль от 12 символов или используйте мастер-пароль. Без этого пароля восстановление невозможно.'), True)
        if dialog.exec() == QDialog.DialogCode.Accepted and self.vault.unlocked:
            password = dialog.take()
            saved = self.perform(lambda: self.vault.export(path, password))
            if saved:
                self.notice.setText(tr('Зашифрованная резервная копия сохранена.'))
            password = None
        else:
            dialog.take()
        dialog.deleteLater()

    def read_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, tr('Открыть резервную копию'), "", tr('КуАрчик')+" (*.kvault *.bak)")
        if not path:
            return None
        dialog = PasswordDialog(self, tr('Открыть резервную копию'), tr('Введите пароль, заданный при создании этой копии.'))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            dialog.take()
            dialog.deleteLater()
            return None
        password = dialog.take()
        dialog.deleteLater()
        key = None
        try:
            entries, key, salt, groups = unpack(read_bytes(path), password)
            return entries, groups
        except (OSError, VaultError) as exc:
            self.error(tr(str(exc)) if isinstance(exc, VaultError) else tr('Не удалось прочитать файл.'))
            return None
        finally:
            wipe(key)
            password = None

    def restore_backup(self):
        if not self.vault.unlocked:
            return
        result = self.read_backup()
        if result and self.vault.unlocked:
            count = self.perform(lambda: self.vault.merge(result[0], result[1]))
            if count is not None:
                self.notice.setText(tr('Резервная копия импортирована. Добавлено записей: {0}.', count))

    def restore_at_setup(self):
        if self.vault.path.exists():
            return
        result = self.read_backup()
        if not result:
            return
        dialog = PasswordDialog(self, tr('Новый мастер-пароль'), tr('Создайте пароль для локального хранилища. Резервная копия сохранит прежний пароль.'), True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            password = dialog.take()
            try:
                self.vault.create(password)
                self.prefs.load()
                self.vault.merge(result[0], result[1])
                self.refresh()
                self.stack.setCurrentIndex(1)
                self.last_activity = time.monotonic()
            except (VaultError, OSError) as exc:
                self.vault.lock()
                self.show_lock()
                self.error(tr(str(exc)) if isinstance(exc, VaultError) else tr('Не удалось сохранить локальное хранилище.'))
            finally:
                password = None
        else:
            dialog.take()
        dialog.deleteLater()

    def change_password(self):
        if not self.authorize(tr('Смена мастер-пароля')):
            return
        dialog = PasswordDialog(self, tr('Новый мастер-пароль'), tr('Пароль основного хранилища и его локальной страховочной копии изменится. Экспортированные ранее копии сохранят старые пароли.'), True)
        if dialog.exec() == QDialog.DialogCode.Accepted and self.vault.unlocked:
            password = dialog.take()
            try:
                changed = self.vault.change_password(password)
            except (VaultError, OSError) as exc:
                if not self.vault.unlocked:self.lock()
                self.error(tr(str(exc)) if isinstance(exc, VaultError) else tr('Не удалось записать файл. Проверьте права и свободное место.'))
                changed = False
            if changed:
                self.notice.setText(tr('Мастер-пароль изменён. Экспортированные ранее копии сохраняют прежний пароль.'))
            password = None
        else:
            dialog.take()
        dialog.deleteLater()

    def closeEvent(self, event):
        self.lock()
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        QApplication.instance().removeNativeEventFilter(self.native_events)
        unregister_session_notifications(int(self.winId()))
        super().closeEvent(event)


def run(vault_path):
    if sys.platform=="win32":
        from ctypes import windll, c_wchar_p
        windll.shell32.SetCurrentProcessExplicitAppUserModelID(c_wchar_p("QRchik.Desktop"))
    app = QApplication(sys.argv)
    app.setApplicationName("QRchik")
    app.setOrganizationName("QRchik")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon())
    path = Path(vault_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    load_language(path)
    app.setApplicationDisplayName(tr('КуАрчик'))
    lockfile = QLockFile(str(path.with_suffix(".lock")))
    lockfile.setStaleLockTime(0)
    if not lockfile.tryLock(100):
        QMessageBox.warning(None, tr('КуАрчик'), tr('Это хранилище уже открыто в другом окне.'))
        return 1
    window = Window(path)
    window.show()
    result = app.exec()
    window.vault.lock()
    lockfile.unlock()
    return result
