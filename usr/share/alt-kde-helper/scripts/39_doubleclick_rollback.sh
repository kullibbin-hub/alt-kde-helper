#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткат: открытие файлов одним кликом\033[0m"
echo -e "\033[1;36m========================================\033[0m"

echo -e "\033[1;33m→ Возврат открытия файлов одним кликом (как в KDE по умолчанию)...\033[0m"
kwriteconfig6 --file kdeglobals --group KDE --key SingleClick true

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
rm -f "$STATE_DIR/39_doubleclick_action.sh"

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Откат выполнен успешно\033[0m"
echo -e "\033[1;33m⚠ Изменение применится в новых окнах Dolphin и файловых диалогов.\033[0m"
