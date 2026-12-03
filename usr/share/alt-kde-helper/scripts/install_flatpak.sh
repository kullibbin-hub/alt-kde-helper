#!/bin/bash
sleep 1

# Установка Flatpak из вкладок «Установка Flatpak» и «Бэкап Flatpak».
# Выполняет ту же последовательность, что и карточка «Установка Flatpak»
# на вкладке «Настройки»: установка Flatpak, кодек openh264, доступ к
# домашнему каталогу, затем обновление состояния и финальный отчёт.
#
# Скрипты вызываются по очереди и независимо: если Flatpak не установился,
# следующие шаги сами пропустятся по своим проверкам, а check_state и
# финальный отчёт отработают в любом случае (финальный ещё и держит окно).

S="$AKH_SCRIPTS_DIR"

bash "$S/10_install_flatpak_action.sh"
bash "$S/21_install_openh264_action.sh"
bash "$S/11_flatpak_home_access_action.sh"
bash "$S/16_flatpak_chrome_3d_action.sh"
bash "$S/check_state.sh"
bash "$S/99_final.sh"
