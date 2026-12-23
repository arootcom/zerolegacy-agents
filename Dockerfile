# Образ песочницы: контейнера, в котором ADE исполняет команды агента при разработке Процессного фреймворка для управляемой ИИ-разработки.
# Контейнер запускается файлом zerolegacy-agents-dev.yaml, инструкция — в sandbox.md рядом.
#
# В образе только инструменты для работы с репозиторием, выхода в сеть и проверки схем.
# Сам репозиторий в образ не входит: он подключается томом при запуске,
# а в контекст сборки не попадает ничего (.dockerignore).
#
# База — Debian с glibc: ADE предъявляют к контейнеру свои требования к системе, и ZCode,
# например, требует glibc >= 2.28 и не работает на Alpine.
FROM debian:13-slim
# git — работа с репозиторием, python3 — команда проверки develop/check.py,
# procps — ps, top и другие команды о процессах контейнера.
# curl — запросы к HTTP-серверам из оболочки.
# python3-pip — pip: поставить Python-пакет, которого нет в образе, в домашний каталог агента
# (с флагом --break-system-packages — команда в sandbox.md).
# ca-certificates — корневые сертификаты: без них git, curl и pip не проверяют HTTPS-серверы.
# librsvg2-bin — rsvg-convert: рендер схем *.svg в PNG, чтобы проверить рисунок и текст на нем.
# fonts-liberation — Liberation Sans и Liberation Mono: шрифты из font-family схем, с кириллицей.
# fontconfig — поиск шрифтов: fc-list показывает, какие шрифты видит рендер.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git python3 ca-certificates procps curl python3-pip \
        librsvg2-bin fonts-liberation fontconfig \
    && rm -rf /var/lib/apt/lists/*
# Репозиторий подключается сюда — команды агента начинаются в нем.
WORKDIR /workspace
# Контейнер только работает: ADE подключается к работающему контейнеру и сама запускает в нем команды.
CMD ["sleep", "infinity"]
