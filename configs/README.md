# Router Autoconfig

Автоматизированное развёртывание конфигурации Tachyon для парка роутеров.

## Структура

```
configs/
├── templates/
│   └── tachyon-base.template.conf    # Базовый шаблон с плейсхолдерами
├── tgp/                              # TGP роутер
│   ├── subscription.env              # Конфиг подписки
│   └── deploy.sh                     # Скрипт развёртывания
├── jeka-d/                           # Jeka D роутер
│   ├── subscription.env
│   └── deploy.sh
├── megadeath/                        # MegaDeath роутер
│   ├── subscription.env
│   └── deploy.sh
└── l-jeans/                          # L-Jeans (уже настроен)
    ├── subscription.env
    └── deploy.sh
```

## Плейсхолдеры в шаблоне

| Плейсхолдер | Источник | Описание |
|-------------|----------|----------|
| `{{VPN_SUBSCRIPTION_URL}}` | `subscription.env` | URL подписки VPN |
| `{{ROUTER_LAN_CIDR}}` | Вычисляется из `ROUTER_LAN_IP` | Подсеть LAN (например `192.168.1.0/24`) |
| `{{HWID}}` | Генерируется из MAC + MODEL | Уникальный ID устройства для Happ заголовков |
| `{{ROUTER_MODEL}}` | `subscription.env` | Модель роутера (например `Cudy WR3000S v1`) |

## Быстрое развёртывание на роутере

```bash
# 1. Скачай deploy.sh для своего роутера
wget -qO /tmp/deploy.sh https://raw.githubusercontent.com/Uranator/router-autoconfig/main/configs/tgp/deploy.sh
chmod +x /tmp/deploy.sh

# 2. Создай subscription.env на роутере
mkdir -p /etc/tachyon
cat > /etc/tachyon/subscription.env << 'EOF'
VPN_SUBSCRIPTION_URL=https://sub.whonet.cloud/ВАША_ПОДПИСКА
ROUTER_HOSTNAME=tgp
ROUTER_LAN_IP=192.168.1.1
ROUTER_MODEL=Cudy WR3000S v1
EOF

# 3. Запусти деплой
/tmp/deploy.sh
```

## Ручной деплой (если wget не работает)

```bash
# На Mac/PC:
cd ~/Hermes-vaults/clean-v2/router-autoconfig/configs/tgp
scp deploy.sh subscription.env root@192.168.1.1:/tmp/

# На роутере:
cd /tmp && chmod +x deploy.sh && ./deploy.sh
```

## Добавление нового роутера

1. Создай папку: `mkdir -p configs/<router-name>`
2. Скопируй `deploy.sh` из существующего роутера
3. Создай `subscription.env` с настройками:
   ```bash
   VPN_SUBSCRIPTION_URL=https://sub.whonet.cloud/ВАША_ПОДПИСКА
   ROUTER_HOSTNAME=<имя>
   ROUTER_LAN_IP=192.168.X.1
   ROUTER_MODEL=<модель роутера>
   ```
4. Запуши в Git: `git add . && git commit -m "feat: add <router-name>" && git push`

## Автообновление (cron на роутере)

```bash
# Раз в 6 часов проверять обновления
echo "0 */6 * * * /usr/bin/tachyon list_update_if_due" >> /etc/crontabs/root
/etc/init.d/cron restart
```

## Важные замечания

- **VPN работает через manual outbound_json** в шаблоне (subscription API Tachyon не генерирует outbounds в core config)
- **Direct_RU** - российский трафик напрямую (priority 1)
- **AdBlock** - блокировка рекламы (priority 5)  
- **VPN_All** - всё остальное через VPN (priority 10)
- **Default route = direct** - фоллбэк при падении VPN

## Подписки

| Роутер | Подписка | Назначение |
|--------|----------|------------|
| TGP | `cDJqmubfzWPFbtuB` | MacBooks (3 слота) |
| Jeka D | `FwqhPoRqmjzgkkQc` | Основная |
| MegaDeath | `cDJqmubfzWPFbtuB` | MacBooks (3 слота) |

## 🚀 Что нового в шаблоне (v1.1)
- **QUIC Reject**: UDP/443 (QUIC) отвергается с `icmpx admin-prohibited`, клиенты автоматически фоллбэчат на TCP/443 → работает через VPN.
- Проверено на TGP: SmartTube и YouTube без зависаний.
- Для активации на роутере — выполни `deploy.sh` заново.
