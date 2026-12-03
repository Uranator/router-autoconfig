# Router Configs Directory

This directory contains per-router configuration folders and shared templates.

## Structure

```
configs/
├── templates/                 # Base templates (shared)
│   └── tachyon-base.template.conf
├── l-jeans/                   # Example router folder
│   ├── deploy.sh              # Deploy script (copy & customize)
│   ├── subscription.env       # Subscription credentials (EDIT THIS)
│   └── l-jeans-live.conf      # Generated live config (do not edit manually)
└── <new-router>/              # Your new router folder here
```

## Adding a New Router

1. **Create a new folder** under `configs/` with your router name:
   ```bash
   mkdir configs/my-router
   ```

2. **Copy the deploy script** from an existing router (e.g., `l-jeans`):
   ```bash
   cp configs/l-jeans/deploy.sh configs/my-router/
   chmod +x configs/my-router/deploy.sh
   ```

3. **Create `subscription.env`** with your credentials:
   ```bash
   cp configs/l-jeans/subscription.env configs/my-router/
   # EDIT THIS FILE with your actual subscription details
   ```

4. **Edit `subscription.env`** — required variables:
   ```bash
   SUBSCRIPTION_URL="https://your-provider.com/subscribe?token=xxx"
   ROUTER_NAME="my-router"
   # Optional overrides:
   # TEMPLATE="configs/templates/tachyon-base.template.conf"
   # OUTPUT="configs/my-router/my-router-live.conf"
   ```

5. **Run the deploy script**:
   ```bash
   cd configs/my-router
   ./deploy.sh
   ```
   This will:
   - Fetch the subscription
   - Render the template with your credentials
   - Output the live config to `<router>-live.conf`
   - (Optionally) push to the router via SSH/SCP if configured

## Important: VPN Disabled → Internet Still Works

When a VPN section in the template has `enabled=0`, the generated config sets `default_route='direct'`.

**Result:** Traffic bypasses the VPN tunnel and goes straight out the WAN interface. The router stays online and reachable even when all VPN upstreams are disabled.

Do **not** remove the `default_route` logic from the template — it is the fallback that keeps the router functional.

## Template Location

Base template lives in `configs/templates/tachyon-base.template.conf`. All router folders should reference this (or their own copy) via the `TEMPLATE` variable in `subscription.env`.

## Generated Files

Files named `*-live.conf` are **generated artifacts**. Do not edit them directly — edit the template or `subscription.env` and re-run `deploy.sh`.

## Автообновление конфига (cron)

1. **Скачать скрипт:**
   ```bash
   wget -O /usr/bin/check_update.sh https://raw.githubusercontent.com/Uranator/router-autoconfig/main/configs/templates/check_update.sh
   chmod +x /usr/bin/check_update.sh
   ```

2. **Добавить в cron (каждые 6 часов):**
   ```bash
   echo "0 */6 * * * /usr/bin/check_update.sh" >> /etc/crontabs/root
   /etc/init.d/cron restart
   ```