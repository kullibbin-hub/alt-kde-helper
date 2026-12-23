#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткрытие файлов двойным кликом\033[0m"
echo -e "\033[1;36m========================================\033[0m"

echo -e "\033[1;33m→ Включение двойного клика для открытия файлов...\033[0m"
kwriteconfig6 --file kdeglobals --group KDE --key SingleClick false

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"
touch "$STATE_DIR/$(basename "$0")"

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Файлы будут открываться двойным кликом\033[0m"
echo -e "\033[1;33m⚠ Изменение применится в новых окнах Dolphin и файловых диалогов.\033[0m"
