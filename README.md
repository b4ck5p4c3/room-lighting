# Освещение мастерской

- [`old-era`](old-era/) — две панели ЭРА.
- [`new-titan`](new-titan/) — четыре панели Arlight, по одной у каждого угла.

## Radiance

Скачайте [Radiance 6.0.4 для Linux x86-64](https://github.com/LBNL-ETA/Radiance/releases/download/rad6R0P4/Radiance_cd54b8c0_Linux.zip) и распакуйте из корня проекта:

```sh
mkdir -p radiance
unzip -p /путь/к/Radiance_cd54b8c0_Linux.zip | tar -xz --strip-components=4 -C radiance
RAYPATH="$PWD/radiance/lib" radiance/bin/rtrace -version
```

`--strip-components=4` убирает вложенный префикс `radiance-…-Linux/usr/local/radiance/` из путей архива. Тогда `bin/` и `lib/` попадают прямо в `radiance/`, где их ищет скрипт.

## Расчёт и PNG

Нужны Python 3.11+ и `uv` для генерации PNG. Для ЭРА замените `new-titan` на `old-era`:

```sh
python3 trace.py new-titan /tmp/titan.csv
uv run render_map.py new-titan/map.toml /tmp/titan.csv /tmp/titan-map
```

Команды Radiance и их ключи пояснены в [`trace.py`](trace.py).
