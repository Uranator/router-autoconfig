# 📋 Чек-лист раскатки конфига на роутеры

## Порядок действий (на каждом роутере):

1. Зайти по SSH: `ssh root@<IP>`
2. Скачать свежий `deploy.sh`:
   ```bash
   wget -O /tmp/deploy.sh https://raw.githubusercontent.com/Uranator/router-autoconfig/main/configs/<router-name>/deploy.sh
   sh /tmp/deploy.sh
   ```
3. Проверить маршруты:
   ```bash
   tachyon route_explain <LAN_CIDR> ya.ru 443 tcp         # DIRECT
   tachyon route_explain <LAN_CIDR> google.com 443 tcp    # PROXIED
   tachyon route_explain <LAN_CIDR> tbank.ru 443 tcp      # DIRECT
   ```
4. Проверить QUIC-reject:
   ```bash
   nft list ruleset | grep -A 2 "udp dport 443 reject"
   ```
5. Проверить подписку:
   ```bash
   curl -I -m 10 https://google.com  # должно работать
   ```

## Роутеры к раскатке:

- [ ] L-Jeans (192.168.2.1)
- [ ] TGP (192.168.1.1) — уже работает, но можно перепроверить
- [ ] MegaDeath (IP TBD)
- [ ] Denis Le (IP TBD)
- [ ] Montana (IP TBD)
- [ ] US (IP TBD)
- [ ] Anton (IP TBD)
- [ ] Jeka D — отложен (нет SSH)
