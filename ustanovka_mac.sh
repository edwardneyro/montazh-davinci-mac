#!/bin/bash
# Ставит Python и пакеты для поиска ударов в музыке. Нужен только скиллу davinci-spidramp.
# Запуск: bash ustanovka_mac.sh
# Повторный запуск безопасен.
set -u
cd "$(dirname "$0")" || exit 1

stop() { echo "Стоп: $1"; exit 1; }

[ "$(uname -s)" = "Darwin" ] || stop "этот файл для Mac"
# sysctl видит чип Apple, даже если Терминал запущен через Rosetta
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] || stop "нужен Mac с чипом Apple (M1 и новее). Для Intel нет нужных пакетов, остальные скиллы работают без этой установки."
macos=$(sw_vers -productVersion | cut -d. -f1)
[ "$macos" -ge 14 ] || stop "нужна macOS 14 или новее, у вас $(sw_vers -productVersion)"

brew=/opt/homebrew/bin/brew
if [ ! -x "$brew" ]; then
    echo "Сначала поставьте Homebrew: откройте https://brew.sh, скопируйте оттуда команду в Терминал."
    echo "Потом запустите этот файл ещё раз."
    exit 1
fi

if "$brew" list --formula python@3.12 >/dev/null 2>&1; then
    echo "Python уже есть"
else
    echo "Ставлю Python"
    "$brew" install python@3.12 || stop "не удалось поставить Python"
fi

echo "Пакеты Python"
if [ ! -x .venv/bin/python ]; then
    "$("$brew" --prefix python@3.12)/bin/python3.12" -m venv .venv || stop "не удалось создать .venv"
fi
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || stop "не поставились пакеты Python"
echo "Готово. Если шрифты ещё не стоят: откройте папку fonts и дважды щёлкните каждый файл .ttf."