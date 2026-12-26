#!/bin/bash
# fix_transparent_theme.sh — разовая подсказка при переходе 2.4.6 -> 2.4.7.
#
# 2.4.6 делала «тонкую» копию ТОЛЬКО активной темы Breeze (и светлая
# выходила сломанной). 2.4.7 собирает обе темы. У тех, кто пришёл с 2.4.6,
# в домашнем каталоге осталась одна (возможно нерабочая) копия.
#
# Если наша копия ровно одна из двух — предлагаем один раз выключить и снова
# включить опцию «Прозрачная панель». Ничего не меняем и не пересобираем.
# Вызывается один раз при старте программы, в очередь действий не входит.

USER_THEME_DIR="$HOME/.local/share/plasma/desktoptheme"

# «Наша» копия — папка темы, в которой нет посторонних файлов
# (только наши шесть фонов *.svgz + metadata.json-ссылка).
is_ours() {
    local dest="$1"
    [ -d "$dest" ] || return 1
    while IFS= read -r -d '' f; do
        local rel="${f#"$dest"/}"
        case "$rel" in
            widgets/panel-background.svgz|dialogs/background.svgz|widgets/tooltip.svgz|\
            translucent/widgets/panel-background.svgz|translucent/dialogs/background.svgz|\
            translucent/widgets/tooltip.svgz|metadata.json) ;;
            *) return 1 ;;
        esac
    done < <(find "$dest" -type f -print0)
    return 0
}

COUNT=0
for theme in default breeze-dark; do
    is_ours "$USER_THEME_DIR/$theme" && COUNT=$((COUNT+1))
done

# Всё в порядке: либо ничего не собрано, либо собраны обе темы.
[ "$COUNT" -eq 1 ] || exit 0

kdialog --title "Прозрачная панель" --msgbox \
"Прозрачная панель включалась на старой версии
программы. Чтобы она работала правильно — в том
числе без ошибок на экране выхода из системы,
выключите и снова включите опцию
«Прозрачная панель».
В дальнейшем это делать не потребуется." >/dev/null 2>&1

exit 0
