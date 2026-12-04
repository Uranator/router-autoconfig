# 🚀 Полный алгоритм установки Tachyon "С нуля" на OpenWrt

> **Основан на успешных развёртываниях:** L-Jeans (192.168.2.1), TGP (192.168.1.1)
> **Версия Tachyon:** 1.8.7+ | **OpenWrt:** 24.10+

---

## 📋 ЧЕК-ЛИСТ ПОДГОТОВКИ

- [ ] Роутер на OpenWrt 23.05+ / 24.10+
- [ ] Минимум 16 MB свободного флеш-памяти
- [ ] Минимум 64 MB RAM (рекомендуется 128 MB+)
- [ ] Интернет на роутере (WAN работает)
- [ ] SSH доступ: `root@<IP_ROUTER>`
- [ ] Файлы `.ipk` Tachyon в `~/Downloads/` на Mac

---

## 🎯 ЭТАПЫ УСТАНОВКИ

### ЭТАП 1: Подготовка и передача файлов

**На Mac:**
```bash
# Проверка файлов
ls -lh ~/Downloads/tachyon*.ipk

# Передача на роутер (замените IP)
scp -O ~/Downloads/tachyon-core-*.ipk ~/Downloads/tachyon_*.ipk ~/Downloads/luci-app-tachyon_*.ipk root@<IP_ROUTER>:/tmp/

# Проверка на роутере
ssh root@<IP_ROUTER> 'ls -lh /tmp/tachyon*.ipk'
```

**На роутере (проверка ресурсов):**
```bash
df -h /          # Минимум 10-15 MB свободно
free -m          # Минимум 64 MB свободной RAM
```

---

### ЭТАП 2: Установка Tachyon

```bash
# На роутере
cd /tmp
opkg update
opkg install tachyon-core-*.ipk tachyon_*.ipk luci-app-tachyon_*.ipk

# Включение и запуск
/etc/init.d/tachyon enable
/etc/init.d/tachyon start

# Проверка
tachyon get_status
# Ожидается: running
tachyon show_version
```

---

### ЭТАП 3: Настройка Direct_RU (Российские ресурсы — напрямую)

```bash
# Создание секции
uci set tachyon.Direct_RU=section
uci set tachyon.Direct_RU.enabled='1'
uci set tachyon.Direct_RU.action='bypass'
uci set tachyon.Direct_RU.priority='1'

# Стандартные списки
uci add_list tachyon.Direct_RU.community_lists='ru_whitelist'
uci add_list tachyon.Direct_RU.community_lists='ru_domains'

# Критические кастомные домены (банки, госуслуги, маркетплейсы)
uci add_list tachyon.Direct_RU.domain='tinkoff.ru'
uci add_list tachyon.Direct_RU.domain='tbank.ru'
uci add_list tachyon.Direct_RU.domain='sberbank.ru'
uci add_list tachyon.Direct_RU.domain='sber.ru'
uci add_list tachyon.Direct_RU.domain='gosuslugi.ru'
uci add_list tachyon.Direct_RU.domain='mos.ru'
uci add_list tachyon.Direct_RU.domain='nalog.gov.ru'
uci add_list tachyon.Direct_RU.domain='wildberries.ru'
uci add_list tachyon.Direct_RU.domain='wb.ru'
uci add_list tachyon.Direct_RU.domain='ozon.ru'
uci add_list tachyon.Direct_RU.domain='yandex.ru'
uci add_list tachyon.Direct_RU.domain='ya.ru'
uci add_list tachyon.Direct_RU.domain='vk.com'
uci add_list tachyon.Direct_RU.domain='max.ru'

uci commit tachyon
```

---

### ЭТАП 4: Настройка подписки VPN (Happ-формат)

```bash
# Очистка старых подписок
while uci delete tachyon.@subscription[0] 2>/dev/null; do :; done

# Новая подписка (URL из subscription.env конкретного роутера)
uci add tachyon subscription
uci set tachyon.@subscription[-1].name='MainSub'
uci set tachyon.@subscription[-1].url='https://sub.whonet.cloud/<YOUR_SUB_ID>/json'
uci set tachyon.@subscription[-1].enabled='1'
uci set tachyon.@subscription[-1].interval='1h'

# Маскировка под Happ (чтобы панель отдала реальные ноды)
uci set tachyon.@subscription[-1].auto_user_agent='1'
uci set tachyon.@subscription[-1].auto_hwid='1'

uci commit tachyon
```

> **Важно:** URL подписки уникален для каждого роутера! Берётся из `configs/<router-name>/subscription.env`

---

### ЭТАП 5: Настройка VPN_All (Весь остальной трафик — через VPN)

```bash
uci add tachyon route_section
uci set tachyon.@route_section[-1].name='VPN_All'
uci set tachyon.@route_section[-1].enabled='1'
uci set tachyon.@route_section[-1].action='proxy'
uci set tachyon.@route_section[-1].priority='10'
uci set tachyon.@route_section[-1].match_all='1'

uci commit tachyon
```

> `match_all='1'` = "весь трафик, не попавший в предыдущие правила"

---

### ЭТАП 6: Настройка AdBlock (Блокировка рекламы)

```bash
uci add tachyon route_section
uci set tachyon.@route_section[-1].name='AdBlock'
uci set tachyon.@route_section[-1].enabled='1'
uci set tachyon.@route_section[-1].action='block'
uci set tachyon.@route_section[-1].priority='5'
uci add_list tachyon.@route_section[-1].community_lists='category-ads-all'

uci commit tachyon
```

> **Приоритеты:** Direct_RU (1) → AdBlock (5) → VPN_All (10)

---

### ЭТАП 7: QUIC Reject (Фикс SmartTube / YouTube)

```bash
uci set tachyon.settings.disable_quic='1'
uci commit tachyon
```

> **Как работает:** Отвергает QUIC (UDP/443) с `icmpx admin-prohibited` → клиент фоллбэчит на TCP/443 → TPROXY перехватывает → VPN.

---

### ЭТАП 8: Перезапуск и проверка

```bash
/etc/init.d/tachyon restart
sleep 15

# Проверка маршрутов
tachyon route_explain 192.168.1.0/24 ya.ru 443 tcp      # DIRECT
tachyon route_explain 192.168.1.0/24 google.com 443 tcp # PROXIED
tachyon route_explain 192.168.1.0/24 tbank.ru 443 tcp   # DIRECT

# Реальные запросы
curl -I -m 10 https://ya.ru
curl -I -m 10 https://google.com
curl -I -m 10 https://tbank.ru

# Проверка QUIC reject
nft list ruleset | grep -A 3 "udp dport 443"
```

---

### ЭТАП 9: Фиксация в Git (на Mac)

```bash
cd ~/Hermes-vaults/clean-v2/router-autoconfig

# Создание папки роутера (если новой)
mkdir -p configs/<router-name>
cp configs/l-jeans/deploy.sh configs/<router-name>/
# Создать subscription.env с правильным URL

# Коммит
git add .
git commit -m "feat(configs): add <router-name> with full Tachyon config"
git push origin main
```

---

## 🔧 ЧАСТЬ 2: ДИАГНОСТИКА И ФИКС ЗАВИСАНИЙ YOUTUBE

### Симптомы
- Зависания ("крутилка") через ~36 минут просмотра
- Короткие паузы, затем продолжение
- Особенно на SmartTube / YouTube TV

### Причины
1. **QUIC сессии** — долго живут, переполняют conntrack
2. **conntrack переполнение** — таблица забивается, новые соединения дропаются
3. **UDP нестабильность** — VPN туннель теряет UDP пакеты

---

### ЭТАП 10: Сбор диагностики

```bash
# На роутере во время зависания
top -bn1 | head -20
free -m

# Conntrack
cat /proc/sys/net/netfilter/nf_conntrack_count
cat /proc/sys/net/netfilter/nf_conntrack_max

# Логи Tachyon
logread | grep -i tachyon | tail -50

# QUIC reject проверка
nft list ruleset | grep -A 3 "udp dport 443"
```

---

### ЭТАП 11: Фиксы (по порядку эффективности)

#### Фикс A: Очистка conntrack по cron
```bash
cat > /usr/bin/flush_conntrack.sh << 'EOF'
#!/bin/sh
echo f > /proc/net/nf_conntrack
EOF
chmod +x /usr/bin/flush_conntrack.sh
echo "*/30 * * * * /usr/bin/flush_conntrack.sh" >> /etc/crontabs/root
/etc/init.d/cron restart
```

#### Фикс B: Увеличение лимита conntrack
```bash
echo "net.netfilter.nf_conntrack_max=65536" >> /etc/sysctl.conf
sysctl -p
```

#### Фикс C: Включение mux (мультиплексирование)
```bash
uci set tachyon.@subscription[0].mux='1'
uci commit tachyon
/etc/init.d/tachyon restart
```

#### Фикс D: UDP over TCP (инкапсуляция)
```bash
uci set tachyon.settings.udp_over_tcp='1'
uci commit tachyon
/etc/init.d/tachyon restart
```

#### Фикс E: Desync preset для YouTube
```bash
uci set tachyon.Desync_YouTube.desync_preset='auto'
uci commit tachyon
/etc/init.d/tachyon restart
```

#### Фикс F: MTU оптимизация
```bash
tachyon apply_quick_fix optimize_mtu
/etc/init.d/tachyon restart
```

---

### ЭТАП 12: Мониторинг

После применения фиксов — тест 1+ час YouTube/SmartTube.

**Критерии успеха:**
- Нет зависаний > 5 секунд
- Переключение качества мгновенное
- Нет "крутилки" через 36 минут

---

## 📦 ГИТ РЕПОЗИТОРИЙ

```
router-autoconfig/
├── configs/
│   ├── templates/
│   │   └── tachyon-base.template.conf  # Базовый шаблон с disable_quic='1'
│   ├── l-jeans/                        # Рабочий конфиг
│   ├── tgp/                            # Рабочий конфиг  
│   ├── megadeath/                      # Готов к деплою
│   ├── jeka-d/                         # Отложен (нет SSH)
│   └── ...                             # Остальные роутеры
├── docs/
│   └── INSTALLATION_ALGORITHM.md       # Этот файл
├── DEPLOY_CHECKLIST.md                 # Чек-лист раскатки
└── README.md
```

---

## 🚀 БЫСТРЫЙ СТАРТ ДЛЯ НОВОГО РОУТЕРА

```bash
# 1. На Mac - создать папку
mkdir -p ~/Hermes-vaults/clean-v2/router-autoconfig/configs/<new-router>
cp ~/Hermes-vaults/clean-v2/router-autoconfig/configs/l-jeans/deploy.sh ~/Hermes-vaults/clean-v2/router-autoconfig/configs/<new-router>/
# Создать subscription.env с URL

# 2. На роутере - одна команда
wget -qO- https://raw.githubusercontent.com/Uranator/router-autoconfig/main/configs/<router-name>/deploy.sh | sh

# 3. Проверка
tachyon route_explain <LAN_CIDR> ya.ru 443 tcp
tachyon route_explain <LAN_CIDR> google.com 443 tcp
```

---

## ✅ ИТОГОВЫЙ ЧЕК-ЛИСТ УСПЕХА

- [ ] Tachyon установлен и запущен
- [ ] Direct_RU: ya.ru, tbank.ru → DIRECT
- [ ] VPN_All: google.com, youtube.com → PROXIED
- [ ] AdBlock: реклама блокируется
- [ ] QUIC Reject: `disable_quic='1'`, nftables REJECT для UDP/443
- [ ] SmartTube/YouTube: нет зависаний 1+ час
- [ ] Git коммит сделан, pushed
- [ ] subscription.env не тронут

---

*Документ создан на основе успешных развёртываний на L-Jeans и TGP (декабрь 2026)*