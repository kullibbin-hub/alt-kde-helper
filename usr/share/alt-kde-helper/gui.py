#!/usr/bin/python3
# gui.py - графический интерфейс Alt KDE Helper
import sys
import os
import shutil
import subprocess
import pwd
import glob
import signal
import tarfile
from PyQt6.QtWidgets import (
    QWidget, QMainWindow, QVBoxLayout, QHBoxLayout, QCheckBox, QLabel, QFrame,
    QScrollArea, QMessageBox, QPushButton, QButtonGroup, QDialog, QApplication,
    QMenu, QRadioButton, QFileDialog, QPlainTextEdit
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QUrl, QPoint, QEvent, QSize, QObject, QStandardPaths, QTimer
from PyQt6.QtGui import QDesktopServices, QIcon, QCloseEvent, QAction, QActionGroup, QPixmap
from config import (
    get_stylesheet, get_scripts_dir, get_state_dir, get_actions_dir,
    clear_actions_dir, get_help_path, get_version,
    get_helper_dir, get_helper
)

import packages

from flatbackup import FlatpakBackupPage
from flatinstall import FlatpakInstallPage
from busy import BUSY
from flatcommon import du_sb, human_size
import flatsync
import settings_backup
from appimageinstall import AppImageInstallPage

# Путь к вшитому пресету панели
PRESET_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'plasma-org.kde.plasma.desktop-appletsrc')
# Имя файла настроек панели KDE
PANEL_CONFIG_FILENAME = 'plasma-org.kde.plasma.desktop-appletsrc'

# Человекочитаемые названия для скриптов, которые могут попасть в очередь без
# карточки (автодобавление при «Обновлении системы», управление sudo и т. п.).
SCRIPT_TITLES = {
    "06_update_eepm_action.sh":     "Обновление eepm",
    "10_update_flatpak_action.sh":  "Обновление Flatpak",
    "20_update_stplr_action.sh":    "Обновление stplr и пакетов aides",
    "30_update_appimage_action.sh": "Обновление AppImage через Gear Lever",
    "35_install_sudo_action.sh":    "Установка пакета sudo",
    "36_enable_sudo_action.sh":     "Настройка sudo (доступ для группы wheel)",
    "37_disable_sudo_action.sh":    "Отключение sudo (доступ для группы wheel)",
    "38_remove_sudo_action.sh":     "Удаление пакета sudo",
}

def get_current_version():
    """Возвращает текущую версию программы из version.txt"""
    return get_version()

def get_config_dir():
    """Возвращает путь к папке конфигурации программы"""
    return os.path.expanduser('~/.config/alt-kde-helper')

HOME_FLATINSTALL    = os.path.join(get_config_dir(), 'flatinstall.sh')
MARKER_PATH         = os.path.join(get_config_dir(), '.flatsync_version')
SCRIPTS_FLATINSTALL = os.path.join(get_scripts_dir(), 'flatinstall.sh')
# Каталог скриптов для дочерних процессов: скрипты запускаются из /tmp, а не из установочного каталога
os.environ['AKH_SCRIPTS_DIR'] = get_scripts_dir()
HOME_APPIMAGES      = os.path.join(get_config_dir(), 'appimages')
MARKER_APPIMAGES    = os.path.join(get_config_dir(), '.appimages_version')
SCRIPTS_APPIMAGES   = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'appimages')


def is_wheel_member():
    """Пользователь входит в группу wheel (как в лаунчере: id -nG "$USER" | grep -qw wheel)"""
    user = os.environ.get('USER')
    try:
        out = subprocess.run(['id', '-nG', user], capture_output=True, text=True).stdout
    except Exception:
        return False
    return 'wheel' in out.split()

def get_packages_file_path():
    """Возвращает путь к файлу списка пакетов для текущей версии"""
    config_dir = get_config_dir()
    version = get_current_version()
    return os.path.join(config_dir, f'user_packages_{version}.txt')

def get_default_packages_path():
    """Возвращает путь к системному файлу со списком пакетов по умолчанию"""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'default_packages.txt')

def ensure_packages_file(parent=None):
    config_dir = get_config_dir()
    os.makedirs(config_dir, exist_ok=True)
    current_version = get_current_version()

    target_file = get_packages_file_path()
    default_file = get_default_packages_path()

    if os.path.exists(target_file):
        return target_file

    old_files = glob.glob(os.path.join(config_dir, 'user_packages_*.txt'))
    old_files = [f for f in old_files if not f.endswith('.old.txt')]

    if not old_files:
        if os.path.exists(default_file):
            shutil.copy2(default_file, target_file)
        else:
            open(target_file, 'w').close()
        return target_file

    old_files.sort()
    latest_old_file = old_files[-1]

    dialog = QDialog(parent) if parent else QDialog()
    dialog.setWindowTitle("Обновление списка пакетов")
    dialog.setMinimumWidth(550)

    layout = QVBoxLayout()
    title = QLabel(f"<b>Обнаружена новая версия программы ({current_version})</b>")
    title.setWordWrap(True)
    layout.addWidget(title)
    layout.addSpacing(10)

    info = QLabel("В новой версии изменён и дополнен список рекомендуемых пакетов.")
    info.setWordWrap(True)
    layout.addWidget(info)
    layout.addSpacing(15)

    keep_radio = QRadioButton("Оставить мой текущий список")
    keep_radio.setToolTip("Ваши личные изменения сохранятся, новые пакеты из обновления добавлены не будут")
    replace_radio = QRadioButton("Заменить список новым (рекомендуется)")
    replace_radio.setToolTip("Вы получите актуальный список пакетов для установки")
    replace_radio.setChecked(True)

    layout.addWidget(keep_radio)
    layout.addWidget(replace_radio)
    layout.addSpacing(15)

    folder_link = QLabel(
        f'📁 <b>Ваш старый список не будет удалён.</b><br>'
        f'Он останется в папке: <a href="file://{config_dir}">{config_dir}</a>'
    )
    folder_link.setWordWrap(True)
    folder_link.setOpenExternalLinks(True)
    layout.addWidget(folder_link)
    layout.addSpacing(20)

    button_layout = QHBoxLayout()
    ok_btn = QPushButton("Продолжить")
    cancel_btn = QPushButton("Отмена")
    button_layout.addStretch()
    button_layout.addWidget(ok_btn)
    button_layout.addWidget(cancel_btn)
    layout.addLayout(button_layout)

    dialog.setLayout(layout)

    def on_ok(): dialog.done(1)
    def on_cancel(): dialog.done(0)

    ok_btn.clicked.connect(on_ok)
    cancel_btn.clicked.connect(on_cancel)

    result = dialog.exec()

    if result == 0:
        return None

    if replace_radio.isChecked():
        if os.path.exists(default_file):
            shutil.copy2(default_file, target_file)
        else:
            open(target_file, 'w').close()
    else:
        shutil.copy2(latest_old_file, target_file)

    return target_file

class ActionWorker(QThread):
    finished = pyqtSignal()

    def __init__(self, actions_dir):
        super().__init__()
        self.actions_dir = actions_dir
        self.process = None
        self.terminal_pid = None

    def run(self):
        scripts = sorted(glob.glob(os.path.join(self.actions_dir, '*.sh')))
        if not scripts:
            self.finished.emit()
            return

        cmd = 'for script in ' + ' '.join(f'"{s}"' for s in scripts) + '; do [ -f "$script" ] || continue; bash "$script"; done'

        # Сессия akhdo: единый запрос пароля на всю очередь, кэш снимается
        # при завершении/прерывании. Если помощников нет (старая установка) —
        # откатываемся на прямой bash без кэша.
        session = get_helper('akhdo-session')
        if os.path.exists(session):
            konsole_cmd = [session, 'bash', '-c', cmd]
        else:
            konsole_cmd = ['bash', '-c', cmd]

        BUSY.acquire()
        try:
            self.process = subprocess.Popen(
                ['konsole', '--separate', '--title', 'Применение изменений', '-e'] + konsole_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            import time
            time.sleep(0.5)

            try:
                result = subprocess.run(['pgrep', '-f', f'konsole.*Применение изменений'], capture_output=True, text=True)
                if result.returncode == 0 and result.stdout.strip():
                    self.terminal_pid = int(result.stdout.strip().split('\n')[0])
            except:
                pass

            self.process.wait()
        finally:
            BUSY.release()
        self.finished.emit()

    def terminate_terminal(self):
        if self.terminal_pid:
            try:
                os.kill(self.terminal_pid, signal.SIGTERM)
            except:
                pass
        elif self.process and self.process.poll() is None:
            self.process.terminate()

class ActionCard(QFrame):
    def __init__(self, description, tooltip_text, script_name, rollback_script_name, parent=None):
        super().__init__(parent)
        self.script_name = script_name
        self.rollback_script_name = rollback_script_name
        self.setProperty("class", "ActionCard")

        layout = QHBoxLayout()
        layout.setContentsMargins(12, 2, 12, 2)

        self.desc_label = QLabel(description)
        self.desc_label.setWordWrap(True)
        self.desc_label.setToolTip(tooltip_text)
        self.desc_label.setCursor(Qt.CursorShape.WhatsThisCursor)
        layout.addWidget(self.desc_label, 1)

        self.install_cb = QCheckBox("Применить")
        self.install_cb.setToolTip(tooltip_text)
        self.install_cb.stateChanged.connect(self.on_install_changed)
        layout.addWidget(self.install_cb)

        self.rollback_cb = QCheckBox("Откат")
        self.rollback_cb.setToolTip(f"Откатить: {description}")
        self.rollback_cb.stateChanged.connect(self.on_rollback_changed)
        layout.addWidget(self.rollback_cb)

        self.setLayout(layout)
        self.load_state()

    def load_state(self):
        state_dir = get_state_dir()
        state_file = os.path.join(state_dir, self.script_name)
        has_flag = os.path.exists(state_file)

        if has_flag:
            self.desc_label.setProperty("class", "DescriptionGreen")
            self.setProperty("class", "ActionCardGreen")
        else:
            if self.install_cb.isChecked():
                self.desc_label.setProperty("class", "DescriptionOrange")
                self.setProperty("class", "ActionCardOrange")
            else:
                self.desc_label.setProperty("class", "Description")
                self.setProperty("class", "ActionCard")

        self.style().unpolish(self)
        self.style().polish(self)
        self.desc_label.style().unpolish(self.desc_label)
        self.desc_label.style().polish(self.desc_label)
        self.rollback_cb.setEnabled(has_flag)

    def update_style(self, state_type):
        if state_type == 'orange':
            self.desc_label.setProperty("class", "DescriptionOrange")
            self.setProperty("class", "ActionCardOrange")
        elif state_type == 'green':
            self.desc_label.setProperty("class", "DescriptionGreen")
            self.setProperty("class", "ActionCardGreen")
        else:
            self.desc_label.setProperty("class", "Description")
            self.setProperty("class", "ActionCard")

        self.style().unpolish(self)
        self.style().polish(self)
        self.desc_label.style().unpolish(self.desc_label)
        self.desc_label.style().polish(self.desc_label)

    def on_install_changed(self, state):
        is_checked = (state == Qt.CheckState.Checked.value)
        if is_checked:
            self.rollback_cb.blockSignals(True)
            self.rollback_cb.setChecked(False)
            self.rollback_cb.blockSignals(False)
            self.update_style('orange')
        else:
            state_dir = get_state_dir()
            state_file = os.path.join(state_dir, self.script_name)
            if os.path.exists(state_file):
                self.update_style('green')
            else:
                self.update_style('normal')

    def on_rollback_changed(self, state):
        is_checked = (state == Qt.CheckState.Checked.value)
        if is_checked:
            self.install_cb.blockSignals(True)
            self.install_cb.setChecked(False)
            self.install_cb.blockSignals(False)
            self.update_style('orange')
        else:
            state_dir = get_state_dir()
            state_file = os.path.join(state_dir, self.script_name)
            if os.path.exists(state_file):
                self.update_style('green')
            else:
                self.update_style('normal')

class SimpleActionCard(QFrame):
    def __init__(self, description, tooltip_text, script_name, parent=None):
        super().__init__(parent)
        self.script_name = script_name
        self.setProperty("class", "SimpleActionCard")

        layout = QHBoxLayout()
        layout.setContentsMargins(12, 2, 12, 2)

        self.desc_label = QLabel(description)
        self.desc_label.setWordWrap(True)
        self.desc_label.setToolTip(tooltip_text)
        self.desc_label.setCursor(Qt.CursorShape.WhatsThisCursor)
        layout.addWidget(self.desc_label, 1)

        self.install_cb = QCheckBox("Применить")
        self.install_cb.setToolTip(tooltip_text)
        self.install_cb.stateChanged.connect(self.on_install_changed)
        layout.addWidget(self.install_cb)

        self.setLayout(layout)
        self.load_state()

    def load_state(self):
        state_dir = get_state_dir()
        state_file = os.path.join(state_dir, self.script_name)
        has_flag = os.path.exists(state_file)

        if has_flag:
            self.desc_label.setProperty("class", "DescriptionGreen")
            self.setProperty("class", "SimpleActionCardGreen")
        else:
            if self.install_cb.isChecked():
                self.desc_label.setProperty("class", "DescriptionOrange")
                self.setProperty("class", "SimpleActionCardOrange")
            else:
                self.desc_label.setProperty("class", "Description")
                self.setProperty("class", "SimpleActionCard")

        self.style().unpolish(self)
        self.style().polish(self)
        self.desc_label.style().unpolish(self.desc_label)
        self.desc_label.style().polish(self.desc_label)

    def update_style(self, state_type):
        if state_type == 'orange':
            self.desc_label.setProperty("class", "DescriptionOrange")
            self.setProperty("class", "SimpleActionCardOrange")
        elif state_type == 'green':
            self.desc_label.setProperty("class", "DescriptionGreen")
            self.setProperty("class", "SimpleActionCardGreen")
        else:
            self.desc_label.setProperty("class", "Description")
            self.setProperty("class", "SimpleActionCard")

        self.style().unpolish(self)
        self.style().polish(self)
        self.desc_label.style().unpolish(self.desc_label)
        self.desc_label.style().polish(self.desc_label)

    def on_install_changed(self, state):
        is_checked = (state == Qt.CheckState.Checked.value)
        if is_checked:
            self.update_style('orange')
        else:
            state_dir = get_state_dir()
            state_file = os.path.join(state_dir, self.script_name)
            if os.path.exists(state_file):
                self.update_style('green')
            else:
                self.update_style('normal')

class MirrorCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mirrors = [
            ("02_repo_fast_mirror_action.sh", "Выбрать зеркало репозитория"),
            ("04_repo_p11_action.sh", "Выбрать основной сервер"),
        ]

        self.radio_buttons = {}
        self.button_group = QButtonGroup()
        self.button_group.buttonToggled.connect(self.on_radio_toggled)

        self.frame = QFrame()
        self.frame.setProperty("class", "MirrorCard")

        frame_layout = QVBoxLayout()
        frame_layout.setContentsMargins(12, 4, 12, 4)

        title = QLabel("Выбор зеркала репозитория")
        title.setStyleSheet("font-weight: bold; margin-bottom: 5px;")
        frame_layout.addWidget(title)

        none_widget = QWidget()
        none_layout = QHBoxLayout()
        none_layout.setContentsMargins(0, 2, 0, 2)
        none_label = QLabel("Не менять текущее зеркало")
        none_label.setWordWrap(True)
        none_layout.addWidget(none_label, 1)
        none_radio = QRadioButton()
        none_radio.setCursor(Qt.CursorShape.PointingHandCursor)
        none_layout.addWidget(none_radio)
        none_widget.setLayout(none_layout)
        frame_layout.addWidget(none_widget)

        self.none_radio = none_radio
        self.none_label = none_label
        self.button_group.addButton(none_radio)

        for script_name, description in self.mirrors:
            widget = QWidget()
            h_layout = QHBoxLayout()
            h_layout.setContentsMargins(0, 2, 0, 2)
            desc_label = QLabel(description)
            desc_label.setWordWrap(True)
            h_layout.addWidget(desc_label, 1)
            radio = QRadioButton()
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            h_layout.addWidget(radio)
            widget.setLayout(h_layout)
            frame_layout.addWidget(widget)
            self.radio_buttons[script_name] = (radio, desc_label)
            self.button_group.addButton(radio)

        self.frame.setLayout(frame_layout)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.frame)
        self.setLayout(main_layout)
        self.load_state()

    def load_state(self):
        state_dir = get_state_dir()
        active_script = None
        active_domain = ""
        for script_name in self.radio_buttons.keys():
            path = os.path.join(state_dir, script_name)
            if os.path.exists(path):
                active_script = script_name
                try:
                    active_domain = open(path, encoding="utf-8").read().strip()
                except Exception:
                    active_domain = ""
                break

        # К названию активного зеркала дописываем домен из файла-флага
        for script_name, (radio, desc_label) in self.radio_buttons.items():
            base = next((d for s, d in self.mirrors if s == script_name), "")
            if script_name == active_script and active_domain:
                desc_label.setText(f"{base} (сейчас - {active_domain})")
            else:
                desc_label.setText(base)

        for script_name, (radio, desc_label) in self.radio_buttons.items():
            desc_label.setProperty("class", "Description")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)

        self.none_label.setProperty("class", "Description")
        self.none_label.style().unpolish(self.none_label)
        self.none_label.style().polish(self.none_label)

        self.none_radio.blockSignals(True)
        self.none_radio.setChecked(True)
        self.none_radio.blockSignals(False)

        if active_script:
            radio, desc_label = self.radio_buttons[active_script]
            desc_label.setProperty("class", "DescriptionGreen")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)
        else:
            self.none_label.setProperty("class", "DescriptionGreen")
            self.none_label.style().unpolish(self.none_label)
            self.none_label.style().polish(self.none_label)

    def on_radio_toggled(self, radio, checked):
        if not checked: return
        selected_script = None
        for script_name, (r, desc_label) in self.radio_buttons.items():
            if r == radio:
                selected_script = script_name
                break

        for script_name, (r, lbl) in self.radio_buttons.items():
            if script_name != selected_script:
                if os.path.exists(os.path.join(get_state_dir(), script_name)):
                    lbl.setProperty("class", "DescriptionGreen")
                else:
                    lbl.setProperty("class", "Description")
                lbl.style().unpolish(lbl)
                lbl.style().polish(lbl)

        if selected_script:
            _, desc_label = self.radio_buttons[selected_script]
            desc_label.setProperty("class", "DescriptionOrange")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)
            self.none_label.setProperty("class", "Description")
        else:
            any_flag = any(os.path.exists(os.path.join(get_state_dir(), sn)) for sn in self.radio_buttons.keys())
            self.none_label.setProperty("class", "Description" if any_flag else "DescriptionGreen")

        self.none_label.style().unpolish(self.none_label)
        self.none_label.style().polish(self.none_label)

    def get_selected_mirror_script(self):
        if self.none_radio.isChecked(): return None
        for script_name, (radio, desc_label) in self.radio_buttons.items():
            if radio.isChecked(): return script_name
        return None

class FlathubMirrorCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mirrors = [
            ("26_flathub-alt.sh", "Зеркало ALT Gnome (Россия)"),
            ("27_flathub-ustc.sh", "Зеркало USTC (Китай)"),
            ("28_flathub-default.sh", "Стандартное зеркало (dl.flathub.org)"),
        ]

        self.radio_buttons = {}
        self.button_group = QButtonGroup()
        self.button_group.buttonToggled.connect(self.on_radio_toggled)

        self.frame = QFrame()
        self.frame.setProperty("class", "MirrorCard")

        frame_layout = QVBoxLayout()
        frame_layout.setContentsMargins(12, 4, 12, 4)

        title = QLabel("Выбор зеркала Flathub")
        title.setStyleSheet("font-weight: bold; margin-bottom: 5px;")
        frame_layout.addWidget(title)

        none_widget = QWidget()
        none_layout = QHBoxLayout()
        none_layout.setContentsMargins(0, 2, 0, 2)
        none_label = QLabel("Не менять текущее зеркало")
        none_label.setWordWrap(True)
        none_layout.addWidget(none_label, 1)
        none_radio = QRadioButton()
        none_radio.setCursor(Qt.CursorShape.PointingHandCursor)
        none_layout.addWidget(none_radio)
        none_widget.setLayout(none_layout)
        frame_layout.addWidget(none_widget)

        self.none_radio = none_radio
        self.none_label = none_label
        self.button_group.addButton(none_radio)

        for script_name, description in self.mirrors:
            widget = QWidget()
            h_layout = QHBoxLayout()
            h_layout.setContentsMargins(0, 2, 0, 2)
            desc_label = QLabel(description)
            desc_label.setWordWrap(True)
            h_layout.addWidget(desc_label, 1)
            radio = QRadioButton()
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            h_layout.addWidget(radio)
            widget.setLayout(h_layout)
            frame_layout.addWidget(widget)
            self.radio_buttons[script_name] = (radio, desc_label)
            self.button_group.addButton(radio)

        self.frame.setLayout(frame_layout)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.frame)
        self.setLayout(main_layout)
        self.load_state()

    def load_state(self):
        state_dir = get_state_dir()
        active_script = None
        for script_name in self.radio_buttons.keys():
            if os.path.exists(os.path.join(state_dir, script_name)):
                active_script = script_name
                break

        for script_name, (radio, desc_label) in self.radio_buttons.items():
            desc_label.setProperty("class", "Description")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)

        self.none_label.setProperty("class", "Description")
        self.none_label.style().unpolish(self.none_label)
        self.none_label.style().polish(self.none_label)

        self.none_radio.blockSignals(True)
        self.none_radio.setChecked(True)
        self.none_radio.blockSignals(False)

        if active_script:
            radio, desc_label = self.radio_buttons[active_script]
            desc_label.setProperty("class", "DescriptionGreen")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)
        else:
            self.none_label.setProperty("class", "DescriptionGreen")
            self.none_label.style().unpolish(self.none_label)
            self.none_label.style().polish(self.none_label)

    def on_radio_toggled(self, radio, checked):
        if not checked: return
        selected_script = None
        for script_name, (r, desc_label) in self.radio_buttons.items():
            if r == radio:
                selected_script = script_name
                break

        for script_name, (r, lbl) in self.radio_buttons.items():
            if script_name != selected_script:
                if os.path.exists(os.path.join(get_state_dir(), script_name)):
                    lbl.setProperty("class", "DescriptionGreen")
                else:
                    lbl.setProperty("class", "Description")
                lbl.style().unpolish(lbl)
                lbl.style().polish(lbl)

        if selected_script:
            _, desc_label = self.radio_buttons[selected_script]
            desc_label.setProperty("class", "DescriptionOrange")
            desc_label.style().unpolish(desc_label)
            desc_label.style().polish(desc_label)
            self.none_label.setProperty("class", "Description")
        else:
            any_flag = any(os.path.exists(os.path.join(get_state_dir(), sn)) for sn in self.radio_buttons.keys())
            self.none_label.setProperty("class", "Description" if any_flag else "DescriptionGreen")

        self.none_label.style().unpolish(self.none_label)
        self.none_label.style().polish(self.none_label)

    def get_selected_mirror_script(self):
        if self.none_radio.isChecked(): return None
        for script_name, (radio, desc_label) in self.radio_buttons.items():
            if radio.isChecked(): return script_name
        return None

class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Справка - Alt KDE Helper")
        self.setMinimumSize(730, 630)
        self.resize(780, 680)
        self.setModal(False)

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setOpenExternalLinks(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        help_path = get_help_path()
        try:
            with open(help_path, 'r', encoding='utf-8') as f:
                help_html = f.read()
        except Exception as e:
            help_html = f"<h1>Ошибка</h1><p>Не удалось загрузить справку: {e}</p>"

        self.label.setText(help_html)
        scroll.setWidget(self.label)
        layout.addWidget(scroll)

        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
        self.setLayout(layout)

class CategoryPage(QWidget):
    def __init__(self, cards, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setSpacing(2)
        content_layout.setContentsMargins(10, 5, 10, 5)

        for card in cards:
            content_layout.addWidget(card)

        content_layout.addStretch()
        content.setLayout(content_layout)
        scroll.setWidget(content)
        layout.addWidget(scroll)

        self.setLayout(layout)
        self.cards = cards
        self.worker = None
        self._closing = False

class AppearancePage(QWidget):
    """Страница оформления с кнопками управления панелью и дополнительными настройками"""
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setSpacing(2)
        content_layout.setContentsMargins(10, 5, 10, 5)

        # --- Блок 1: Настройка панели ---
        title = QLabel("<b>Настройка панели</b>")
        title.setStyleSheet("font-size: 16px; margin-bottom: 10px;")
        content_layout.addWidget(title)

        self.btn_editable_tray = QPushButton("Сделать область уведомления редактируемой")
        self.btn_editable_tray.setProperty("class", "BottomButton")
        self.btn_editable_tray.setMinimumHeight(36)
        self.btn_editable_tray.setToolTip("Позволяет перемещать значки громкости, раскладки клавиатуры,\nподключенных устройств в режиме редактирования панели.\n\nДобавленные вручную виджеты будут удалены,\nнадо будет добавить их заново.")
        content_layout.addWidget(self.btn_editable_tray)

        self.btn_save_panel = QPushButton("Сохранить настройки виджетов панели")
        self.btn_save_panel.setProperty("class", "BottomButton")
        self.btn_save_panel.setMinimumHeight(36)
        self.btn_save_panel.setToolTip("Сохраняет текущие настройки панели и виджетов\nв архив tar.gz. Выберите путь и имя файла.")
        content_layout.addWidget(self.btn_save_panel)

        self.btn_load_panel = QPushButton("Загрузить настройки виджетов панели")
        self.btn_load_panel.setProperty("class", "BottomButton")
        self.btn_load_panel.setMinimumHeight(36)
        self.btn_load_panel.setToolTip("Загружает настройки панели из ранее сохранённого\nархива tar.gz. Выберите файл архива.")
        content_layout.addWidget(self.btn_load_panel)

        self.btn_reset_panel = QPushButton("Вернуть расположение виджетов по умолчанию")
        self.btn_reset_panel.setProperty("class", "BottomButton")
        self.btn_reset_panel.setMinimumHeight(36)
        self.btn_reset_panel.setToolTip("Удаляет текущие настройки панели и восстанавливает\nзаводские настройки по умолчанию.\n\nДобавленные вручную виджеты будут удалены.")
        content_layout.addWidget(self.btn_reset_panel)

        content_layout.addSpacing(10)

        # --- Визуальный разделитель 1 ---
        line1 = QFrame()
        line1.setFrameShape(QFrame.Shape.HLine)
        line1.setFrameShadow(QFrame.Shadow.Sunken)
        line1.setStyleSheet("background-color: palette(mid); margin-top: 10px; margin-bottom: 10px;")
        content_layout.addWidget(line1)

        # --- Блок 2: Современный интерфейс ---
        content_layout.addSpacing(10)

        # 1. Кнопки цветов
        self.btn_modern_light = QPushButton("Светлая панель и светлые окна")
        self.btn_modern_light.setProperty("class", "BottomButton")
        self.btn_modern_light.setMinimumHeight(36)
        self.btn_modern_light.setToolTip("Применяет светлые цвета, тему Breeze и иконки Papirus.")
        content_layout.addWidget(self.btn_modern_light)

        self.btn_modern_mixed = QPushButton("Тёмная панель и светлые окна")
        self.btn_modern_mixed.setProperty("class", "BottomButton")
        self.btn_modern_mixed.setMinimumHeight(36)
        self.btn_modern_mixed.setToolTip("Применяет тёмную панель, светлые окна, тему Breeze и иконки Papirus.")
        content_layout.addWidget(self.btn_modern_mixed)

        self.btn_modern_dark = QPushButton("Тёмная панель и тёмные окна")
        self.btn_modern_dark.setProperty("class", "BottomButton")
        self.btn_modern_dark.setMinimumHeight(36)
        self.btn_modern_dark.setToolTip("Применяет тёмные цвета, тему Breeze и иконки Papirus.")
        content_layout.addWidget(self.btn_modern_dark)

        content_layout.addSpacing(10)

        # 2. Ряд с кнопками иконок
        icons_btn_layout = QHBoxLayout()
        icons_btn_layout.setSpacing(5)

        self.btn_icons_breeze = QPushButton("Значки Breeze")
        self.btn_icons_breeze.setProperty("class", "BottomButton")
        self.btn_icons_breeze.setMinimumHeight(36)
        self.btn_icons_breeze.setToolTip("Применяет стандартные иконки Breeze.")
        icons_btn_layout.addWidget(self.btn_icons_breeze)

        self.btn_icons_alt = QPushButton("Значки ALT Linux")
        self.btn_icons_alt.setProperty("class", "BottomButton")
        self.btn_icons_alt.setMinimumHeight(36)
        self.btn_icons_alt.setToolTip("Применяет иконки от ALT Linux.")
        icons_btn_layout.addWidget(self.btn_icons_alt)

        self.btn_icons_papirus = QPushButton("Значки Papirus")
        self.btn_icons_papirus.setProperty("class", "BottomButton")
        self.btn_icons_papirus.setMinimumHeight(36)
        self.btn_icons_papirus.setToolTip("Применяет современные иконки Papirus.")
        icons_btn_layout.addWidget(self.btn_icons_papirus)

        content_layout.addLayout(icons_btn_layout)

        content_layout.addSpacing(10)

        # 3. Кнопка сброса
        self.btn_reset_ui = QPushButton("Вернуть настройки тем по умолчанию")
        self.btn_reset_ui.setProperty("class", "BottomButton")
        self.btn_reset_ui.setMinimumHeight(36)
        self.btn_reset_ui.setToolTip("Сбрасывает цвета, тему интерфейса и иконки к стандартным для ALT Linux (BreezeClassic).")
        content_layout.addWidget(self.btn_reset_ui)

        # --- Визуальный разделитель 2 ---
        content_layout.addSpacing(15)
        line2 = QFrame()
        line2.setFrameShape(QFrame.Shape.HLine)
        line2.setFrameShadow(QFrame.Shadow.Sunken)
        line2.setStyleSheet("background-color: palette(mid); margin-top: 10px; margin-bottom: 10px;")
        content_layout.addWidget(line2)

        # --- Блок 3: Дополнительные настройки ---
        content_layout.addSpacing(15)
        extra_title = QLabel("<b>Дополнительные настройки</b>")
        extra_title.setStyleSheet("font-size: 16px; margin-bottom: 10px;")
        content_layout.addWidget(extra_title)

        self.cards = []

        # Прозрачная панель Breeze
        card_transparent = ActionCard(
            "Breeze с более прозрачной панелью",
            "Делает панель, меню и всплывающие подсказки более прозрачными.\n"
            "Работает для стандартных тем Breeze — светлой и тёмной.\n\n"
            "Прозрачность усиливается только если она включена в настройках панели\n"
            "(адаптивная или полупрозрачная). При непрозрачной панели она\n"
            "останется непрозрачной — сначала включите прозрачность в настройках панели.\n\n"
            "Кнопка «Откат» возвращает панель к системному виду.",
            "40_breeze_transparent_action.sh",
            "40_breeze_transparent_rollback.sh"
        )

        self.cards.append(card_transparent)
        content_layout.addWidget(card_transparent)

        # 1. Значки Papirus (remix)
        card_papirus = SimpleActionCard(
            "Установка цветных значков Papirus-Remix",
            "Будут установлены значки Papirus-Remix с разными цветами папок.\nУстановка может занимать несколько минут, из-за большого количества маленьких файлов,\nнаберитесь терпения.",
            "18_install_papirus_icons_action.sh"
        )
        self.cards.append(card_papirus)
        content_layout.addWidget(card_papirus)

        # 2. Профиль Konsole
        card_konsole = SimpleActionCard(
            "Создать профиль Konsole с ярким белым текстом",
            "Создаёт профиль Konsole «Белый_текст» для лучшей читаемости.\nПосле применения перезапустите Konsole или выберите профиль вручную.",
            "25_create_console_profile.sh"
        )
        self.cards.append(card_konsole)
        content_layout.addWidget(card_konsole)

        # 3. Размер шрифта
        card_font = ActionCard(
            "Размер шрифта 10",
            "Устанавливает базовый размер шрифта — 10.\n\nПри нажатии кнопки «Откат» шрифт вернется к стандартному размеру 9.",
            "13_increase_fonts_action.sh",
            "13_increase_fonts_rollback.sh"
        )
        self.cards.append(card_font)
        content_layout.addWidget(card_font)

        content_layout.addStretch()
        content.setLayout(content_layout)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.setLayout(layout)

class SudoManagePage(QWidget):
    """Страница управления sudo: состояние и варианты действий"""

    ACTIONS = {
        'install':        ['35_install_sudo_action.sh'],
        'install_enable': ['35_install_sudo_action.sh', '36_enable_sudo_action.sh'],
        'enable':         ['36_enable_sudo_action.sh'],
        'remove':         ['38_remove_sudo_action.sh'],
        'disable':        ['37_disable_sudo_action.sh'],
        'disable_remove': ['37_disable_sudo_action.sh', '38_remove_sudo_action.sh'],
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setSpacing(6)
        content_layout.setContentsMargins(10, 5, 10, 5)

        title = QLabel("<b>Управление sudo</b>")
        title.setStyleSheet("font-size: 16px; margin-bottom: 6px;")
        content_layout.addWidget(title)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("margin-bottom: 8px;")
        content_layout.addWidget(self.status_label)

        self.warning_label = QLabel(
            "Вы не являетесь администратором (не входите в группу wheel).\n\n"
            "Добавьте себя в группу wheel в разделе <b>Параметры системы</b> → "
            "<b>Пользователи</b> и перезагрузите компьютер,\n"
            "либо обратитесь к системному администратору.")
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet("color: #c0392b; font-weight: bold;")
        self.warning_label.setVisible(False)
        content_layout.addWidget(self.warning_label)

        self.radios_widget = QWidget()
        radios_layout = QVBoxLayout()
        radios_layout.setContentsMargins(0, 0, 0, 0)
        radios_layout.setSpacing(4)

        self.radio_group = QButtonGroup(self)
        self.radios = {}
        self.radio_defs = [
            ('install',        "Установить sudo"),
            ('install_enable', "Установить и настроить sudo"),
            ('enable',         "Настроить sudo (включить доступ для группы wheel)"),
            ('remove',         "Удалить пакет sudo"),
            ('disable',        "Отключить sudo"),
            ('disable_remove', "Отключить и удалить пакет sudo"),
        ]
        for key, text in self.radio_defs:
            rb = QRadioButton(text)
            rb.setMinimumHeight(28)
            self.radio_group.addButton(rb)
            self.radios[key] = rb
            radios_layout.addWidget(rb)

        self.radios_widget.setLayout(radios_layout)
        content_layout.addWidget(self.radios_widget)

        content_layout.addStretch()
        content.setLayout(content_layout)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.setLayout(layout)

    def showEvent(self, event):
        super().showEvent(event)
        if is_wheel_member():
            self.warning_label.setVisible(False)
            self.radios_widget.setVisible(True)
            self.refresh_state()
        else:
            self.warning_label.setVisible(True)
            self.radios_widget.setVisible(False)
            self.status_label.setVisible(False)

    def refresh_state(self):
        """Проверяет пакет sudo и наличие доступа, показывает только нужные варианты"""
        # 1. Установлен ли пакет
        pkg = subprocess.run(['rpm', '-q', 'sudo'], capture_output=True).returncode == 0

        # 2. Если установлен — настроен ли доступ
        if not pkg:
            state = 'notinstalled'
        else:
            res = subprocess.run(['sudo', '-n', '-v'], capture_output=True, text=True)
            text = (res.stdout or '') + (res.stderr or '')
            configured = (os.environ.get('USER') or '') not in text
            state = 'enabled' if configured else 'disabled'

        # 3. Показываем только подходящие варианты
        if state == 'notinstalled':
            allowed = ['install', 'install_enable']
            self.status_label.setText("Пакет <b>sudo</b> не установлен.")
        elif state == 'disabled':
            allowed = ['enable', 'remove']
            self.status_label.setText("Пакет <b>sudo</b> установлен, доступ для группы wheel <b>не настроен</b>.")
        else:
            allowed = ['disable', 'disable_remove']
            self.status_label.setText("Пакет <b>sudo</b> установлен, доступ для группы wheel <b>включён</b>.")

        for key, rb in self.radios.items():
            rb.setVisible(key in allowed)

        # Ничего не выбираем автоматически: после операции выбор сбрасывается,
        # чтобы случайное повторное «Применить» не вернуло всё обратно.
        self.radios_widget.setVisible(True)
        self.radio_group.setExclusive(False)
        for rb in self.radios.values():
            rb.setChecked(False)
        self.radio_group.setExclusive(True)

    def selected_scripts(self):
        """Список скриптов для выбранного варианта"""
        for key, rb in self.radios.items():
            if rb.isVisible() and rb.isChecked():
                return list(self.ACTIONS[key])
        return []

class SyncStatus(QObject):
    changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.last_state = None

    def emit_state(self, state):
        self.last_state = state
        self.changed.emit(state)



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        title = f"Alt KDE Helper {get_version()}"
        self.setWindowTitle(title)
        self.setObjectName("alt-kde-helper")
        self.setMinimumSize(800, 550)
        self.resize(1090, 710)

        clear_actions_dir()

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        left_panel = QWidget()
        left_panel.setFixedWidth(200)
        left_panel.setObjectName("LeftPanel")

        left_panel_layout = QVBoxLayout()
        left_panel_layout.setContentsMargins(0, 0, 0, 0)
        left_panel_layout.setSpacing(5)

        self.menu_button = QPushButton()
        self.menu_button.setIcon(QIcon.fromTheme("application-menu"))
        self.menu_button.setIconSize(QSize(22, 22))
        self.menu_button.setFixedSize(40, 40)
        self.menu_button.setToolTip("Меню")
        self.menu_button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: palette(alternate-base);
                border: 1px solid palette(mid);
            }
        """)
        self.menu_button.clicked.connect(self.show_menu)

        menu_container = QWidget()
        menu_container.setContentsMargins(0, 0, 0, 0)

        menu_layout = QHBoxLayout()
        menu_layout.setContentsMargins(2, 2, 2, 2)
        menu_layout.setSpacing(5)
        menu_layout.addWidget(self.menu_button)

        menu_label = QLabel("Меню")
        menu_label.setStyleSheet("color: palette(text); font-size: 14px;")
        menu_layout.addWidget(menu_label)
        menu_layout.addStretch()
        menu_container.setLayout(menu_layout)
        left_panel_layout.addWidget(menu_container)

        menu_line = QFrame()
        menu_line.setFrameShape(QFrame.Shape.HLine)
        menu_line.setFrameShadow(QFrame.Shadow.Sunken)
        menu_line.setFixedHeight(0)
        menu_line.setStyleSheet("background-color: palette(window);")
        left_panel_layout.addWidget(menu_line)
        left_panel_layout.addSpacing(20)

        self.tab_btn_maintenance = QPushButton(" Обслуживание")
        self.tab_btn_maintenance.setProperty("class", "TabButtonActive")
        self.tab_btn_maintenance.setCheckable(True)
        self.tab_btn_maintenance.setChecked(True)
        self.tab_btn_maintenance.setMinimumHeight(50)
        self.tab_btn_maintenance.setIcon(QIcon.fromTheme("system-software-update", QIcon.fromTheme("applications-system")))
        self.tab_btn_maintenance.setIconSize(QSize(22, 22))
        self.tab_btn_maintenance.clicked.connect(lambda: self.switch_tab(0))
        left_panel_layout.addWidget(self.tab_btn_maintenance)

        self.tab_btn_fixes = QPushButton(" Настройки")
        self.tab_btn_fixes.setProperty("class", "TabButton")
        self.tab_btn_fixes.setCheckable(True)
        self.tab_btn_fixes.setMinimumHeight(50)
        self.tab_btn_fixes.setIcon(QIcon.fromTheme("preferences-system", QIcon.fromTheme("preferences-other")))
        self.tab_btn_fixes.setIconSize(QSize(22, 22))
        self.tab_btn_fixes.clicked.connect(lambda: self.switch_tab(1))
        left_panel_layout.addWidget(self.tab_btn_fixes)

        self.tab_btn_appearance = QPushButton(" Оформление")
        self.tab_btn_appearance.setProperty("class", "TabButton")
        self.tab_btn_appearance.setCheckable(True)
        self.tab_btn_appearance.setMinimumHeight(50)
        self.tab_btn_appearance.setIcon(QIcon.fromTheme("preferences-desktop-theme", QIcon.fromTheme("preferences-desktop")))
        self.tab_btn_appearance.setIconSize(QSize(22, 22))
        self.tab_btn_appearance.clicked.connect(lambda: self.switch_tab(2))
        left_panel_layout.addWidget(self.tab_btn_appearance)

        left_panel_layout.addSpacing(15)
        _sep = QFrame()
        _sep.setFrameShape(QFrame.Shape.HLine)
        _sep.setFrameShadow(QFrame.Shadow.Sunken)
        _sep.setStyleSheet("background-color: palette(mid); margin-left: 5px; margin-right: 5px;")
        left_panel_layout.addWidget(_sep)
        left_panel_layout.addSpacing(15)

        self.tab_btn_flatpak_backup = QPushButton(" Бэкап Flatpak")
        self.tab_btn_flatpak_backup.setProperty("class", "TabButton")
        self.tab_btn_flatpak_backup.setCheckable(True)
        self.tab_btn_flatpak_backup.setMinimumHeight(50)
        self.tab_btn_flatpak_backup.setIcon(QIcon.fromTheme("document-save", QIcon.fromTheme("drive-harddisk")))
        self.tab_btn_flatpak_backup.setIconSize(QSize(22, 22))
        self.tab_btn_flatpak_backup.clicked.connect(lambda: self.switch_tab(3))
        left_panel_layout.addWidget(self.tab_btn_flatpak_backup)

        self.tab_btn_flatpak_install = QPushButton(" Установка Flatpak")
        self.tab_btn_flatpak_install.setProperty("class", "TabButton")
        self.tab_btn_flatpak_install.setCheckable(True)
        self.tab_btn_flatpak_install.setMinimumHeight(50)
        self.tab_btn_flatpak_install.setIcon(QIcon.fromTheme("system-software-install", QIcon.fromTheme("package-install")))
        self.tab_btn_flatpak_install.setIconSize(QSize(22, 22))
        self.tab_btn_flatpak_install.clicked.connect(lambda: self.switch_tab(4))
        left_panel_layout.addWidget(self.tab_btn_flatpak_install)

        self.tab_btn_appimage = QPushButton(" Установка AppImage")
        self.tab_btn_appimage.setProperty("class", "TabButton")
        self.tab_btn_appimage.setCheckable(True)
        self.tab_btn_appimage.setMinimumHeight(50)
        self.tab_btn_appimage.setIcon(QIcon.fromTheme("application-x-executable", QIcon.fromTheme("package-install")))
        self.tab_btn_appimage.setIconSize(QSize(22, 22))
        self.tab_btn_appimage.clicked.connect(lambda: self.switch_tab(5))
        left_panel_layout.addWidget(self.tab_btn_appimage)

        # Разделитель перед блоком управления sudo
        left_panel_layout.addSpacing(15)
        _sep_sudo = QFrame()
        _sep_sudo.setFrameShape(QFrame.Shape.HLine)
        _sep_sudo.setFrameShadow(QFrame.Shadow.Sunken)
        _sep_sudo.setStyleSheet("background-color: palette(mid); margin-left: 5px; margin-right: 5px;")
        left_panel_layout.addWidget(_sep_sudo)
        left_panel_layout.addSpacing(15)

        self.tab_btn_sudo = QPushButton(" Управление sudo")
        self.tab_btn_sudo.setProperty("class", "TabButton")
        self.tab_btn_sudo.setCheckable(True)
        self.tab_btn_sudo.setMinimumHeight(50)
        self.tab_btn_sudo.setIcon(QIcon.fromTheme("security-high", QIcon.fromTheme("system-lock-screen")))
        self.tab_btn_sudo.setIconSize(QSize(22, 22))
        self.tab_btn_sudo.clicked.connect(lambda: self.switch_tab(6))
        left_panel_layout.addWidget(self.tab_btn_sudo)
        left_panel_layout.addStretch()
        left_panel.setLayout(left_panel_layout)
        right_widget = QWidget()
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.stack = QWidget()
        self.stack_layout = QVBoxLayout()
        self.stack_layout.setContentsMargins(0, 0, 0, 0)

        self.maintenance_page = self.create_maintenance_page()
        self.fixes_page = self.create_fixes_page()
        self.appearance_page = AppearancePage()

        self.appearance_page.btn_editable_tray.clicked.connect(self.on_apply_editable_tray)
        self.appearance_page.btn_save_panel.clicked.connect(self.on_save_panel_settings)
        self.appearance_page.btn_load_panel.clicked.connect(self.on_load_panel_settings)
        self.appearance_page.btn_reset_panel.clicked.connect(self.on_reset_panel_default)

        # Подключаем новые кнопки современного интерфейса
        self.appearance_page.btn_modern_light.clicked.connect(lambda: self.on_apply_modern_ui("light"))
        self.appearance_page.btn_modern_mixed.clicked.connect(lambda: self.on_apply_modern_ui("mixed"))
        self.appearance_page.btn_modern_dark.clicked.connect(lambda: self.on_apply_modern_ui("dark"))
        self.appearance_page.btn_icons_breeze.clicked.connect(self.on_apply_breeze_icons)
        self.appearance_page.btn_icons_alt.clicked.connect(self.on_apply_alt_icons)
        self.appearance_page.btn_icons_papirus.clicked.connect(self.on_apply_papirus_icons)
        self.appearance_page.btn_reset_ui.clicked.connect(self.on_reset_to_default)

        self.sync_status = SyncStatus()
        self._restart_sync = lambda: flatsync.do_sync(
            get_current_version(),
            self.sync_status.emit_state,
            SCRIPTS_FLATINSTALL,
            HOME_FLATINSTALL,
            MARKER_PATH,
        )
        self.flatpak_backup_page = FlatpakBackupPage()
        self.flatpak_install_page = FlatpakInstallPage(
            sync_status=self.sync_status,
            restart_sync=self._restart_sync,
        )

        self.appimage_page = AppImageInstallPage()
        self.sudo_page = SudoManagePage()
        self.stack_layout.addWidget(self.maintenance_page)
        self.stack_layout.addWidget(self.fixes_page)
        self.stack_layout.addWidget(self.appearance_page)
        self.stack_layout.addWidget(self.flatpak_backup_page)
        self.stack_layout.addWidget(self.flatpak_install_page)
        self.stack_layout.addWidget(self.appimage_page)
        self.stack_layout.addWidget(self.sudo_page)

        self.fixes_page.setVisible(False)
        self.appearance_page.setVisible(False)
        self.flatpak_backup_page.setVisible(False)
        self.flatpak_install_page.setVisible(False)
        self.appimage_page.setVisible(False)
        self.sudo_page.setVisible(False)

        self.stack.setLayout(self.stack_layout)
        right_layout.addWidget(self.stack, 1)

        bottom_layout = QHBoxLayout()
        self.bottom_line = QFrame()
        self.bottom_line.setFrameShape(QFrame.Shape.HLine)
        self.bottom_line.setFrameShadow(QFrame.Shadow.Sunken)
        self.bottom_line.setFixedHeight(1)
        right_layout.addWidget(self.bottom_line)

        bottom_layout.setContentsMargins(0, 10, 10, 10)
        bottom_layout.setSpacing(10)
        bottom_layout.addStretch()

        self.recommended_btn = QPushButton("Выбрать рекомендованные настройки")
        self.recommended_btn.setToolTip(
            "Будут выбраны наиболее востребованные действия на вкладках\n"
            "«Обслуживание», «Настройки» и «Оформление».\n\n"
            "Если Flatpak не установлен, пункты для его настройки\n"
            "будут проигнорированы.")
        self.recommended_btn.setProperty("class", "BottomButton")
        self.recommended_btn.clicked.connect(self.toggle_recommended)
        bottom_layout.addWidget(self.recommended_btn)
        bottom_layout.addSpacing(10)

        self.apply_btn = QPushButton(" Применить")
        self.apply_btn.setIcon(QIcon.fromTheme("dialog-ok"))
        self.apply_btn.setProperty("class", "BottomButton")
        self.apply_btn.setToolTip("После нажатия кнопки откроется терминал.\nВ нём будут выполняться указанные задания.\nДождитесь надписи об окончании, не закрывайте терминал раньше.")
        self.apply_btn.clicked.connect(self.apply_actions)
        self.apply_btn.setAutoDefault(True)
        bottom_layout.addWidget(self.apply_btn)

        right_layout.addLayout(bottom_layout)
        right_widget.setLayout(right_layout)

        main_layout.addWidget(left_panel)
        main_layout.addWidget(right_widget, 1)

        line_v = QFrame()
        line_v.setFrameShape(QFrame.Shape.VLine)
        line_v.setFrameShadow(QFrame.Shadow.Sunken)
        line_v.setFixedWidth(1)
        main_layout.addWidget(line_v)

        central.setLayout(main_layout)

        self.recommended_scripts = [
            "05_update_system_action.sh",
            "07_install_packages_action.sh",
            "21_install_openh264_action.sh",
            "16_flatpak_chrome_3d_action.sh",
            "17_enable_ghns_action.sh",
            "08_add_groups_action.sh",
            "29_add_actions_dolphin_action.sh",
            "39_doubleclick_action.sh",
            "06_install_eepm_action.sh",
            "11_flatpak_home_access_action.sh",
            "25_create_console_profile.sh",
            "13_increase_fonts_action.sh",
            "95_clean_cache_action.sh",
        ]
        self.recommended_state = False
        self.help_dialog = None
        # Номер активной вкладки — нужен, чтобы Enter нажимал «свою» кнопку.
        self._current_tab = 0

        BUSY.changed.connect(self._on_busy_changed)

        # Разовая подсказка при переходе с 2.4.6: тогда собиралась только
        # активная тема, и у пользователя могла остаться одна копия вместо двух.
        self.fix_transparent_theme()
        self.run_check_state()
        download_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        if not download_dir:
            download_dir = os.path.expanduser("~")
        archive = packages.init_lists(download_dir)
        if archive:
            QMessageBox.information(self, "Старые списки пакетов",
                                    "Старые списки рекомендованных пакетов для установки\n"
                                    f"упакованы в архив:\n{archive}")

        new_pkgs = packages.get_new_packages()
        if new_pkgs:
            answer = QMessageBox.question(
                self, "Новые пакеты в списке",
                "В новой версии программы в список рекомендуемых пакетов добавлены:\n\n"
                + ", ".join(new_pkgs) +
                "\n\nДобавить их в ваш список пакетов?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                packages.add_packages(new_pkgs)
        packages.accept_snapshot()

        for card in self.get_all_cards():
            if hasattr(card, 'load_state'):
                card.load_state()
        self.update_maint_master_state()

        # Проверка остатков прерванного восстановления Flatpak.
        # singleShot(0, ...) — чтобы диалог появился уже после отрисовки окна.
        QTimer.singleShot(0, self._check_leftover_restore_cache)

        from threading import Thread
        Thread(target=self.check_updates_background, daemon=True).start()
        Thread(target=self._restart_sync, daemon=True).start()

    def _on_busy_changed(self, busy):
        """Блокирует кнопки применения, пока работает konsole."""
        self.apply_btn.setEnabled(not busy)
        self.recommended_btn.setEnabled(not busy)

    def showEvent(self, event):
        super().showEvent(event)
        QApplication.instance().setStyleSheet(get_stylesheet())

    def keyPressEvent(self, event):
        # Enter нажимает главную кнопку АКТИВНОЙ вкладки и только если она
        # доступна. На вкладках «Бэкап Flatpak» и «Установка Flatpak» это их
        # собственные кнопки («Создать» / «Применить»), а не нижняя «Применить».
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            btn = self._tab_primary_button()
            if btn is not None and btn.isEnabled() and btn.isVisible():
                btn.click()
                return
        super().keyPressEvent(event)

    def _tab_primary_button(self):
        """Главная кнопка действия для текущей вкладки (или None)."""
        if self._current_tab == 3:          # Бэкап Flatpak
            page = self.flatpak_backup_page
            # В режиме «список» видна btn_apply, в остальных — btn_create.
            if getattr(page, 'btn_apply', None) is not None and page.btn_apply.isVisible():
                return page.btn_apply
            return getattr(page, 'btn_create', None)
        if self._current_tab == 4:          # Установка Flatpak
            return getattr(self.flatpak_install_page, 'btn_apply', None)
        if self._current_tab == 5:          # AppImage — своей кнопки действия нет
            return None
        return self.apply_btn               # Обслуживание / Настройки / Оформление / sudo

    def event(self, event):
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            QApplication.instance().setStyleSheet(get_stylesheet())
            return True
        return super().event(event)

    def show_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet("QMenu { menu-scrollable: 1; }")

        source_group = QActionGroup(self)

        user_list_action = QAction("Мой список пакетов", self)
        user_list_action.setCheckable(True)
        user_list_action.triggered.connect(lambda: self.on_source_changed('user'))
        source_group.addAction(user_list_action)
        menu.addAction(user_list_action)

        default_list_action = QAction("Список по умолчанию", self)
        default_list_action.setCheckable(True)
        default_list_action.triggered.connect(lambda: self.on_source_changed('default'))
        source_group.addAction(default_list_action)
        menu.addAction(default_list_action)

        if packages.load_active_source() == 'default':
            default_list_action.setChecked(True)
        else:
            user_list_action.setChecked(True)

        menu.addSeparator()

        view_list_action = QAction("Просмотреть / редактировать список", self)
        view_list_action.triggered.connect(self.edit_packages_list)
        menu.addAction(view_list_action)

        recreate_list_action = QAction("Пересоздать мой список по умолчанию", self)
        recreate_list_action.triggered.connect(self.recreate_packages_list)
        menu.addAction(recreate_list_action)

        menu.addSeparator()


        menu.addSeparator()

        check_updates_action = QAction("Проверить обновление", self)
        check_updates_action.triggered.connect(self.check_for_updates)
        menu.addAction(check_updates_action)

        menu.addSeparator()

        export_settings_action = QAction("Экспорт настроек", self)
        export_settings_action.triggered.connect(lambda: settings_backup.export_settings(self))
        menu.addAction(export_settings_action)

        import_settings_action = QAction("Импорт настроек", self)
        import_settings_action.triggered.connect(lambda: settings_backup.import_settings(self))
        menu.addAction(import_settings_action)

        menu.addSeparator()

        help_action = QAction("Справка", self)
        help_action.triggered.connect(self.show_help)
        menu.addAction(help_action)

        about_action = QAction("О программе", self)
        about_action.triggered.connect(self.show_about)
        menu.addAction(about_action)

        # --- Новый пункт ---
        donate_action = QAction("Поддержать разработчика", self)
        donate_action.triggered.connect(self.show_donate_dialog)
        menu.addAction(donate_action)
        # -------------------

        menu.exec(self.menu_button.mapToGlobal(QPoint(0, self.menu_button.height())))

    def switch_tab(self, index):
        self._current_tab = index
        self.maintenance_page.setVisible(index == 0)
        self.fixes_page.setVisible(index == 1)
        self.appearance_page.setVisible(index == 2)
        self.flatpak_backup_page.setVisible(index == 3)
        self.flatpak_install_page.setVisible(index == 4)
        self.appimage_page.setVisible(index == 5)
        self.sudo_page.setVisible(index == 6)

        tab_buttons = [
            self.tab_btn_maintenance,
            self.tab_btn_fixes,
            self.tab_btn_appearance,
            self.tab_btn_flatpak_backup,
            self.tab_btn_flatpak_install,
            self.tab_btn_appimage,
            self.tab_btn_sudo,
        ]

        for i, btn in enumerate(tab_buttons):
            btn.setProperty("class", "TabButtonActive" if index == i else "TabButton")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Нижняя панель не имеет смысла на вкладках Flatpak и AppImage
        show_bottom = index < 3 or index == 6
        self.recommended_btn.setVisible(show_bottom)
        self.apply_btn.setVisible(show_bottom)
        self.bottom_line.setVisible(show_bottom)
        if index == 0:
            self._refresh_flathub_mirror_visibility()
        if index == 2:
            self.update_theme_checkmarks()

        # Перечитываем состояние карточек при входе на вкладку: флаги могли
        # измениться после выполненных операций (например, установки Flatpak).
        if index in (0, 1, 2):
            for card in self.get_all_cards():
                if hasattr(card, 'load_state'):
                    card.load_state()

    def get_all_cards(self):
        cards = []
        if hasattr(self.maintenance_page, 'cards'):
            cards.extend(self.maintenance_page.cards)
        if hasattr(self.fixes_page, 'cards'):
            cards.extend(self.fixes_page.cards)
        if hasattr(self.appearance_page, 'cards'):
            cards.extend(self.appearance_page.cards)
        return cards

    def get_mirror_card(self):
        for card in self.get_all_cards():
            if isinstance(card, MirrorCard):
                return card
        return None

    def get_flathub_mirror_card(self):
        for card in self.get_all_cards():
            if isinstance(card, FlathubMirrorCard):
                return card
        return None

    def toggle_recommended(self):
        cards = self.get_all_cards()
        if not self.recommended_state:
            for card in cards:
                if hasattr(card, 'install_cb') and hasattr(card, 'script_name'):
                    if card.script_name in self.recommended_scripts:
                        card.install_cb.setChecked(True)
            self.recommended_state = True
        else:
            for card in cards:
                if hasattr(card, 'install_cb') and hasattr(card, 'script_name'):
                    if card.script_name in self.recommended_scripts:
                        card.install_cb.setChecked(False)
            self.recommended_state = False
        self.update_maint_master_state()

    def update_maint_master_state(self, state=None):
        if not hasattr(self, 'maint_target_cards') or not hasattr(self, 'maint_master_cb'):
            return
        checked = sum(1 for c in self.maint_target_cards if c.install_cb.isChecked())
        total = len(self.maint_target_cards)
        if checked == 0:
            new_state = Qt.CheckState.Unchecked
        elif checked == total:
            new_state = Qt.CheckState.Checked
        else:
            new_state = Qt.CheckState.PartiallyChecked
        self.maint_master_cb.blockSignals(True)
        self.maint_master_cb.setCheckState(new_state)
        self.maint_master_cb.blockSignals(False)

    def on_maint_master_clicked(self, checked):
        for card in self.maint_target_cards:
            card.install_cb.blockSignals(True)
            card.install_cb.setChecked(checked)
            card.install_cb.blockSignals(False)
            state_val = Qt.CheckState.Checked.value if checked else Qt.CheckState.Unchecked.value
            card.on_install_changed(state_val)
        self.update_maint_master_state()

    def apply_actions(self):
        actions_dir = get_actions_dir()
        scripts_dir = get_scripts_dir()
        clear_actions_dir()

        # Установка рекомендованных пакетов работает один раз — уточняем список
        for page in [self.maintenance_page, self.fixes_page, self.appearance_page]:
            for card in page.cards:
                if getattr(card, 'script_name', '') == "07_install_packages_action.sh" \
                        and hasattr(card, 'install_cb') and card.install_cb.isChecked():
                    answer = QMessageBox.question(
                        self, "Установка рекомендованных пакетов",
                        f"Будут установлены пакеты.\n\nАктивный список: {packages.get_active_label()}.\n\n"
                        "Изменить список можно в меню в верхнем левом углу окна,\n"
                        "после чего нажать «Применить» ещё раз.\n\n"
                        "Продолжить с текущим списком?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No)
                    if answer != QMessageBox.StandardButton.Yes:
                        card.install_cb.setChecked(False)

        for page in [self.maintenance_page, self.fixes_page, self.appearance_page]:
            for card in page.cards:
                if hasattr(card, 'install_cb') and card.install_cb.isChecked():
                    script_src = os.path.join(scripts_dir, card.script_name)
                    action_path = os.path.join(actions_dir, card.script_name)
                    if os.path.exists(script_src) and not os.path.exists(action_path):
                        shutil.copy2(script_src, action_path)
                if hasattr(card, 'rollback_cb') and card.rollback_cb.isChecked():
                    script_src = os.path.join(scripts_dir, card.rollback_script_name)
                    action_path = os.path.join(actions_dir, card.rollback_script_name)
                    if os.path.exists(script_src) and not os.path.exists(action_path):
                        shutil.copy2(script_src, action_path)

        update_system_checked = False
        for card in self.maintenance_page.cards:
            if hasattr(card, 'script_name') and card.script_name == "05_update_system_action.sh":
                if hasattr(card, 'install_cb') and card.install_cb.isChecked():
                    update_system_checked = True
                break

        if update_system_checked:
            for update_script in (
                "06_update_eepm_action.sh",
                "10_update_flatpak_action.sh",
                "20_update_stplr_action.sh",
                "30_update_appimage_action.sh",
            ):
                script_src = os.path.join(scripts_dir, update_script)
                action_path = os.path.join(actions_dir, update_script)
                if os.path.exists(script_src) and not os.path.exists(action_path):
                    shutil.copy2(script_src, action_path)


        mirror_card = self.get_mirror_card()
        if mirror_card:
            selected_script = mirror_card.get_selected_mirror_script()
            if selected_script:
                script_src = os.path.join(scripts_dir, selected_script)
                action_path = os.path.join(actions_dir, selected_script)
                if os.path.exists(script_src) and not os.path.exists(action_path):
                    shutil.copy2(script_src, action_path)

        if self._has_flatpak():
            flathub_mirror_card = self.get_flathub_mirror_card()
            if flathub_mirror_card:
                selected_script = flathub_mirror_card.get_selected_mirror_script()
                if selected_script:
                    script_src = os.path.join(scripts_dir, selected_script)
                    action_path = os.path.join(actions_dir, selected_script)
                    if os.path.exists(script_src) and not os.path.exists(action_path):
                        shutil.copy2(script_src, action_path)

        # Управление sudo — выбранный вариант кладём в очередь
        if hasattr(self, 'sudo_page'):
            for script_name in self.sudo_page.selected_scripts():
                script_src = os.path.join(scripts_dir, script_name)
                action_path = os.path.join(actions_dir, script_name)
                if os.path.exists(script_src) and not os.path.exists(action_path):
                    shutil.copy2(script_src, action_path)


        action_files = [f for f in os.listdir(actions_dir) if f.endswith('.sh') and f != '99_final.sh']
        if not action_files:
            QMessageBox.information(self, "Нет действий", "Нет действий для применения.")
            return

        final_script_src = os.path.join(scripts_dir, '99_final.sh')
        final_script_dst = os.path.join(actions_dir, '99_final.sh')
        if os.path.exists(final_script_src) and not os.path.exists(final_script_dst):
            shutil.copy2(final_script_src, final_script_dst)

        # Активный список пакетов для скрипта 07 (он запускается из /tmp)
        os.environ['AKH_PACKAGES_FILE'] = packages.get_active_path()

        self.current_worker = ActionWorker(actions_dir)
        self.current_worker.finished.connect(self.on_actions_finished)
        self.current_worker.start()

    def on_actions_finished(self):
        if hasattr(self.maintenance_page, '_closing') and self.maintenance_page._closing: return
        if hasattr(self.fixes_page, '_closing') and self.fixes_page._closing: return

        # Сбрасываем флаг обновления списков пакетов. 99_final.sh делает это сам,
        # но если пользователь просто закрыл терминал, он не отработает — и без
        # этой строки следующий запуск получил бы устаревший флаг.
        try:
            os.remove(os.path.join(get_state_dir(), 'apt-get_update.flag'))
        except OSError:
            pass

        actions_dir = get_actions_dir()
        scripts_dir = get_scripts_dir()
        final_path = os.path.join(actions_dir, '99_final.sh')
        if os.path.exists(final_path): os.remove(final_path)

        remaining = [f for f in os.listdir(actions_dir) if f.endswith('.sh')]
        if not remaining:
            self.reinitialize_program()
            return

        msg_box = QMessageBox()
        msg_box.setWindowTitle("Не все действия выполнены")
        msg_box.setText(f"Остались невыполненные действия:\n\n{self._action_list_text(sorted(remaining))}\n\nВыполнить их ещё раз?")
        msg_box.setInformativeText("При повторе будет произведена повторная попытка выполнить оставшиеся действия.")
        continue_btn = msg_box.addButton("Повторить", QMessageBox.ButtonRole.YesRole)
        cancel_btn = msg_box.addButton("Отменить", QMessageBox.ButtonRole.NoRole)
        msg_box.setDefaultButton(continue_btn)
        msg_box.exec()

        if msg_box.clickedButton() == continue_btn:
            final_script_src = os.path.join(scripts_dir, '99_final.sh')
            final_script_dst = os.path.join(actions_dir, '99_final.sh')
            if os.path.exists(final_script_src) and not os.path.exists(final_script_dst):
                shutil.copy2(final_script_src, final_script_dst)
            self.current_worker = ActionWorker(actions_dir)
            self.current_worker.finished.connect(self.on_actions_finished)
            self.current_worker.start()
        else:
            self.reinitialize_program()

    def _action_list_text(self, scripts):
        """Преобразует имена оставшихся скриптов в список действий
        с описаниями из карточек. Для скриптов без карточки — имя файла."""
        titles = {}
        cards = list(self.get_all_cards())
        if hasattr(self, 'sudo_page'):
            cards.append(self.sudo_page)
        for card in cards:
            if hasattr(card, 'desc_label') and hasattr(card, 'script_name'):
                titles[card.script_name] = card.desc_label.text()
                if hasattr(card, 'rollback_script_name') and card.rollback_script_name:
                    titles[card.rollback_script_name] = "Откат: " + card.desc_label.text()

        lines = []
        for script in scripts:
            title = titles.get(script)
            if not title:
                title = SCRIPT_TITLES.get(script)
            if not title:
                title = script.replace('_action.sh', '').replace('_rollback.sh', '')
            lines.append(f"  • {title}")
        return "\n".join(lines)

    def reinitialize_program(self):
        clear_actions_dir()
        for card in self.get_all_cards():
            if hasattr(card, 'install_cb'):
                card.install_cb.blockSignals(True)
                card.install_cb.setChecked(False)
                card.install_cb.blockSignals(False)
            if hasattr(card, 'rollback_cb'):
                card.rollback_cb.blockSignals(True)
                card.rollback_cb.setChecked(False)
                card.rollback_cb.blockSignals(False)
        self.run_check_state()
        for card in self.get_all_cards():
            if hasattr(card, 'load_state'): card.load_state()

        mirror_card = self.get_mirror_card()
        if mirror_card and hasattr(mirror_card, 'none_radio'):
            mirror_card.none_radio.blockSignals(True)
            mirror_card.none_radio.setChecked(True)
            mirror_card.none_radio.blockSignals(False)
            if hasattr(mirror_card, 'load_state'): mirror_card.load_state()

        flathub_mirror_card = self.get_flathub_mirror_card()
        if flathub_mirror_card and hasattr(flathub_mirror_card, 'none_radio'):
            flathub_mirror_card.none_radio.blockSignals(True)
            flathub_mirror_card.none_radio.setChecked(True)
            flathub_mirror_card.none_radio.blockSignals(False)
            if hasattr(flathub_mirror_card, 'load_state'): flathub_mirror_card.load_state()

        # Обновляем вкладку «Управление sudo» (её нет в get_all_cards)
        if hasattr(self, 'sudo_page'):
            self.sudo_page.refresh_state()

        self.recommended_state = False
        self.update_maint_master_state()

    def _check_leftover_restore_cache(self):
        """Если после прерванного восстановления Flatpak остался каталог-кэш,
        предложить его удалить: он занимает много места и больше не нужен."""
        sys_dir = '/var/tmp/alt-kde-helper-restore'
        home_dir = os.path.expanduser('~/.cache/alt-kde-helper/restore')

        has_sys = os.path.isdir(sys_dir)
        has_home = os.path.isdir(home_dir)
        if not has_sys and not has_home:
            return

        size = 0
        if has_sys:
            size += du_sb(sys_dir)
        if has_home:
            size += du_sb(home_dir)
        size_text = f"~{human_size(size)}" if size > 0 else "несколько гигабайт"

        msg = ("После неудачного восстановления приложений Flatpak из архива\n"
               "осталась большая временная папка с данными.\n\n"
               f"Она больше не нужна (занимает около {size_text}), но не была удалена,\n"
               "потому что операция была прервана.\n\n"
               "Удалить её?")
        answer = QMessageBox.warning(
            self, "Остатки восстановления Flatpak", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer != QMessageBox.StandardButton.Yes:
            return

        # Пользовательскую папку удаляем без пароля, системную — через pkexec.
        if has_home:
            shutil.rmtree(home_dir, ignore_errors=True)
        if has_sys:
            subprocess.run(['pkexec', 'rm', '-rf', sys_dir], check=False)

    def fix_transparent_theme(self):
        """Разовая проверка: осталась ли одна прозрачная тема вместо двух.

        При переходе с 2.4.6 в домашнем каталоге могла остаться лишь одна
        «тонкая» копия темы Breeze. Скрипт показывает подсказку выключить и
        снова включить опцию; сам ничего не меняет и в очередь не входит.
        """
        script = os.path.join(get_scripts_dir(), 'fix_transparent_theme.sh')
        if os.path.exists(script):
            subprocess.run(['bash', script], capture_output=True)

    def run_check_state(self):
        scripts_dir = get_scripts_dir()
        check_script = os.path.join(scripts_dir, 'check_state.sh')
        if os.path.exists(check_script):
            subprocess.run(['bash', check_script], capture_output=True)

    def show_help(self):
        if self.help_dialog is None:
            self.help_dialog = HelpDialog(self)
        self.help_dialog.show()
        self.help_dialog.raise_()
        self.help_dialog.activateWindow()

    def show_about(self):
        QMessageBox.about(self, "О программе Alt KDE Helper",
            f"<b>Alt KDE Helper</b><br><br>"
            f"Версия: {get_version()}<br><br>"
            "Программа для настройки и обслуживания<br>"
            "ALT Linux 11 с рабочим столом KDE6<br><br>"
            "Автор: kullibbin<br>"
            "<a href='mailto:kullibbin@gmail.com'>kullibbin@gmail.com</a><br><br>"
            "<a href='https://t.me/Alt_KDE_Helper'>Telegram-канал</a> (новости и поддержка)<br><br>"
            "<a href='https://github.com/kullibbin-hub/alt-kde-helper'>GitHub</a>")

    def show_donate_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Поддержать разработчика")
        dialog.setMinimumWidth(400)

        layout = QVBoxLayout()
        layout.setSpacing(10)

        title = QLabel("<b>Спасибо, что пользуетесь Alt KDE Helper!</b>")
        title.setStyleSheet("font-size: 14px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        text = QLabel(
            "Если программа сэкономила вам время и сделала систему удобнее,     \n"
            "вы можете поддержать автора донатом.\n"
            "Это помогает выделять время на тестирование,\n"
            "исправление багов и разработку новых функций."
        )
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(text)

        layout.addSpacing(10)

        # Путь к картинке с QR-кодом
        qr_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'donate_qr.png')

        if os.path.exists(qr_path):
            pixmap = QPixmap(qr_path)
            # Если картинка слишком большая, уменьшаем её до 250x250
            if pixmap.width() > 250:
                pixmap = pixmap.scaled(250, 250, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            qr_label = QLabel()
            qr_label.setPixmap(pixmap)
            qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(qr_label)

            qr_hint = QLabel("Отсканируйте QR-код в приложении вашего банка (СБП)")
            qr_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(qr_hint)
        else:
            # Если картинки нет, выводим заглушку
            fallback = QLabel("<i>(QR-код временно недоступен)</i>")
            fallback.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(fallback)

        layout.addSpacing(15)

        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

        dialog.setLayout(layout)
        dialog.exec()

    def check_updates_background(self):
        import urllib.request, json, subprocess
        current_version = get_version()
        try:
            req = urllib.request.Request("https://api.github.com/repos/kullibbin-hub/alt-kde-helper/releases/latest", headers={"User-Agent": "Alt KDE Helper"})
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                latest_version = data.get("tag_name", "").lstrip("v")
                if latest_version and latest_version > current_version:
                    subprocess.Popen(["kdialog", "--passivepopup", f"Доступна новая версия Alt KDE Helper: {latest_version}\nПерейдите в меню → Проверить обновление.", "5"])
        except: pass

    def check_for_updates(self):
        import urllib.request, json, subprocess, os, sys
        current_version = get_version()
        try:
            req = urllib.request.Request("https://api.github.com/repos/kullibbin-hub/alt-kde-helper/releases/latest", headers={"User-Agent": "Alt KDE Helper"})
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                latest_version = data.get("tag_name", "").lstrip("v")
                release_url = data.get("html_url", "")
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось проверить обновления:\n{str(e)}")
            return

        if not latest_version:
            QMessageBox.warning(self, "Ошибка", "Не удалось определить версию на GitHub")
            return
        if latest_version <= current_version:
            QMessageBox.information(self, "Обновлений нет", f"У вас последняя версия {current_version}")
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Доступно обновление")
        msg.setText(f"Доступна новая версия: {latest_version}\n\nВаша версия: {current_version}")
        msg.setInformativeText("Установить обновление?")
        install_btn = msg.addButton("Установить", QMessageBox.ButtonRole.AcceptRole)
        msg.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(install_btn)
        msg.exec()

        if msg.clickedButton() != install_btn: return

        download_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        if not download_dir:
            download_dir = os.path.expanduser("~")

        rpm_filename = f"alt-kde-helper-{latest_version}-alt1.noarch.rpm"
        rpm_path = os.path.join(download_dir, rpm_filename)
        rpm_url = f"https://github.com/kullibbin-hub/alt-kde-helper/releases/download/v{latest_version}/{rpm_filename}"

        cmd = ("pause() { echo ''; echo 'Нажмите любую клавишу для выхода...'; read -n 1; } ; "
               "fail() { echo -e \"\\033[1;31m❌ $1\\033[0m\"; pause; exit 1; } ; "
               "echo -e \"\\033[1;36m========================================\\033[0m\" ; "
               "echo -e \"\\033[1;36mОбновление Alt KDE Helper\\033[0m\" ; "
               "echo -e \"\\033[1;36m========================================\\033[0m\" ; "
               "echo '' ; "
               "echo -e \"\\033[1;33m→ Скачивание пакета...\\033[0m\" ; "
               f"wget -q -O '{rpm_path}' '{rpm_url}' || fail 'Не удалось скачать пакет' ; "
               "echo -e \"\\033[1;33m→ Проверка скачанного пакета...\\033[0m\" ; "
               f"rpm -K '{rpm_path}' >/dev/null 2>&1 || fail 'Пакет повреждён или скачан не полностью' ; "
               "if ! rpm -q fzf &>/dev/null ; then "
               "  echo -e \"\\033[1;33m→ Обновление списка пакетов...\\033[0m\" ; "
               "  akhdo apt-get update || fail 'Не удалось обновить список пакетов' ; "
               "  echo -e \"\\033[1;33m→ Установка fzf (нужен для выбора зеркала)...\\033[0m\" ; "
               "  akhdo apt-get install -y fzf || fail 'Не удалось установить fzf' ; "
               "fi ; "
               "echo -e \"\\033[1;33m→ Установка обновления...\\033[0m\" ; "
               f"akhdo bash -c \"rpm -e --nodeps alt-kde-helper && rpm -i '{rpm_path}'\" || fail 'Не удалось установить пакет' ; "
               f"NEWVER=$(rpm -q --qf '%{{VERSION}}' alt-kde-helper 2>/dev/null) ; "
               f"[ \"$NEWVER\" = \"{latest_version}\" ] || fail 'Пакет не обновился' ; "
               "echo '' ; "
               "echo -e \"\\033[1;32m✅ Обновление установлено успешно\\033[0m\" ; "
               f"echo -e \"\\033[1;37mПакет сохранён в: {rpm_path}\\033[0m\" ; "
               "pause")

        # Установка пакета — через akhdo-session (один запрос пароля)
        session = get_helper('akhdo-session')
        if os.path.exists(session):
            update_cmd = [session, 'bash', '-c', cmd]
        else:
            update_cmd = ['bash', '-c', cmd]
        BUSY.acquire()
        try:
            process = subprocess.Popen(
                ['konsole', '--separate', '--title', 'Установка обновления', '-e'] + update_cmd,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            process.wait()
            rc = process.returncode
        finally:
            BUSY.release()

        if rc == 0:
            restart_msg = QMessageBox(self)
            restart_msg.setWindowTitle("Обновление установлено")
            restart_msg.setText(f"Пакет скачан в:\n{rpm_path}\n\nОбновление до версии {latest_version} установлено успешно!")
            restart_msg.setInformativeText("Для применения изменений перезапустите программу.")
            restart_btn = restart_msg.addButton("Перезапустить", QMessageBox.ButtonRole.AcceptRole)
            restart_msg.addButton("Закрыть", QMessageBox.ButtonRole.RejectRole)
            restart_msg.setDefaultButton(restart_btn)
            restart_msg.exec()
            if restart_msg.clickedButton() == restart_btn:
                os.execv(sys.executable, [sys.executable] + sys.argv)
        else:
            QMessageBox.critical(self, "Ошибка", "Не удалось установить обновление. Подробности смотрите в терминале.")

    def on_source_changed(self, value):
        packages.save_active_source(value)
        self.update_packages_card()

    def update_packages_card(self):
        text = (f"Устанавливает пакеты. Активный список: {packages.get_active_label()}\n"
                "Список можно редактировать через меню в верхнем левом углу окна приложения")
        for page in [self.maintenance_page, self.fixes_page, self.appearance_page]:
            for card in page.cards:
                if getattr(card, 'script_name', '') == "07_install_packages_action.sh":
                    card.desc_label.setToolTip(text)

    def edit_packages_list(self):
        if packages.load_active_source() == 'default':
            self.show_default_list()
        else:
            packages.open_in_editor(packages.get_user_path())

    def show_default_list(self):
        path = packages.get_shipped_default_path()
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось прочитать список:\n{e}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Список пакетов по умолчанию")
        dialog.resize(700, 600)

        layout = QVBoxLayout()
        info = QLabel("Список доступен только для чтения.\n"
                      "Строки можно выделить и скопировать, а затем вставить в свой список.")
        info.setWordWrap(True)
        layout.addWidget(info)

        view = QPlainTextEdit()
        view.setPlainText(content)
        view.setReadOnly(True)
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(view, 1)

        btn_layout = QHBoxLayout()
        copy_btn = QPushButton("Копировать всё")
        save_btn = QPushButton("Сохранить как…")
        close_btn = QPushButton("Закрыть")
        btn_layout.addStretch()
        btn_layout.addWidget(copy_btn)
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)
        dialog.setLayout(layout)

        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(content))
        save_btn.clicked.connect(lambda: self.save_default_list(content))
        close_btn.clicked.connect(dialog.accept)

        dialog.exec()

    def save_default_list(self, content):
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить список по умолчанию",
            os.path.expanduser("~/default_packages.txt"),
            "Текстовые файлы (*.txt)")
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось сохранить файл:\n{e}")

    def recreate_packages_list(self):
        answer = QMessageBox.warning(
            self, "Пересоздание списка",
            "Ваш текущий список пакетов будет заменён списком по умолчанию.\n\n"
            "Если вы не хотите терять текущий список — нажмите «Отмена» и выберите\n"
            "в меню пункт «Список по умолчанию»: он будет использоваться\n"
            "и для просмотра, и для установки, а ваш список останется нетронутым.\n\n"
            "Пересоздать список?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            packages.reset_user_list()
            QMessageBox.information(self, "Готово", "Список пакетов пересоздан по умолчанию.")

    def open_packages_folder(self):
        config_dir = get_config_dir()
        os.makedirs(config_dir, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(config_dir))

    def restart_plasmashell(self):
        import time
        # 1. Принудительно завершаем текущий plasmashell (вне зависимости от того,
        #    под каким юнитом он работает — plasma-plasmashell.service,
        #    app-plasmashell@<uuid> или запущен вручную).
        #    SIGKILL гарантированно освобождает org.kde.plasmashell.
        subprocess.run(['killall', '-9', 'plasmashell'], capture_output=True)
        # 2. Ждём, пока процесс реально исчезнет (SIGKILL мгновенен, но ядру
        #    нужно время, чтобы убрать процесс и закрыть его дескрипторы).
        for _ in range(50):
            if subprocess.run(['pgrep', '-x', 'plasmashell'], capture_output=True).returncode != 0:
                break
            time.sleep(0.1)
        # 3. Сбрасываем возможное состояние failed (если сервис ранее
        #    исчерпал StartLimitBurst=3).
        subprocess.run(
            ['systemctl', '--user', 'reset-failed', 'plasma-plasmashell.service'],
            capture_output=True
        )
        # 4. Поднимаем plasmashell под systemd-юнитом. После этого он
        #    управляется через plasma-plasmashell.service, и стандартная
        #    команда `systemctl --user restart plasma-plasmashell.service`
        #    работает у всех приложений.
        try:
            subprocess.run(
                ['systemctl', '--user', 'restart', 'plasma-plasmashell.service'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60
            )
        except subprocess.TimeoutExpired:
            pass

    def on_apply_editable_tray(self):
        target_file = os.path.expanduser(f'~/.config/{PANEL_CONFIG_FILENAME}')
        if not os.path.exists(PRESET_FILE_PATH):
            QMessageBox.critical(self, "Ошибка", f"Файл пресета не найден:\n{PRESET_FILE_PATH}")
            return
        try:
            shutil.copy2(PRESET_FILE_PATH, target_file)
            self.restart_plasmashell()
            QMessageBox.information(self, "Готово", "Пресет с редактируемым треем применён.\nПанель перезапущена.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось применить пресет:\n{e}")

    def on_save_panel_settings(self):
        source_file = os.path.expanduser(f'~/.config/{PANEL_CONFIG_FILENAME}')
        if not os.path.exists(source_file):
            QMessageBox.warning(self, "Ошибка", f"Файл настроек панели не найден:\n{source_file}\nНечего сохранять.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Сохранить настройки панели", os.path.expanduser("~/"), "Архив tar.gz (*.tar.gz)", options=QFileDialog.Option.DontUseNativeDialog)
        if not file_path: return
        if not file_path.endswith('.tar.gz'): file_path += '.tar.gz'
        try:
            with tarfile.open(file_path, 'w:gz') as tar:
                tar.add(source_file, arcname=PANEL_CONFIG_FILENAME)
            QMessageBox.information(self, "Готово", f"Настройки панели сохранены в:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить настройки:\n{e}")

    def on_load_panel_settings(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Загрузить настройки панели", os.path.expanduser("~/"), "Архив tar.gz (*.tar.gz)", options=QFileDialog.Option.DontUseNativeDialog)
        if not file_path or not os.path.exists(file_path):
            if file_path: QMessageBox.critical(self, "Ошибка", f"Файл не найден:\n{file_path}")
            return
        try:
            with tarfile.open(file_path, 'r:gz') as tar:
                members = tar.getnames()
                found = any(os.path.basename(member) == PANEL_CONFIG_FILENAME for member in members)
                if not found:
                    QMessageBox.critical(self, "Ошибка", f"В архиве не найден файл {PANEL_CONFIG_FILENAME}.\nЭто не архив настроек панели.")
                    return
                tar.extractall(path=os.path.expanduser('~/.config'), filter='data')
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось распаковать архив:\n{e}")
            return
        self.restart_plasmashell()
        QMessageBox.information(self, "Готово", "Настройки панели загружены.\nПанель перезапущена.")

    def on_reset_panel_default(self):
        reply = QMessageBox.question(self, "Подтверждение", "Добавленные вручную виджеты будут удалены.\n\nПродолжить?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        target_file = os.path.expanduser(f'~/.config/{PANEL_CONFIG_FILENAME}')
        try:
            if os.path.exists(target_file): os.remove(target_file)
            self.restart_plasmashell()
            QMessageBox.information(self, "Готово", "Расположение виджетов возвращено к заводским настройкам.\nПанель перезапущена.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сбросить настройки:\n{e}")

    def _is_dark_windows(self):
        """Проверяет, темные ли сейчас окна (для выбора правильных иконок)."""
        colorscheme = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', 'ColorScheme'], capture_output=True, text=True).stdout.strip().lower()
        return "dark" in colorscheme

    def _refresh_icons(self):
        """Очищает кэш иконок и перезапускает плазму."""
        subprocess.run(['rm', '-f', os.path.expanduser('~/.cache/icon-cache.kcache')])
        subprocess.run(['kbuildsycoca6', '--noincremental'], capture_output=True)
        subprocess.run(['qdbus-qt6', 'org.kde.KWin', '/KWin', 'org.kde.KWin.reconfigure'], capture_output=True)
        self.restart_plasmashell()

    def _kread(self, file, group, key):
        """Читает одну настройку KDE. Возвращает строку (пустую при ошибке)."""
        try:
            r = subprocess.run(
                ['kreadconfig6', '--file', file, '--group', group, '--key', key],
                capture_output=True, text=True, timeout=5
            )
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""


    def update_theme_checkmarks(self):
        if not hasattr(self.appearance_page, 'btn_modern_light'):
            return

        # 1. Читаем текущее состояние системы
        icons        = self._kread('kdeglobals', 'Icons',   'Theme').lower()
        colorscheme  = self._kread('kdeglobals', 'General', 'ColorScheme').lower()
        theme        = self._kread('plasmarc',   'Theme',   'name').lower()
        widget_style = self._kread('kdeglobals', 'KDE',     'widgetStyle').lower()

        is_breeze_ui = (widget_style == 'breeze')
        is_light_win = colorscheme in ('breezelight', 'breeze')
        is_dark_win  = (colorscheme == 'breezedark')

        # 2. Условия для кнопок цвета.
        #    Если theme == 'default' — ни одна кнопка цвета не загорится (это правильно).
        light_active = (theme == 'default')     and is_light_win and is_breeze_ui
        mixed_active = (theme == 'breeze-dark') and is_light_win and is_breeze_ui
        dark_active  = (theme == 'breeze-dark') and is_dark_win  and is_breeze_ui

        # 3. Условия для кнопок иконок (breeze-dark и altos-dark тоже засчитываются)
        is_breeze_icon = 'breeze'  in icons
        is_alt_icon    = 'altos'   in icons
        is_papirus_icon = 'papirus' in icons

        # 4. Условие для сброса — строгое (иконки именно breeze, не breeze-dark)
        is_default = (theme == 'default'
                    and colorscheme == 'breezeclassic'
                    and icons == 'breeze')

        # 5. Функция оформления кнопки
        def set_active(btn, text, active):
            if active:
                btn.setText('✓ ' + text)
                btn.setProperty("active", "true")
            else:
                btn.setText(text)
                btn.setProperty("active", "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # 6. Применяем к каждой кнопке
        set_active(self.appearance_page.btn_modern_light,
                'Светлая панель и светлые окна', light_active)
        set_active(self.appearance_page.btn_modern_mixed,
                'Тёмная панель и светлые окна', mixed_active)
        set_active(self.appearance_page.btn_modern_dark,
                'Тёмная панель и тёмные окна', dark_active)

        set_active(self.appearance_page.btn_icons_breeze,
                'Значки Breeze', is_breeze_icon)
        set_active(self.appearance_page.btn_icons_alt,
                'Значки ALT Linux', is_alt_icon)
        set_active(self.appearance_page.btn_icons_papirus,
                'Значки Papirus', is_papirus_icon)

        set_active(self.appearance_page.btn_reset_ui,
                'Вернуть настройки тем по умолчанию', is_default)



    def on_apply_breeze_icons(self):
        is_dark = self._is_dark_windows()
        icon_name = "breeze-dark" if is_dark else "breeze"
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme', icon_name])
        self._refresh_icons()
        self.update_theme_checkmarks()

    def on_apply_alt_icons(self):
        res = subprocess.run(['rpm', '-q', 'icon-theme-altos'], capture_output=True)
        if res.returncode != 0:
            reply = QMessageBox.question(self, "Иконки не найдены",
                "Для применения настроек требуются иконки ALT Linux, но они не найдены в системе.\n\n"
                "Установить их сейчас? (Потребуется подключение к интернету)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)
            if reply != QMessageBox.StandardButton.Yes: return
            BUSY.acquire()
            try:
                success = self._install_icons_via_konsole('install_altlinux_icons.sh', 'Установка иконок ALT Linux')
                if not success:
                    QMessageBox.critical(self, "Ошибка", "Не удалось установить пакет. Применение отменено.")
                    return
            finally:
                BUSY.release()

        is_dark = self._is_dark_windows()
        target_icon = "altos-dark" if is_dark else "altos"
        icon_dirs = ["/usr/share/icons", "/usr/local/share/icons", os.path.expanduser("~/.local/share/icons")]
        new_icons = None

        # Сначала ищем папку с точным именем темы
        for d in icon_dirs:
            if os.path.exists(d):
                for item in os.listdir(d):
                    if os.path.isdir(os.path.join(d, item)) and item.lower() == target_icon.lower():
                        new_icons = item
                        break
            if new_icons:
                break

        # Затем — любую папку с «altos» в имени (иконки altos ставятся только из репозитория)
        if not new_icons:
            for d in icon_dirs:
                if os.path.exists(d):
                    for item in os.listdir(d):
                        if os.path.isdir(os.path.join(d, item)) and 'altos' in item.lower():
                            new_icons = item
                            break
                if new_icons:
                    break

        if not new_icons:
            QMessageBox.critical(self, "Ошибка", "Иконки ALT Linux не были установлены.\nПрименение отменено.")
            return

        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme', new_icons])
        self._refresh_icons()
        self.update_theme_checkmarks()

    def _install_icons_via_konsole(self, script_name, title):
        """Запускает скрипт установки иконок в konsole. Возвращает True при успехе."""
        script = os.path.join(get_scripts_dir(), script_name)
        session = get_helper('akhdo-session')
        if os.path.exists(session):
            konsole_cmd = [session, 'bash', script]
        else:
            konsole_cmd = ['bash', script]
        process = subprocess.Popen(
            ['konsole', '--separate', '--title', title, '-e'] + konsole_cmd
        )
        process.wait()
        return process.returncode == 0

    def on_apply_papirus_icons(self):
        is_dark = self._is_dark_windows()
        target_icon = "Papirus-Dark" if is_dark else "Papirus"
        papirus_theme_name = None
        icon_dirs = ["/usr/share/icons", "/usr/local/share/icons", os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons")]

        for d in icon_dirs:
            if os.path.exists(d):
                for item in os.listdir(d):
                    if os.path.isdir(os.path.join(d, item)) and item.lower() == target_icon.lower():
                        papirus_theme_name = item
                        break
            if papirus_theme_name: break

        if not papirus_theme_name:
            for d in icon_dirs:
                if os.path.exists(d):
                    for item in os.listdir(d):
                        if 'papirus' in item.lower() and os.path.isdir(os.path.join(d, item)):
                            papirus_theme_name = item
                            break
                if papirus_theme_name: break

        if not papirus_theme_name:
            reply = QMessageBox.question(self, "Иконки не найдены",
                "Для применения настроек требуются иконки Papirus, но они не найдены в системе.\n\n"
                "Установить их сейчас? (Потребуется подключение к интернету)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)
            if reply != QMessageBox.StandardButton.Yes: return
            BUSY.acquire()
            try:
                success = self._install_icons_via_konsole('install_papirus_icons.sh', 'Установка иконок Papirus')
                if not success:
                    QMessageBox.critical(self, "Ошибка", "Не удалось установить иконки Papirus.\nПрименение отменено.")
                    return
            finally:
                BUSY.release()
            for d in icon_dirs:
                if os.path.exists(d):
                    for item in os.listdir(d):
                        if os.path.isdir(os.path.join(d, item)) and item.lower() == target_icon.lower():
                            papirus_theme_name = item
                            break
                if papirus_theme_name: break
            if not papirus_theme_name:
                QMessageBox.critical(self, "Ошибка", "Иконки Papirus не были установлены.\nПрименение отменено.")
                return

        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme', papirus_theme_name])
        self._refresh_icons()
        self.update_theme_checkmarks()

    def on_reset_to_default(self):
        # 0. Сначала откатываем прозрачную панель Breeze: удаляем
        #    сгенерированные темы из ~/.local/share/plasma/desktoptheme,
        #    чтобы к моменту переключения на default не осталось наших файлов.
        rollback = os.path.join(get_scripts_dir(), '40_breeze_transparent_rollback.sh')
        if os.path.exists(rollback):
            subprocess.run(['bash', rollback], capture_output=True)

        # 1. Удаляем ColorScheme, чтобы plasma-apply-colorscheme
        #    не сказал "уже используется" и не пропустил запись цветов
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'General', '--key', 'ColorScheme', '--delete'])

        # 2. Применяем схему — физически перезапишет [Colors:*] в kdeglobals
        res = subprocess.run(['plasma-apply-colorscheme', 'BreezeClassic'],
                             capture_output=True)
        if res.returncode != 0:
            # fallback: хотя бы ключ запишем
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                            '--group', 'General', '--key', 'ColorScheme',
                            'BreezeClassic'])

        # 3. Всё ниже — ПОСЛЕ plasma-apply-colorscheme
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'Icons', '--key', 'Theme', 'breeze'])
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'KDE', '--key', 'widgetStyle', 'Breeze'])
        subprocess.run(['kwriteconfig6', '--file', 'plasmarc',
                        '--group', 'Theme', '--key', 'name', 'default'])
        subprocess.run(['kwriteconfig6', '--file', 'kwinrc',
                        '--group', 'org.kde.kdecoration2', '--key', 'library',
                        'org.kde.breeze'])
        subprocess.run(['kwriteconfig6', '--file', 'kwinrc',
                        '--group', 'org.kde.kdecoration2', '--key', 'theme',
                        'Breeze'])

        # 4. WM-цвета — эталонные значения из свежего профиля.
        #    После plasma-apply-colorscheme, потому что он пишет [WM].
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'WM', '--key', 'activeBackground', '71,80,87'])
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'WM', '--key', 'activeForeground', '252,252,252'])
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'WM', '--key', 'inactiveBackground', '239,240,241'])
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals',
                        '--group', 'WM', '--key', 'inactiveForeground', '189,195,199'])

        # 5. Кэш + рестарт плазмы
        self._refresh_icons()

        # 6. Обновить индикаторы на кнопках
        self.update_theme_checkmarks()

        # 7. BreezeClassic — светлые окна, программа тоже светлая
        QApplication.instance().setStyleSheet(get_stylesheet(force_dark=False))
        # 8. Перечитать состояние: check_state + load_state для карточек,
        #    чтобы зелёная отметка «Breeze с более прозрачной панелью» снялась.
        self.reinitialize_program()

    def on_apply_modern_ui(self, mode="mixed"):
        # 1. Ищем иконки Papirus
        icon_dirs = [
            "/usr/share/icons",
            "/usr/local/share/icons",
            os.path.expanduser("~/.local/share/icons"),
            os.path.expanduser("~/.icons")
        ]

        target_icon_name = "Papirus-Dark" if mode == "dark" else "Papirus"
        target_icon_lower = target_icon_name.lower()

        papirus_theme_name = None
        for d in icon_dirs:
            if os.path.exists(d):
                for item in os.listdir(d):
                    if os.path.isdir(os.path.join(d, item)) and item.lower() == target_icon_lower:
                        papirus_theme_name = item
                        break
            if papirus_theme_name:
                break

        if not papirus_theme_name:
            for d in icon_dirs:
                if os.path.exists(d):
                    for item in os.listdir(d):
                        if 'papirus' in item.lower() and os.path.isdir(os.path.join(d, item)):
                            papirus_theme_name = item
                            break
                if papirus_theme_name:
                    break

        # 2. Установка иконок при необходимости
        if not papirus_theme_name:
            reply = QMessageBox.question(self, "Иконки не найдены",
                "Для современного интерфейса нужны иконки Papirus. Они не найдены в системе.\n\n"
                "Установить их сейчас? (Потребуется интернет)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)

            if reply != QMessageBox.StandardButton.Yes:
                return

            BUSY.acquire()
            try:
                success = self._install_icons_via_konsole('install_papirus_icons.sh', 'Установка иконок Papirus')
                if not success:
                    QMessageBox.critical(self, "Ошибка",
                        "Иконки Papirus не были установлены (возможно, нет интернета или вы закрыли терминал).\n"
                        "Применение отменено.")
                    return
            finally:
                BUSY.release()

            for d in icon_dirs:
                if os.path.exists(d):
                    for item in os.listdir(d):
                        if os.path.isdir(os.path.join(d, item)) and item.lower() == target_icon_lower:
                            papirus_theme_name = item
                            break
                if papirus_theme_name:
                    break

            if not papirus_theme_name:
                for d in icon_dirs:
                    if os.path.exists(d):
                        for item in os.listdir(d):
                            if 'papirus' in item.lower() and os.path.isdir(os.path.join(d, item)):
                                papirus_theme_name = item
                                break
                    if papirus_theme_name:
                        break

            if not papirus_theme_name:
                QMessageBox.critical(self, "Ошибка",
                    "Иконки Papirus не были установлены (возможно, нет интернета или вы закрыли терминал).\n"
                    "Применение отменено.")
                return

        # 3. Сохраняем старые настройки (ТОЛЬКО ЕСЛИ ФАЙЛА ЕЩЕ НЕТ)
        config_dir = get_config_dir()
        os.makedirs(config_dir, exist_ok=True)
        backup_file = os.path.join(config_dir, 'ui_backup.txt')

        if not os.path.exists(backup_file):
            font_keys = ['font', 'menuFont', 'toolbarFont', 'taskbarFont', 'smallestReadableFont']
            settings = {}
            for k in font_keys:
                val = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', k], capture_output=True, text=True).stdout.strip()
                if val: settings[k] = val

            active_font = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', 'activeFont'], capture_output=True, text=True).stdout.strip()
            if active_font: settings['activeFont'] = active_font

            icons = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme'], capture_output=True, text=True).stdout.strip()
            style = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'KDE', '--key', 'widgetStyle'], capture_output=True, text=True).stdout.strip()
            decor = subprocess.run(['kreadconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'library'], capture_output=True, text=True).stdout.strip()
            decor_theme = subprocess.run(['kreadconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'theme'], capture_output=True, text=True).stdout.strip()
            theme = subprocess.run(['kreadconfig6', '--file', 'plasmarc', '--group', 'Theme', '--key', 'name'], capture_output=True, text=True).stdout.strip()
            colorscheme = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', 'ColorScheme'], capture_output=True, text=True).stdout.strip()

            wm_keys = ['activeBackground', 'activeForeground', 'inactiveBackground', 'inactiveForeground']
            for k in wm_keys:
                val = subprocess.run(['kreadconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', k], capture_output=True, text=True).stdout.strip()
                if val: settings[f'wm_{k}'] = val

            with open(backup_file, 'w') as f:
                f.write(f"icons={icons}\nstyle={style}\ndecor={decor}\ndecor_theme={decor_theme}\ntheme={theme}\ncolorscheme={colorscheme}\n")
                for k, v in settings.items():
                    f.write(f"{k}={v}\n")

        # 4. Определяем цвета в зависимости от режима
        if mode == "light":
            new_theme = "default"
            new_colorscheme = "BreezeLight"
        elif mode == "dark":
            new_theme = "breeze-dark"
            new_colorscheme = "BreezeDark"
        else:  # mixed
            new_theme = "breeze-dark"
            new_colorscheme = "BreezeLight"

        # 5. Удаляем жестко заданные цвета заголовков
        wm_keys = ['activeBackground', 'activeForeground', 'inactiveBackground', 'inactiveForeground']
        for k in wm_keys:
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', k, '--delete'])

        # 6. Применяем иконки и темы
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme', papirus_theme_name])
        subprocess.run(['kwriteconfig6', '--file', 'plasmarc', '--group', 'Theme', '--key', 'name', new_theme])
        subprocess.run(['kwriteconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'library', 'org.kde.breeze'])
        subprocess.run(['kwriteconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'theme', 'Breeze'])

        # 7. Применяем цветовую схему (оставляем как было)
        res = subprocess.run(['plasma-apply-colorscheme', new_colorscheme], capture_output=True)
        if res.returncode != 0:
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', 'ColorScheme', new_colorscheme])

        # 7б. ВСЕГДА выставляем widgetStyle = Breeze (не только при сбое plasma-apply-colorscheme)
        subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'KDE', '--key', 'widgetStyle', 'Breeze'])

        # 8. Очистка кэша и перезапуск плазмы
        subprocess.run(['rm', '-f', os.path.expanduser('~/.cache/icon-cache.kcache')])
        subprocess.run(['kbuildsycoca6', '--noincremental'], capture_output=True)
        subprocess.run(['qdbus-qt6', 'org.kde.KWin', '/KWin', 'org.kde.KWin.reconfigure'], capture_output=True)
        self.restart_plasmashell()

        # 9. Обновляем индикаторы на кнопках
        self.update_theme_checkmarks()

        # 10. Принудительно переключаем тему программы под выбранный режим окон
        QApplication.instance().setStyleSheet(get_stylesheet(force_dark=(mode == "dark")))

    def on_rollback_modern_ui(self):
        config_dir = get_config_dir()
        backup_file = os.path.join(config_dir, 'ui_backup.txt')

        if not os.path.exists(backup_file):
            QMessageBox.warning(self, "Нет данных", "Файл с предыдущими настройками не найден.\nОткатывать нечего.")
            return

        # 1. Читаем старые настройки
        settings = {}
        with open(backup_file, 'r') as f:
            for line in f:
                if '=' in line:
                    k, v = line.strip().split('=', 1)
                    settings[k] = v

        # 2. Применяем обратно шрифты
        font_keys = ['font', 'menuFont', 'toolbarFont', 'taskbarFont', 'smallestReadableFont']
        for k in font_keys:
            if k in settings:
                subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', k, settings[k]])

        if 'activeFont' in settings:
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', 'activeFont', settings['activeFont']])

        # Восстанавливаем жестко заданные цвета заголовков (если были)
        wm_keys = ['activeBackground', 'activeForeground', 'inactiveBackground', 'inactiveForeground']
        for k in wm_keys:
            if f'wm_{k}' in settings:
                subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', k, settings[f'wm_{k}']])
            else:
                # Если в бэкапе нет, значит их не было, удаляем на всякий случай
                subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'WM', '--key', k, '--delete'])

        # 3. Применяем остальные настройки
        if settings.get('icons'):
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'Icons', '--key', 'Theme', settings['icons']])
        if settings.get('style'):
            subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'KDE', '--key', 'widgetStyle', settings['style']])
        if settings.get('decor'):
            subprocess.run(['kwriteconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'library', settings['decor']])
        if settings.get('decor_theme'):
            subprocess.run(['kwriteconfig6', '--file', 'kwinrc', '--group', 'org.kde.kdecoration2', '--key', 'theme', settings['decor_theme']])
        if settings.get('theme'):
            subprocess.run(['kwriteconfig6', '--file', 'plasmarc', '--group', 'Theme', '--key', 'name', settings['theme']])

        # Восстанавливаем цветовую схему
        if settings.get('colorscheme'):
            res = subprocess.run(['plasma-apply-colorscheme', settings['colorscheme']], capture_output=True)
            if res.returncode != 0:
                subprocess.run(['kwriteconfig6', '--file', 'kdeglobals', '--group', 'General', '--key', 'ColorScheme', settings['colorscheme']])

        # 4. Очищаем кэш иконок и пересобираем кэш KDE
        subprocess.run(['rm', '-f', os.path.expanduser('~/.cache/icon-cache.kcache')])
        subprocess.run(['kbuildsycoca6', '--noincremental'], capture_output=True)
        subprocess.run(['qdbus-qt6', 'org.kde.KWin', '/KWin', 'org.kde.KWin.reconfigure'], capture_output=True)

        # 5. Удаляем файл бэкапа, чтобы следующее применение сохранило новое состояние
        if os.path.exists(backup_file):
            os.remove(backup_file)

        # 6. Перезапускаем плазму, чтобы всё применилось
        self.restart_plasmashell()

        QMessageBox.information(self, "Готово", "Предыдущие настройки интерфейса восстановлены.\nПанель была перезапущена.")

    def create_fixes_page(self):
        cards = []
        cards.append(SimpleActionCard("Установка кодека openh264 для Flatpak (без VPN)", "Устанавливает кодек openh264 для Flatpak через stplr, для этого VPN не нужен.", "21_install_openh264_action.sh"))
        cards.append(SimpleActionCard("Включить 3D-ускорение для Google Chrome (Flatpak)", "Включает аппаратное ускорение\nдля Google Chrome из Flatpak.", "16_flatpak_chrome_3d_action.sh"))
        cards.append(SimpleActionCard("Разрешить загрузку тем и виджетов из сети", "Включает Get Hot New Stuff (ghns) в KDE", "17_enable_ghns_action.sh"))
        cards.append(SimpleActionCard("Добавить себя в группы dialout, lp, adbusers + доступ к USBasp", "Добавляет текущего пользователя в группы \nдля доступа к USB и правила udev для USBasp устройств", "08_add_groups_action.sh"))

        cards.append(ActionCard("Действия в контекстном меню Dolphin", "Добавляет в контекстное меню Dolphin два пункта:\n«Открыть как текст» — открывает файл в редакторе по умолчанию,\n«Сделать исполняемым» — выставляет права на выполнение (chmod +x).\n\nПункты выводятся в корень контекстного меню.", "29_add_actions_dolphin_action.sh", "29_add_actions_dolphin_rollback.sh"))
        cards.append(ActionCard(
            "Открывать файлы двойным кликом",
            "Включает открытие файлов двойным кликом: одиночный клик только\n"
            "выделяет файл. По умолчанию в KDE файлы открываются одним кликом.\n\n"
            "Изменение применится в новых окнах Dolphin и файловых диалогов.",
            "39_doubleclick_action.sh",
            "39_doubleclick_rollback.sh"
        ))
        cards.append(ActionCard("Установка virtualbox со всеми дополнениями", "Установка virtualbox со всеми дополнениями, отключение KVM.\nОткат удаляет virtualbox и возвращает KVM обратно.", "24_install_virtualbox_action.sh", "24_install_virtualbox_rollback.sh"))

        flatpak_card = ActionCard("Установка Flatpak", "Устанавливает Flatpak, плагин для Discover,подключает репозиторий Flathub.\nВ случае удаления Flatpak будут удалены и все приложения из него.", "10_install_flatpak_action.sh", "10_install_flatpak_rollback.sh")
        cards.append(flatpak_card)

        cards.append(ActionCard("Установка или обновление eepm", "Устанавливает eepm, epmgpi, eepm-play-gui, \nобновляет eepm с сайта etersoft.", "06_install_eepm_action.sh", "06_install_eepm_rollback.sh"))
        cards.append(ActionCard("Установка stplr/aides", "Будут установлены stplr, плагин для Discover и репозиторий aides.\nВажно! В Discover пропадет возможность установки Google Chrome из Flatpak,\nвместо этого появится Google Chrome из Stapler! При необходимости можно удалить stplr по кнопке Откат,\nустановить Chrome из Flatpak, а потом установить stplr/aides.", "20_install_stplr_action.sh", "20_install_stplr_rollback.sh"))

        home_access_card = ActionCard("Доступ для flatpak ко всему домашнему каталогу на чтение", "Необходимо для перетаскивания файлов на окна flatpak-приложений.\n\nДетальная настройка прав:\nПараметры системы → Права доступа приложений →\n→ выбрать приложение → кнопка \"Управление параметрами flatpak\"", "11_flatpak_home_access_action.sh", "11_flatpak_home_access_rollback.sh")
        cards.append(home_access_card)

        cards.append(ActionCard("Исправить конфликт Wi-Fi и Bluetooth", "Отключает глубокий сон Wi-Fi-драйвера Realtek (LPS Deep).\nПомогает, если Bluetooth-аудио периодически прерывается\nпри активном Wi-Fi (особенно на чипах RTL8821CE).\nНемного увеличивает энергопотребление.\n\nТребуется перезагрузка.", "32_fix_bluetooth_wifi_coex_action.sh", "32_fix_bluetooth_wifi_coex_rollback.sh"))
        cards.append(ActionCard("Показ миниатюр для 3D-файлов (STL, FCstd)", "Включается создание миниатюр для файлов .stl, .FCstd\nдля отображения в файлменеджере в режиме значков,\nдля программ 3D-моделирования FreeCAD, слайсеров и т. д.", "14_thumbnails_3d_action.sh", "14_thumbnails_3d_rollback.sh"))
        cards.append(ActionCard("Показ миниатюр для проектов SolidCraft (.sc)", "Включается создание миниатюр для файлов .sc (проекты SolidCraft)\nдля отображения в файлменеджере Dolphin в режиме значков.\n\nВажно: программе присваивается собственный тип для файлов .sc,\nэто может повлиять на предпросмотр файлов Scala.\n\nПри необходимости нажмите «Откат», чтобы вернуть всё как было.", "41_thumbnails_solidcraft_action.sh", "41_thumbnails_solidcraft_rollback.sh"))
        cards.append(ActionCard("Показ миниатюр для файлов AutoCAD (.dwg)", "Включается создание миниатюр для файлов .dwg (AutoCAD).\nБудет установлен NConvert, бесплатен для некоммерческого\nиспользования.", "15_thumbnails_dwg_action.sh", "15_thumbnails_dwg_rollback.sh"))

        codec_card = next((c for c in cards if hasattr(c, 'script_name') and c.script_name == "21_install_openh264_action.sh"), None)
        def on_flatpak_toggled(state):
            if state == Qt.CheckState.Checked.value:
                if codec_card:
                    codec_card.install_cb.blockSignals(True)
                    codec_card.install_cb.setChecked(True)
                    codec_card.install_cb.blockSignals(False)
                    codec_card.update_style('orange')
                home_access_card.install_cb.blockSignals(True)
                home_access_card.install_cb.setChecked(True)
                home_access_card.install_cb.blockSignals(False)
                home_access_card.update_style('orange')
        flatpak_card.install_cb.stateChanged.connect(on_flatpak_toggled)

        # Замедление мыши по кнопке "вперед" (перед samba)
        cards.append(ActionCard(
            "Замедление мыши по кнопке 'вперед'",
            "Позволяет переключать скорость мыши для удобной работы в CAD-программах.\n"
            "Нажатие доп. кнопки 'Вперёд' переключает между обычным и замедленным режимом.\n"
            "Тачпад не затрагивается.\n\n"
            "Требуется выйти из сеанса и войти снова для применения изменений.",
            "33_mouse-speed_action.sh",
            "33_mouse-speed_rollback.sh"
        ))

        cards.append(ActionCard(
            "Исправить неправильное определение USB-принтера",
            "Помогает, если принтер подключён по USB, но система его не видит\n"
            "или определяет неправильно (как сетевое устройство).\n\n"
            "На принтеры по Wi-Fi или сетевому кабелю это не влияет.\n"
            "Но если к компьютеру подключены другие USB-принтеры или МФУ,\n"
            "которые работают без отдельного драйвера (режим driverless),\n"
            "их определение и печать могут нарушиться — в этом случае\n"
            "используйте кнопку «Откат».\n\n"
            "После применения переподключите USB-кабель принтера\n"
            "или перезагрузите компьютер.\n\n"
            "Кнопка «Откат» возвращает всё как было.",
            "34_mask_ippusb_action.sh",
            "34_mask_ippusb_rollback.sh"
        ))

        cards.append(ActionCard("Включить локальную сеть (samba)", "Включает в автозапуск сервисы smb и nmb для обеспечения\nработы локальной сети с протоколом SMB.\n\nПакеты samba и samba-client должны быть установлены.", "22_enable_samba_action.sh", "22_enable_samba_rollback.sh"))
        return CategoryPage(cards)

    def _has_flatpak(self):
        return shutil.which('flatpak') is not None

    def _refresh_flathub_mirror_visibility(self):
        if hasattr(self, 'flathub_mirror_card'):
            self.flathub_mirror_card.setVisible(self._has_flatpak())

    def create_maintenance_page(self):
        cards = []
        cards.append(MirrorCard())
        self.flathub_mirror_card = FlathubMirrorCard()
        self.flathub_mirror_card.setVisible(self._has_flatpak())
        cards.append(self.flathub_mirror_card)
        pkgs_tooltip = (f"Устанавливает пакеты. Активный список: {packages.get_active_label()}\n"
                        "Список можно редактировать через меню в верхнем левом углу окна приложения")
        cards.append(SimpleActionCard("Установка рекомендованных пакетов", pkgs_tooltip, "07_install_packages_action.sh"))

        cards.append(SimpleActionCard("Обновление / удаление ядер", "Установка новых и удаление неиспользуемых ядер.\nВнимательно следите за выводом в терминале! ", "23_update_kernel_action.sh"))
        cards.append(SimpleActionCard("Ремонт apt-get при ошибках", "apt-get dedup && pm --rebuilddb", "01_repair_apt_action.sh"))
        cards.append(SimpleActionCard("Исправление ошибки с прокси в Discover", "Пересоздание кэша packagekit.\nУстраняет ошибку, когда Discover не подключается к сети\nпосле удаления локального прокси.", "09_fix_discover_proxy_action.sh"))

        title_widget = QWidget()
        title_layout = QHBoxLayout()
        title_layout.setContentsMargins(12, 10, 12, 5)

        title_label = QLabel("<b>Регулярное обслуживание системы</b>")
        title_label.setStyleSheet("font-size: 14px; color: palette(text);")
        title_layout.addWidget(title_label)

        # Отступ 5 пикселей и чекбокс
        title_layout.addSpacing(5)

        self.maint_master_cb = QCheckBox()
        self.maint_master_cb.setTristate(True)
        self.maint_master_cb.setToolTip("Выбрать / отменить все три действия ниже")
        title_layout.addWidget(self.maint_master_cb)

        title_layout.addStretch() # Распорка прижимает всё влево

        title_widget.setLayout(title_layout)
        cards.append(title_widget)

        card_update_sys = SimpleActionCard(
            "Обновление системы и программ из всех источников",
            "Будет обновлена система из репозитория (rpm-пакеты),\nа также обновятся и другие установленные в системе источники\nи программы из них.",
            "05_update_system_action.sh"
        )
        cards.append(card_update_sys)

        card_clean_cache = SimpleActionCard(
            "Очистка кэша",
            "Очистка кэшей: в домашнем каталоге, для Flatpak-приложений,\nаккуратную очистку системного кэша, удаление старых журналов\nи сжатие до размера 100 МБ максимум, очистку кэша пакетов\n(без применения небезопасной опции autoremove),\nудаление неиспользуемых рантаймов Flatpak,\nудаление старых ядер.",
            "95_clean_cache_action.sh"
        )
        cards.append(card_clean_cache)

        card_clean_orphan = SimpleActionCard(
            "Очистка данных удалённых Flatpak-приложений",
            "Находит в ~/.var/app папки приложений Flatpak, которых больше нет в системе.\n"
            "Показывает список с именами и спрашивает подтверждение.\n"
            "Папки перемещаются в корзину, откуда их можно восстановить,\n"
            "если приложение понадобится снова.",
            "96_clean_orphan_flatpak_data_action.sh"
        )
        cards.append(card_clean_orphan)

        self.maint_target_cards = [card_update_sys, card_clean_cache, card_clean_orphan]
        for c in self.maint_target_cards:
            c.install_cb.stateChanged.connect(self.update_maint_master_state)
        self.maint_master_cb.clicked.connect(self.on_maint_master_clicked)

        return CategoryPage(cards)

def run():
    # Удаляем устаревший theme.conf (ручной выбор темы больше не используется)
    try:
        legacy = os.path.expanduser('~/.config/alt-kde-helper/theme.conf')
        if os.path.exists(legacy):
            os.remove(legacy)
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setStyleSheet(get_stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    run()
