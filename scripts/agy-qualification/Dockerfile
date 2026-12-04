FROM ubuntu:24.04
LABEL dev.asr-studio.issue="314"
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates dbus gnome-keyring libsecret-tools python3 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10002 qualification \
    && groupadd --gid 10001 asr-studio \
    && useradd --uid 10002 --gid 10002 --home-dir /profile --no-create-home qualification \
    && install -d -o 10002 -g 10002 -m 0700 /profile /session \
    && install -d /opt/qualification /run/secrets
COPY session.sh /opt/qualification/session.sh
USER 10002:10002
ENV HOME=/profile XDG_CONFIG_HOME=/profile/.config XDG_DATA_HOME=/profile/.local/share \
    XDG_CACHE_HOME=/profile/.cache XDG_STATE_HOME=/profile/.local/state XDG_RUNTIME_DIR=/session \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/session/bus
WORKDIR /session
ENTRYPOINT ["/bin/sh", "/opt/qualification/session.sh"]
