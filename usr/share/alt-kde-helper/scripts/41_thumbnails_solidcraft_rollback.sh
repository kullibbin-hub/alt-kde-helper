#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткат: показ миниатюр для файлов SolidCraft (.sc)\033[0m"
echo -e "\033[1;36m========================================\033[0m"

akhdo rm -f /usr/local/bin/solidcraft-thumbnail
akhdo rm -f /usr/share/thumbnailers/solidcraft.thumbnailer
akhdo rm -f /usr/share/mime/packages/solidcraft.xml
akhdo update-mime-database /usr/share/mime
kbuildsycoca6 --noincremental >/dev/null 2>&1

CUR=$(kreadconfig6 --file dolphinrc --group PreviewSettings --key Plugins --default __ABSENT__ 2>/dev/null)
if [ "$CUR" != "__ABSENT__" ]; then
    NEW=$(echo "$CUR" | tr ',' '\n' | grep -vx 'solidcraft' | paste -sd, -)
    kwriteconfig6 --file dolphinrc --group PreviewSettings --key Plugins "$NEW"
fi

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
rm -f "$STATE_DIR/41_thumbnails_solidcraft_action.sh"

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Откат выполнен успешно\033[0m"
