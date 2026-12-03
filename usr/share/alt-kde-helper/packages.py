#!/usr/bin/python3
# packages.py - работа со списками пакетов: пользовательским и по умолчанию
import os
import re
import glob
import shutil
import tarfile
import tempfile
import subprocess
from datetime import datetime

DEFAULT_NAME  = 'default_packages.txt'
SNAPSHOT_NAME = 'default_packages.snapshot.txt'
USER_NAME     = 'user_packages.txt'
SOURCE_NAME   = '.packages_source'


def get_config_dir():
    path = os.path.expanduser('~/.config/alt-kde-helper')
    os.makedirs(path, exist_ok=True)
    return path


def get_shipped_default_path():
    """Вшитый список, лежащий в каталоге программы"""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), DEFAULT_NAME)


def get_snapshot_path():
    return os.path.join(get_config_dir(), SNAPSHOT_NAME)


def get_user_path():
    return os.path.join(get_config_dir(), USER_NAME)


def get_source_path():
    return os.path.join(get_config_dir(), SOURCE_NAME)


def _pkg_names(file_path):
    """Множество имён пакетов из файла (без комментариев и пустых строк)"""
    names = set()
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.split('#', 1)[0]
                names.update(line.split())
    except Exception:
        pass
    return names


def _fallback_downloads_dir():
    """Запасной вариант, если каталог загрузок не передан из программы"""
    p = os.path.expanduser('~/Загрузки')
    if os.path.isdir(p):
        return p
    p = os.path.expanduser('~/Downloads')
    if os.path.isdir(p):
        return p
    return os.path.expanduser('~')

def archive_lists(files, download_dir=None):
    """Упаковать файлы в каталог загрузок и удалить исходники. Возвращает путь архива."""
    stamp = datetime.now().strftime('%Y%m%d-%H%M')
    archive = os.path.join(download_dir or _fallback_downloads_dir(),
                           f'alt-kde-helper-old-lists-{stamp}.tar.gz')
    with tarfile.open(archive, 'w:gz') as tar:
        for path in files:
            if os.path.exists(path):
                tar.add(path, arcname=os.path.basename(path))
    for path in files:
        try:
            os.remove(path)
        except OSError:
            pass
    return archive


def migrate_old_lists(download_dir=None):
    """Версионные списки -> user_packages.txt, остальные в архив.
       Последний версионный список НЕ удаляется, чтобы продолжала работать
       и старая версия программы. Возвращает путь архива или None."""
    cfg = get_config_dir()
    user = get_user_path()
    files = sorted(set(glob.glob(os.path.join(cfg, 'user_packages_*.txt'))))
    if not files:
        return None

    def _version_key(path):
        """Числовые части версии из имени: user_packages_2.2.10.txt -> (2, 2, 10)"""
        m = re.search(r'user_packages_(.+)\.txt$', os.path.basename(path))
        return tuple(int(x) for x in re.findall(r'\d+', m.group(1))) if m else (0,)

    plain = [f for f in files if not f.endswith('.old.txt')]
    newest = max(plain, key=_version_key) if plain else None


    if newest and not os.path.exists(user):
        shutil.copy2(newest, user)

    others = [f for f in files if f != newest]
    if not others:
        return None
    return archive_lists(others, download_dir)

def init_lists(download_dir=None):
    """Вызывается при каждом запуске программы.
       Возвращает путь архива старых списков или None."""
    archive = migrate_old_lists(download_dir)
    user = get_user_path()
    if not os.path.exists(user):
        shipped = get_shipped_default_path()
        if os.path.exists(shipped):
            shutil.copy2(shipped, user)
        else:
            open(user, 'w').close()
    return archive


def get_new_packages():
    """Пакеты, появившиеся во вшитом списке после снимка.
       При отсутствии снимка он создаётся молча и возвращается пустой список."""
    shipped  = get_shipped_default_path()
    snapshot = get_snapshot_path()
    if not os.path.exists(snapshot):
        if os.path.exists(shipped):
            shutil.copy2(shipped, snapshot)
        return []
    return sorted(_pkg_names(shipped) - _pkg_names(snapshot))


def accept_snapshot():
    """Перезаписать снимок текущим вшитым списком"""
    shipped  = get_shipped_default_path()
    snapshot = get_snapshot_path()
    if os.path.exists(shipped):
        shutil.copy2(shipped, snapshot)


def _shipped_lines():
    """Строки вшитого списка как есть (имя пакета + описание), по порядку.
    Возвращает словарь: имя пакета -> полная строка."""
    result = {}
    shipped = get_shipped_default_path()
    try:
        with open(shipped, 'r', encoding='utf-8') as f:
            for line in f:
                raw = line.rstrip('\n')
                stripped = raw.strip()
                if not stripped or stripped.startswith('#'):
                    continue
                name = stripped.split('#', 1)[0].strip().split()
                if name:
                    result[name[0]] = raw
    except Exception:
        pass
    return result


def add_packages(names):
    """Дописать пакеты в конец пользовательского списка.
    Дописывается полная строка из вшитого списка (имя пакета + описание).
    Если строки во вшитом списке нет — дописывается только имя."""
    user = get_user_path()
    if not os.path.exists(user):
        open(user, 'w').close()
    existing = _pkg_names(user)
    to_add = [n for n in names if n not in existing]
    if not to_add:
        return 0
    lines = _shipped_lines()
    with open(user, 'a', encoding='utf-8') as f:
        for n in to_add:
            f.write(lines.get(n, n) + '\n')
    return len(to_add)


def reset_user_list():
    """Пересоздать пользовательский список копией вшитого"""
    shipped = get_shipped_default_path()
    user = get_user_path()
    if os.path.exists(shipped):
        shutil.copy2(shipped, user)
    else:
        open(user, 'w').close()
    return user


def load_active_source():
    """'user' или 'default'"""
    try:
        with open(get_source_path(), 'r', encoding='utf-8') as f:
            v = f.read().strip()
        return v if v in ('user', 'default') else 'user'
    except Exception:
        return 'user'


def save_active_source(value):
    if value not in ('user', 'default'):
        value = 'user'
    with open(get_source_path(), 'w', encoding='utf-8') as f:
        f.write(value + '\n')


def get_active_path():
    if load_active_source() == 'default':
        return get_shipped_default_path()
    return get_user_path()


def get_active_label():
    if load_active_source() == 'default':
        return "список по умолчанию"
    return "мой список пакетов"


def open_in_editor(path):
    """Открыть список в системном текстовом редакторе"""
    subprocess.Popen(['xdg-open', path])

