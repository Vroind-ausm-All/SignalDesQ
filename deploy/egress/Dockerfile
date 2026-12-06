# SignalDesk – Egress-Gateway (AP14, R6.1): hält das Netz des Serverdienstes und lädt die Ausgangsregeln.
# Der Dienst läuft in einem eigenen Container mit network_mode "service:egress" (deploy/docker-compose.staging.yml) und
# hat selbst keine Rechte am Netz. Fällt das Gateway aus, hat der Dienst kein Netz (fail closed).
# Basis per Digest gepinnt (ubuntu:24.04, Stand 23.11.2026); nftables aus dem signierten Ubuntu-Archiv mit fester Version.
# Ist die Version nicht mehr verfügbar, bricht der Bau ab: dann Version und Digest bewusst anheben (Skill dependency-security).
FROM ubuntu@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update \
 && apt-get install -y --no-install-recommends nftables=1.0.9-1ubuntu0.2 \
 && rm -rf /var/lib/apt/lists/*
COPY egress.nft /etc/signaldesk/egress.nft
# Benutzerkennung des Dienstes im Container und Resolver (Docker: eingebauter DNS 127.0.0.11)
ENV SD_USER=10001 DNS_SERVER=127.0.0.11
CMD ["sh", "-c", "nft -D sd_user=\"$SD_USER\" -D dns_server=\"$DNS_SERVER\" -f /etc/signaldesk/egress.nft && exec sleep infinity"]
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD nft list chain inet signaldesk_egress ausgang > /dev/null
