#!/usr/bin/python3
# settings_backup.py - экспорт и импорт настроек Alt KDE Helper
#
# Экспорт складывает в один архив (tar.gz) три файла:
#   state.txt                       - состояние опций, зеркал, темы, значков, sudo
#   user_packages.txt               - пользовательский список пакетов
#   plasma-org.kde.plasma.desktop-appletsrc - настройки панели и виджетов
#
# Импорт восстанавливает список пакетов, зеркала, тему/значки, панель и sudo.
# Скрипты ставятся в очередь и выполняются в модальном konsole (akhdo-session),
# как по кнопке «Применить».

import os
import glob
import shutil
import tarfile
import tempfile
import subprocess
from datetime import datetime

from PyQt6.QtWidgets import (
    QFileDialog, QMessageBox, QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QCheckBox, QPushButton,
)
from PyQt6.QtCore import QThread, pyqtSignal

from busy import BUSY
from config import (
    get_state_dir, get_scripts_dir, get_actions_dir,
    clear_actions_dir, get_helper, get_version,
)
import packages


PANEL_CONFIG_FILENAME = 'plasma-org.kde.plasma.desktop-appletsrc'
STATE_FILE = 'state.txt'
PKGS_MEMBER = 'user_packages.txt'

REPO_DEFAULT_FLAG = '04_repo_p11_action.sh'
REPO_OTHER_FLAGS = ('02_repo_fast_mirror_action.sh', '03_repo_yandex_action.sh')

FLATHUB_SCRIPTS = {
    '26_flathub-alt.sh':     'https://flathub.alt-gnome.ru/repo',
    '27_flathub-ustc.sh':    'https://mirrors.ustc.edu.cn/flathub',
    '28_flathub-default.sh': 'https://dl.flathub.org/repo',
}

# Опции, зависящие от оборудования: их включают только при переносе на тот же
# компьютер с той же версией ОС. Спрашиваем галочками, по умолчанию — снято.
HARDWARE_CARDS = {
    '32_fix_bluetooth_wifi_coex_action.sh':
        "Исправить конфликт Wi-Fi и Bluetooth (чип Realtek)",
    '34_mask_ippusb_action.sh':
        "Исправить определение USB-принтера (ipp-usb)",
}

ALWAYS_SCRIPTS = (
    '05_update_system_action.sh',
    '07_install_packages_action.sh',
    '95_clean_cache_action.sh',
)


# --------------------------------------------------------------------------
# Вспомогательные функции
# --------------------------------------------------------------------------

def _run(args, timeout=20):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or '')
    except Exception:
        return 1, ''


def _kread(f, group, key):
    rc, out = _run(['kreadconfig6', '--file', f, '--group', group, '--key', key], timeout=5)
    return out.strip() if rc == 0 else ''


def _current_repo_mirror_name():
    """Имя активного зеркала репозитория (строка со звёздочкой). Без привилегий."""
    for args in (['epm', 'repo', 'mirrors', 'list'], ['epm', 'repo', 'change', '--list']):
        rc, out = _run(args, timeout=20)
        if rc == 0 and out:
            for line in out.splitlines():
                if '*' in line:
                    parts = line.split()
                    if parts:
                        return parts[0]
    return ''


def _detect_theme():
    """Как в gui.update_theme_checkmarks. Возвращает (kind, raw_name).
    kind: light|mixed|dark|reset|custom"""
    icons = _kread('kdeglobals', 'Icons', 'Theme').lower()
    colorscheme = _kread('kdeglobals', 'General', 'ColorScheme').lower()
    theme = _kread('plasmarc', 'Theme', 'name').lower()
    widget = _kread('kdeglobals', 'KDE', 'widgetStyle').lower()

    is_breeze_ui = (widget == 'breeze')
    is_light = colorscheme in ('breezelight', 'breeze')
    is_dark = (colorscheme == 'breezedark')

    if theme == 'default' and is_light and is_breeze_ui:
        kind = 'light'
    elif theme == 'breeze-dark' and is_light and is_breeze_ui:
        kind = 'mixed'
    elif theme == 'breeze-dark' and is_dark and is_breeze_ui:
        kind = 'dark'
    elif theme == 'default' and colorscheme == 'breezeclassic' and icons == 'breeze':
        kind = 'reset'
    else:
        kind = 'custom'
    return kind, theme


def _detect_icons():
    """Возвращает (kind, raw_name). kind: breeze|alt|papirus|custom"""
    icons = _kread('kdeglobals', 'Icons', 'Theme')
    low = icons.lower()
    if 'breeze' in low:
        kind = 'breeze'
    elif 'altos' in low:
        kind = 'alt'
    elif 'papirus' in low:
        kind = 'papirus'
    else:
        kind = 'custom'
    return kind, icons


def _detect_sudo():
    """Как в SudoManagePage.refresh_state: notinstalled|disabled|enabled"""
    pkg = subprocess.run(['rpm', '-q', 'sudo'], capture_output=True).returncode == 0
    if not pkg:
        return 'notinstalled'
    res = subprocess.run(['sudo', '-n', '-v'], capture_output=True, text=True)
    text = (res.stdout or '') + (res.stderr or '')
    configured = (os.environ.get('USER') or '') not in text
    return 'enabled' if configured else 'disabled'


def _parse_state(path):
    st = {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                st[k.strip()] = v.strip()
    except Exception:
        pass
    return st


def _os_release():
    """Строка версии ОС из /etc/altlinux-release (для показа в диалоге)."""
    for path in ('/etc/altlinux-release', '/etc/os-release'):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                first = f.readline().strip()
            if first:
                return first
        except Exception:
            pass
    return ''


def _refresh_check_state():
    check = os.path.join(get_scripts_dir(), 'check_state.sh')
    if os.path.exists(check):
        subprocess.run(['bash', check], capture_output=True)


# --------------------------------------------------------------------------
# Экспорт
# --------------------------------------------------------------------------

def export_settings(parent=None):
    _refresh_check_state()

    state_dir = get_state_dir()
    flags = sorted(f for f in os.listdir(state_dir) if f.endswith('.sh'))

    excluded = set(FLATHUB_SCRIPTS) | {REPO_DEFAULT_FLAG} | set(REPO_OTHER_FLAGS)
    cards = [f for f in flags if f not in excluded]

    if REPO_DEFAULT_FLAG in flags:
        repo_mirror = 'default'
    else:
        repo_mirror = _current_repo_mirror_name()

    flathub_mirror = ''
    for f in FLATHUB_SCRIPTS:
        if f in flags:
            flathub_mirror = f
            break

    theme_kind, theme_raw = _detect_theme()
    icons_kind, icons_raw = _detect_icons()
    sudo_state = _detect_sudo()

    state_text = '\n'.join([
        'version=' + str(get_version()),
        'os=' + _os_release(),
        'cards=' + ' '.join(cards),
        'packages_source=' + packages.load_active_source(),
        'repo_mirror=' + repo_mirror,
        'flathub_mirror=' + flathub_mirror,
        'theme=' + theme_kind,
        'theme_name=' + theme_raw,
        'icons=' + icons_kind,
        'icons_name=' + icons_raw,
        'sudo=' + sudo_state,
    ]) + '\n'

    if not os.path.exists(packages.get_user_path()):
        packages.init_lists()
    user_pkgs = packages.get_user_path()

    panel = os.path.expanduser('~/.config/' + PANEL_CONFIG_FILENAME)
    if not os.path.exists(panel):
        QMessageBox.critical(parent, "Экспорт настроек",
                             "Не найден файл настроек панели:\n" + panel)
        return

    default_name = 'akh-settings-' + datetime.now().strftime('%Y%m%d') + '.tar.gz'
    path, _ = QFileDialog.getSaveFileName(
        parent, "Экспорт настроек",
        os.path.join(os.path.expanduser('~'), default_name),
        "Архив (*.tar.gz)",
        options=QFileDialog.Option.DontUseNativeDialog)
    if not path:
        return
    if not path.endswith('.tar.gz'):
        path += '.tar.gz'

    tmp = tempfile.mkdtemp(prefix='akh-export-')
    try:
        st_path = os.path.join(tmp, STATE_FILE)
        with open(st_path, 'w', encoding='utf-8') as f:
            f.write(state_text)

        with tarfile.open(path, 'w:gz') as tar:
            tar.add(st_path, arcname=STATE_FILE)
            tar.add(user_pkgs, arcname=PKGS_MEMBER)
            tar.add(panel, arcname=PANEL_CONFIG_FILENAME)

        with tarfile.open(path, 'r:gz') as tar:
            have = {os.path.basename(n) for n in tar.getnames()}
        missing = [n for n in (STATE_FILE, PKGS_MEMBER, PANEL_CONFIG_FILENAME)
                   if n not in have]
        if missing:
            QMessageBox.critical(parent, "Экспорт настроек",
                                 "В архив не попали файлы:\n" + ', '.join(missing))
            return
    except Exception as e:
        QMessageBox.critical(parent, "Экспорт настроек",
                             "Не удалось сохранить архив:\n" + str(e))
        return
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    QMessageBox.information(parent, "Экспорт настроек",
                            "Настройки сохранены в:\n" + path)


# --------------------------------------------------------------------------
# Генерация скриптов очереди
# --------------------------------------------------------------------------

_REPO_SCRIPT = '''#!/bin/bash
echo -e "\\033[1;36m========================================\\033[0m"
echo -e "\\033[1;36mЗеркало репозитория\\033[0m"
echo -e "\\033[1;36m========================================\\033[0m"
AKH_SCRIPTS_DIR="${AKH_SCRIPTS_DIR:-/usr/share/alt-kde-helper/scripts}"
QUEUE_DIR="/tmp/alt-kde-helper-actions-$USER"

if [ "@NAME@" = "default" ]; then
    echo -e "\\033[1;33m→ Включаю основное зеркало (по умолчанию)…\\033[0m"
    bash "$AKH_SCRIPTS_DIR/04_repo_p11_action.sh"
else
    echo -e "\\033[1;33m→ Включаю зеркало: @NAME@\\033[0m"
    akhdo epm repo change "@NAME@"
    if [ $? -ne 0 ] || ! akhdo apt-get update; then
        kdialog --title "Зеркало репозитория" --msgbox \\
"Зеркало репозитория из бэкапа недоступно.\\nВключено зеркало Flathub по умолчанию."
        bash "$AKH_SCRIPTS_DIR/04_repo_p11_action.sh"
    fi
fi

rm -f "$QUEUE_DIR/$(basename "$0")"
'''


_IMPORT_TEMPLATE = '''#!/bin/bash
echo -e "\\033[1;36m========================================\\033[0m"
echo -e "\\033[1;36mИмпорт настроек Alt KDE Helper\\033[0m"
echo -e "\\033[1;36m========================================\\033[0m"
AKH_SCRIPTS_DIR="${AKH_SCRIPTS_DIR:-/usr/share/alt-kde-helper/scripts}"
QUEUE_DIR="/tmp/alt-kde-helper-actions-$USER"

# --- sudo ---
@SUDO@

# --- тема оформления ---
@THEME@

# --- значки ---
@ICONS@

# --- зеркало Flathub ---
@FLATHUB@

# --- настройки панели ---
@PANEL@

# --- перезапуск Plasma ---
echo -e "\\033[1;33m→ Перезапуск панели Plasma…\\033[0m"
killall -9 plasmashell 2>/dev/null
sleep 1
systemctl --user reset-failed plasma-plasmashell.service 2>/dev/null
systemctl --user restart plasma-plasmashell.service 2>/dev/null

rm -f "$QUEUE_DIR/$(basename "$0")"
'''


SUDO_HDR = 'echo -e "\\033[1;33m→ Настройка sudo…\\033[0m"'


_THEME_BLOCK = '''echo -e "\\033[1;33m→ Тема оформления: @KIND@\\033[0m"
for k in activeBackground activeForeground inactiveBackground inactiveForeground; do
    kwriteconfig6 --file kdeglobals --group WM --key "$k" --delete
done
kwriteconfig6 --file plasmarc --group Theme --key name "@THEME_NAME@"
kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key library org.kde.breeze
kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key theme Breeze
plasma-apply-colorscheme "@SCHEME@" 2>/dev/null || kwriteconfig6 --file kdeglobals --group General --key ColorScheme "@SCHEME@"
kwriteconfig6 --file kdeglobals --group KDE --key widgetStyle Breeze'''


_ICONS_BREEZE = '''echo -e "\\033[1;33m→ Значки: Breeze\\033[0m"
if kreadconfig6 --file kdeglobals --group General --key ColorScheme | grep -qi dark; then
    kwriteconfig6 --file kdeglobals --group Icons --key Theme breeze-dark
else
    kwriteconfig6 --file kdeglobals --group Icons --key Theme breeze
fi
rm -f "$HOME/.cache/icon-cache.kcache"
kbuildsycoca6 --noincremental >/dev/null 2>&1
qdbus-qt6 org.kde.KWin /KWin org.kde.KWin.reconfigure >/dev/null 2>&1'''


_ICONS_PKG = '''echo -e "\\033[1;33m→ Значки: @KIND@\\033[0m"
ICON_RESOLVED=""
resolve_icon() {
    local base="$1" installer="$2" d it name="" wanted="$1"
    if kreadconfig6 --file kdeglobals --group General --key ColorScheme | grep -qi dark; then
        wanted="$base-dark"
    fi
    for d in /usr/share/icons /usr/local/share/icons "$HOME/.local/share/icons" "$HOME/.icons"; do
        [ -d "$d" ] || continue
        for it in "$d"/*; do
            [ -d "$it" ] || continue
            name="$(basename "$it")"
            [ "$(echo "$name" | tr 'A-Z' 'a-z')" = "$wanted" ] && { ICON_RESOLVED="$name"; return 0; }
        done
    done
    for d in /usr/share/icons /usr/local/share/icons "$HOME/.local/share/icons" "$HOME/.icons"; do
        [ -d "$d" ] || continue
        for it in "$d"/*; do
            [ -d "$it" ] || continue
            name="$(basename "$it")"
            case "$(echo "$name" | tr 'A-Z' 'a-z')" in *"$base"*) ICON_RESOLVED="$name"; return 0;; esac
        done
    done
    echo -e "\\033[1;33m→ Значки не найдены, установка пакета…\\033[0m"
    bash "$AKH_SCRIPTS_DIR/$installer" || return 1
    for d in /usr/share/icons /usr/local/share/icons "$HOME/.local/share/icons" "$HOME/.icons"; do
        [ -d "$d" ] || continue
        for it in "$d"/*; do
            [ -d "$it" ] || continue
            name="$(basename "$it")"
            case "$(echo "$name" | tr 'A-Z' 'a-z')" in *"$base"*) ICON_RESOLVED="$name"; return 0;; esac
        done
    done
    return 1
}
if resolve_icon "@BASE@" "@INSTALLER@"; then
    kwriteconfig6 --file kdeglobals --group Icons --key Theme "$ICON_RESOLVED"
    rm -f "$HOME/.cache/icon-cache.kcache"
    kbuildsycoca6 --noincremental >/dev/null 2>&1
    qdbus-qt6 org.kde.KWin /KWin org.kde.KWin.reconfigure >/dev/null 2>&1
fi'''


_FLATHUB_BLOCK = '''echo -e "\\033[1;33m→ Настройка зеркала Flathub…\\033[0m"
if command -v flatpak >/dev/null 2>&1; then
    CUR_FLAT="$(flatpak remotes --show-details 2>/dev/null | awk '$1=="flathub"{print $3}')"
    CUR_FLAT="${CUR_FLAT%/}"
    if [ "$CUR_FLAT" != "@URL@" ]; then
        bash "$AKH_SCRIPTS_DIR/@SCRIPT@"
        if [ "@SCRIPT@" != "28_flathub-default.sh" ]; then
            if ! flatpak remote-ls flathub --system >/dev/null 2>&1; then
                kdialog --title "Зеркало Flathub" --msgbox \
"Зеркало Flathub из бэкапа недоступно.\\nВключено зеркало Flathub по умолчанию."
            fi
        fi
    fi
fi'''


_PANEL_BLOCK = '''echo -e "\\033[1;33m→ Восстановление настроек панели…\\033[0m"
if [ -f "@PANEL_SRC@" ]; then
    cp -f "@PANEL_SRC@" "$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc"
    rm -f "@PANEL_SRC@"
fi'''


def _write_repo_script(actions_dir, name):
    content = _REPO_SCRIPT.replace('@NAME@', name)
    path = os.path.join(actions_dir, '00_import_repo_mirror.sh')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)


def _write_import_script(actions_dir, st, panel_src, cur_sudo):
    theme_kind = st.get('theme', '')
    icons_kind = st.get('icons', '')
    bak_sudo = st.get('sudo', 'notinstalled')
    flathub_flag = st.get('flathub_mirror', '')

    # sudo — решение принято в Python (внутри очереди sudo — это шим на akhdo).
    # Только «в плюс»: ставим пакет и/или включаем доступ, никогда не отключаем.
    lines = []
    if bak_sudo in ('disabled', 'enabled'):
        lines.append(SUDO_HDR)
        need_install = (cur_sudo == 'notinstalled')
        need_enable = (bak_sudo == 'enabled') and (cur_sudo in ('notinstalled', 'disabled'))
        if need_install:
            lines.append('echo -e "\\033[1;33m→ Установка пакета sudo…\\033[0m"')
            lines.append('bash "$AKH_SCRIPTS_DIR/35_install_sudo_action.sh"')
        if need_enable:
            lines.append('echo -e "\\033[1;33m→ Включение доступа sudo для группы wheel…\\033[0m"')
            lines.append('bash "$AKH_SCRIPTS_DIR/36_enable_sudo_action.sh"')
        if not need_install and not need_enable:
            lines.append('echo -e "\\033[1;32m→ sudo уже настроен, изменений не требуется\\033[0m"')
        sudo_block = '\n'.join(lines)
    else:
        sudo_block = '# sudo не был установлен в бэкапе — не трогаем'

    # тема
    theme_map = {
        'light': ('default', 'BreezeLight'),
        'mixed': ('breeze-dark', 'BreezeLight'),
        'dark': ('breeze-dark', 'BreezeDark'),
        'reset': ('default', 'BreezeClassic'),
    }
    if theme_kind in theme_map:
        tname, scheme = theme_map[theme_kind]
        theme_block = (_THEME_BLOCK
                       .replace('@KIND@', theme_kind)
                       .replace('@THEME_NAME@', tname)
                       .replace('@SCHEME@', scheme))
    else:
        theme_block = '# тема не поддерживается — не меняем'

    # значки
    if icons_kind == 'breeze':
        icons_block = _ICONS_BREEZE
    elif icons_kind in ('alt', 'papirus'):
        base = 'altos' if icons_kind == 'alt' else 'papirus'
        installer = ('install_altlinux_icons.sh' if icons_kind == 'alt'
                     else 'install_papirus_icons.sh')
        icons_block = (_ICONS_PKG
                       .replace('@KIND@', icons_kind)
                       .replace('@BASE@', base)
                       .replace('@INSTALLER@', installer))
    else:
        icons_block = '# значки не поддерживаются — не меняем'

    # зеркало Flathub — вызываем готовый скрипт 26/27/28
    if flathub_flag in FLATHUB_SCRIPTS:
        flathub_block = (_FLATHUB_BLOCK
                         .replace('@URL@', FLATHUB_SCRIPTS[flathub_flag])
                         .replace('@SCRIPT@', flathub_flag))
    else:
        flathub_block = '# зеркало Flathub в бэкапе не задано'

    panel_block = _PANEL_BLOCK.replace('@PANEL_SRC@', panel_src)

    content = (_IMPORT_TEMPLATE
               .replace('@SUDO@', sudo_block)
               .replace('@THEME@', theme_block)
               .replace('@ICONS@', icons_block)
               .replace('@FLATHUB@', flathub_block)
               .replace('@PANEL@', panel_block))

    path = os.path.join(actions_dir, '90_import.sh')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)


# --------------------------------------------------------------------------
# Очередь (модальный konsole, как по кнопке «Применить»)
# --------------------------------------------------------------------------

class _QueueWorker(QThread):
    finished = pyqtSignal()

    def __init__(self, actions_dir, cleanup_dir=None):
        super().__init__()
        self.actions_dir = actions_dir
        self.cleanup_dir = cleanup_dir
        self.process = None

    def run(self):
        scripts = sorted(glob.glob(os.path.join(self.actions_dir, '*.sh')))
        if not scripts:
            self.finished.emit()
            return

        cmd = ('for script in ' +
               ' '.join(f'"{s}"' for s in scripts) +
               '; do [ -f "$script" ] || continue; bash "$script"; done')

        session = get_helper('akhdo-session')
        if os.path.exists(session):
            konsole_cmd = [session, 'bash', '-c', cmd]
        else:
            konsole_cmd = ['bash', '-c', cmd]

        BUSY.acquire()
        try:
            self.process = subprocess.Popen(
                ['konsole', '--separate', '--title', 'Импорт настроек', '-e'] + konsole_cmd
            )
            self.process.wait()
        finally:
            BUSY.release()

        if self.cleanup_dir:
            shutil.rmtree(self.cleanup_dir, ignore_errors=True)
        self.finished.emit()


# --------------------------------------------------------------------------
# Импорт
# --------------------------------------------------------------------------

def import_settings(parent=None):
    path, _ = QFileDialog.getOpenFileName(
        parent, "Импорт настроек",
        os.path.expanduser('~'), "Архив (*.tar.gz)",
        options=QFileDialog.Option.DontUseNativeDialog)
    if not path or not os.path.exists(path):
        return

    tmp = tempfile.mkdtemp(prefix='akh-import-')
    try:
        with tarfile.open(path, 'r:gz') as tar:
            have = {os.path.basename(n) for n in tar.getnames()}
            missing = [n for n in (STATE_FILE, PKGS_MEMBER, PANEL_CONFIG_FILENAME)
                       if n not in have]
            if missing:
                QMessageBox.critical(parent, "Импорт настроек",
                                     "Это не архив настроек Alt KDE Helper.\n"
                                     "В архиве нет файлов:\n" + ', '.join(missing))
                return
            tar.extractall(path=tmp, filter='data')
    except Exception as e:
        QMessageBox.critical(parent, "Импорт настроек",
                             "Не удалось открыть архив:\n" + str(e))
        return

    # Извлечённые файлы
    found = {}
    for root, _dirs, files in os.walk(tmp):
        for f in files:
            if f in (STATE_FILE, PKGS_MEMBER, PANEL_CONFIG_FILENAME) and f not in found:
                found[f] = os.path.join(root, f)
    if any(n not in found for n in (STATE_FILE, PKGS_MEMBER, PANEL_CONFIG_FILENAME)):
        QMessageBox.critical(parent, "Импорт настроек",
                             "Архив повреждён: не удалось найти нужные файлы.")
        shutil.rmtree(tmp, ignore_errors=True)
        return

    st = _parse_state(found[STATE_FILE])

    # Свежие флаги текущего состояния
    _refresh_check_state()
    state_dir = get_state_dir()
    current_flags = {f for f in os.listdir(state_dir) if f.endswith('.sh')}

    theme_kind = st.get('theme', '')
    theme_name = st.get('theme_name', '')
    icons_kind = st.get('icons', '')
    icons_name = st.get('icons_name', '')
    theme_custom = theme_kind not in ('light', 'mixed', 'dark', 'reset')
    icons_custom = icons_kind not in ('breeze', 'alt', 'papirus')

    # Опции, зависящие от оборудования, которые есть в бэкапе
    bak_cards = st.get('cards', '').split()
    hw_present = [c for c in HARDWARE_CARDS if c in bak_cards]

    # Единый диалог перед импортом (текст + галочки для железозависимых опций)
    dlg = QDialog(parent)
    dlg.setWindowTitle("Импорт настроек")
    dlg.setMinimumWidth(520)
    v = QVBoxLayout(dlg)

    os_line = st.get('os', '')
    intro = "<b>Импорт настроек Alt KDE Helper</b><br><br>"
    intro += "• Список пакетов будет заменён на список из архива.<br>"
    intro += "• Уже включённые в системе опции отключены не будут.<br>"
    if os_line:
        intro += "• Бэкап сделан на: " + os_line + "<br>"
    if theme_custom:
        intro += ("• Тема оформления «" + str(theme_name) +
                  "» не поддерживается программой — включите её вручную "
                  "через Параметры системы.<br>")
    if icons_custom:
        intro += ("• Тема значков «" + str(icons_name) +
                  "» не поддерживается программой — включите её вручную "
                  "через Параметры системы.<br>")
    lbl = QLabel(intro)
    lbl.setWordWrap(True)
    v.addWidget(lbl)

    hw_boxes = {}
    if hw_present:
        v.addSpacing(8)
        warn = QLabel("Опции, зависящие от оборудования — включать только<br>"
                      "при переустановке на тот же компьютер с той же "
                      "версией ОС:")
        warn.setWordWrap(True)
        v.addWidget(warn)
        for c in hw_present:
            cb = QCheckBox(HARDWARE_CARDS[c])
            cb.setChecked(False)
            v.addWidget(cb)
            hw_boxes[c] = cb

    v.addSpacing(12)
    btns = QHBoxLayout()
    btns.addStretch()
    ok = QPushButton("Продолжить")
    cancel = QPushButton("Отмена")
    ok.setDefault(True)
    ok.clicked.connect(lambda: dlg.done(1))
    cancel.clicked.connect(lambda: dlg.done(0))
    btns.addWidget(ok)
    btns.addWidget(cancel)
    v.addLayout(btns)

    if dlg.exec() != 1:
        shutil.rmtree(tmp, ignore_errors=True)
        return

    # Какие железозависимые опции включать
    hw_enabled = {c for c, cb in hw_boxes.items() if cb.isChecked()}

    # Список пакетов — сразу, до очереди
    try:
        shutil.copy2(found[PKGS_MEMBER], packages.get_user_path())
        src = st.get('packages_source', 'user')
        packages.save_active_source(src if src in ('user', 'default') else 'user')
    except Exception as e:
        QMessageBox.critical(parent, "Импорт настроек",
                             "Не удалось записать список пакетов:\n" + str(e))
        shutil.rmtree(tmp, ignore_errors=True)
        return

    scripts_dir = get_scripts_dir()
    actions_dir = get_actions_dir()
    clear_actions_dir()

    # Зеркало репозитория — только если отличается
    cur_name = ('default' if os.path.exists(os.path.join(state_dir, REPO_DEFAULT_FLAG))
                else _current_repo_mirror_name())
    bak_name = st.get('repo_mirror', '')
    if bak_name and bak_name != cur_name:
        _write_repo_script(actions_dir, bak_name)

    # Карточки: только добавление (откатов нет)
    for c in bak_cards:
        if c in current_flags:
            continue
        # Железозависимые опции включаем только по явной галочке
        if c in HARDWARE_CARDS and c not in hw_enabled:
            continue
        src = os.path.join(scripts_dir, c)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(actions_dir, c))

    # Всегда: обновление системы, установка пакетов, очистка кэша
    for name in ALWAYS_SCRIPTS:
        src = os.path.join(scripts_dir, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(actions_dir, name))

    # appletsrc кладём рядом с очередью: временный каталог удалится
    # после завершения konsole, а скрипту 90 он нужен во время работы.
    panel_dst = os.path.join(actions_dir, '.import-appletsrc')
    shutil.copy2(found[PANEL_CONFIG_FILENAME], panel_dst)

    # Динамический скрипт: sudo, тема/значки, Flathub, панель, перезапуск Plasma
    cur_sudo = _detect_sudo()
    _write_import_script(actions_dir, st, panel_dst, cur_sudo)

    final_src = os.path.join(scripts_dir, '99_final.sh')
    if os.path.exists(final_src):
        shutil.copy2(final_src, os.path.join(actions_dir, '99_final.sh'))

    os.environ['AKH_SCRIPTS_DIR'] = scripts_dir
    os.environ['AKH_PACKAGES_FILE'] = packages.get_active_path()

    worker = _QueueWorker(actions_dir, cleanup_dir=tmp)
    worker.finished.connect(lambda: _after_import(parent))
    parent._import_worker = worker  # держим ссылку
    worker.start()


def _after_import(parent):
    try:
        if parent is not None and hasattr(parent, 'reinitialize_program'):
            parent.reinitialize_program()
    except Exception:
        pass
