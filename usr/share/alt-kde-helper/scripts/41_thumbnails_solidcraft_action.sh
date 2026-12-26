#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mПоказ миниатюр для файлов SolidCraft (.sc)\033[0m"
echo -e "\033[1;36m========================================\033[0m"

if ! command -v unzip &>/dev/null; then
    echo -e "\033[1;33m→ Установка unzip...\033[0m"
    akhdo apt-get install -y unzip || { echo -e "\033[1;31m❌ Не удалось установить unzip\033[0m"; exit 1; }
fi

echo -e "\033[1;33m→ Создание /usr/local/bin/solidcraft-thumbnail...\033[0m"
akhdo tee /usr/local/bin/solidcraft-thumbnail > /dev/null << 'EOF'
#!/bin/bash
INPUT="$1"
OUTPUT="$2"

# не создавать OUTPUT, если превью внутри нет
if ! unzip -l "$INPUT" cache/thumbnail.png >/dev/null 2>&1; then
    exit 1
fi
mkdir -p "$(dirname "$OUTPUT")"
unzip -p "$INPUT" cache/thumbnail.png > "$OUTPUT"
if [ -s "$OUTPUT" ]; then
    exit 0
else
    rm -f "$OUTPUT"
    exit 1
fi
EOF
akhdo chmod +x /usr/local/bin/solidcraft-thumbnail

echo -e "\033[1;33m→ Создание /usr/share/thumbnailers/solidcraft.thumbnailer...\033[0m"
akhdo tee /usr/share/thumbnailers/solidcraft.thumbnailer > /dev/null << 'EOF'
[Thumbnailer Entry]
TryExec=/usr/local/bin/solidcraft-thumbnail
Exec=/usr/local/bin/solidcraft-thumbnail %i %o %s
MimeType=application/x-solidcraft;
EOF

echo -e "\033[1;33m→ Создание /usr/share/mime/packages/solidcraft.xml...\033[0m"
akhdo tee /usr/share/mime/packages/solidcraft.xml > /dev/null << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-solidcraft">
    <comment>SolidCraft design</comment>
    <magic priority="80">
      <match value="PK\003\004" type="string" offset="0">
        <match value="document.json" type="string" offset="30"/>
      </match>
    </magic>
    <glob pattern="*.sc" weight="80"/>
  </mime-type>
</mime-info>
EOF

echo -e "\033[1;33m→ Обновление базы MIME и кэша KDE...\033[0m"
akhdo update-mime-database /usr/share/mime
kbuildsycoca6 --noincremental >/dev/null 2>&1

# сбросить возможные «негативные» записи о превью
rm -rf "$HOME/.cache/thumbnails/fail"

echo -e "\033[1;33m→ Включение превью SolidCraft в Dolphin...\033[0m"
CUR=$(kreadconfig6 --file dolphinrc --group PreviewSettings --key Plugins --default __ABSENT__ 2>/dev/null)
if [ "$CUR" != "__ABSENT__" ] && ! echo ",$CUR," | grep -q ',solidcraft,'; then
    if [ -n "$CUR" ]; then NEW="$CUR,solidcraft"; else NEW="solidcraft"; fi
    kwriteconfig6 --file dolphinrc --group PreviewSettings --key Plugins "$NEW"
fi

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"
touch "$STATE_DIR/$(basename "$0")"

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Миниатюры для SolidCraft настроены\033[0m"
