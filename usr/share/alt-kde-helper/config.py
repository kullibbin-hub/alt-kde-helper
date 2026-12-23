#!/usr/bin/python3
# config.py - конфигурация и стили Alt KDE Helper

import os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPalette

# Файл для сохранения настройки темы
def get_theme_config_path():
    """Возвращает путь к файлу с настройкой темы"""
    config_dir = os.path.expanduser('~/.config/alt-kde-helper')
    os.makedirs(config_dir, exist_ok=True)
    return os.path.join(config_dir, 'theme.conf')

def save_theme_setting(is_dark):
    """Сохраняет настройку темы (dark=true/false)"""
    with open(get_theme_config_path(), 'w') as f:
        f.write('dark=true\n' if is_dark else 'dark=false\n')

def load_theme_setting():
    """Загружает настройку темы, если файла нет — None (авто)"""
    try:
        with open(get_theme_config_path(), 'r') as f:
            content = f.read().strip()
            return 'dark=true' in content
    except:
        return None  # не задано — использовать системное определение

def is_dark_theme():
    """Определяет, используется ли тёмная тема оформления (авто)"""
    app = QApplication.instance()
    if not app:
        return False
    text_color = app.palette().color(QPalette.ColorRole.WindowText)
    bg_color = app.palette().color(QPalette.ColorRole.Window)
    return text_color.lightness() > bg_color.lightness()

def get_stylesheet(force_dark=None):
    """
    Возвращает стили в зависимости от темы.
    force_dark = True  -> тёмная тема
    force_dark = False -> светлая тема
    force_dark = None  -> автоопределение (по QPalette)
    """
    if force_dark is None:
        is_dark = is_dark_theme()
    else:
        is_dark = force_dark

    if is_dark:
        green_bg = "#1a4d1a"
        green_text = "#66ff66"
        orange_bg = "#4a2a1a"
        orange_text = "#ffa366"
    else:
        green_bg = "#e8f5e9"
        green_text = "#2e7d32"
        orange_bg = "#fff0e0"
        orange_text = "#d35400"

    # Цвет чётных строк в QTreeWidget — мягкий, ближе к base
    app = QApplication.instance()
    if app is not None:
        _base = app.palette().color(QPalette.ColorRole.Base)
        if is_dark:
            _zebra_alt = _base.lighter(112).name()
        else:
            _zebra_alt = _base.darker(103).name()
    else:
        _zebra_alt = "#2a2a2a" if is_dark else "#f5f5f5"

    return f"""
QMainWindow {{
    background-color: palette(window);
}}

QWidget#LeftPanel {{
    background-color: palette(base);
}}

QFrame[class="ActionCard"],
QFrame[class="SimpleActionCard"],
QFrame[class="MirrorCard"] {{
    background-color: palette(base);
    border: 1px solid palette(mid);
    border-radius: 6px;
    margin-top: 2px;
    margin-bottom: 2px;
}}

QFrame[class="ActionCardOrange"],
QFrame[class="SimpleActionCardOrange"] {{
    background-color: {orange_bg};
    border: 1px solid {orange_text};
    border-radius: 6px;
    margin-top: 2px;
    margin-bottom: 2px;
}}

QFrame[class="ActionCardGreen"],
QFrame[class="SimpleActionCardGreen"] {{
    background-color: {green_bg};
    border: 1px solid {green_text};
    border-radius: 6px;
    margin-top: 2px;
    margin-bottom: 2px;
}}

QLabel[class="DescriptionOrange"] {{
    color: {orange_text};
}}

QLabel[class="DescriptionGreen"] {{
    color: {green_text};
}}

QPushButton[class="BottomButton"] {{
    padding: 8px 16px;
    font-weight: bold;
    min-width: 120px;
}}

QPushButton[class="BottomButton"][active="true"] {{
    color: #27ae60;
    background-color: palette(button);
    border: 2px solid #27ae60;
    border-radius: 4px;
}}

QPushButton[class="TabButton"] {{
    text-align: left;
    padding: 8px 12px;
    margin-left: 5px;
    margin-right: 5px;
    font-weight: normal;
    border: none;
    border-radius: 4px;
    background-color: transparent;
    color: palette(text);
}}
QPushButton[class="TabButton"]:hover {{
    background-color: palette(alternate-base);
}}
QPushButton[class="TabButtonActive"] {{
    text-align: left;
    padding: 8px 12px;
    margin-left: 5px;
    margin-right: 5px;
    background-color: palette(highlight);
    color: palette(highlighted-text);
}}

QTreeView {{
    alternate-background-color: {_zebra_alt};
}}
"""

# Для обратной совместимости (если где-то используется STYLESHEET напрямую)
STYLESHEET = get_stylesheet()

def get_scripts_dir():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, 'scripts')

def get_state_dir():
    state_dir = os.path.expanduser('~/.config/alt-kde-helper/state.d')
    os.makedirs(state_dir, exist_ok=True)
    return state_dir

def get_actions_dir():
    name = os.environ.get('USER') or str(os.getuid())
    actions_dir = '/tmp/alt-kde-helper-actions-%s' % name
    os.makedirs(actions_dir, mode=0o700, exist_ok=True)
    try:
        os.chmod(actions_dir, 0o700)
    except OSError:
        pass
    return actions_dir

def clear_actions_dir():
    actions_dir = get_actions_dir()
    if not os.path.exists(actions_dir):
        return
    for f in os.listdir(actions_dir):
        fpath = os.path.join(actions_dir, f)
        try:
            if os.path.isfile(fpath) or os.path.islink(fpath):
                os.unlink(fpath)
        except Exception:
            pass

def get_help_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'help.html')

def get_version():
    version_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'version.txt')
    try:
        with open(version_file, 'r', encoding='utf-8') as f:
            return f.read().strip()
    except:
        return "unknown"

def get_helper_dir():
    """Каталог внутренних помощников akhdo (akhdo-session, akhdo-server, ...).

    Единственное место, где встречается абсолютный путь к помощникам.
    Порядок поиска:
      1) переменная AKHDO_HELPER_DIR (переопределение для тестов/сборок);
      2) рядом с программой — <корень>/usr/libexec/alt-kde-helper;
      3) стандартное место /usr/libexec/alt-kde-helper.
    """
    env = os.environ.get('AKHDO_HELPER_DIR')
    if env and os.path.exists(os.path.join(env, 'akhdo-session')):
        return env

    # здесь = <корень>/usr/share/alt-kde-helper; три dirname вверх = корень
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(os.path.dirname(here)))
    local = os.path.join(root, 'usr', 'libexec', 'alt-kde-helper')
    if os.path.exists(os.path.join(local, 'akhdo-session')):
        return local

    return '/usr/libexec/alt-kde-helper'


def get_helper(name):
    """Полный путь к конкретному помощнику, например get_helper('akhdo-session')."""
    return os.path.join(get_helper_dir(), name)



