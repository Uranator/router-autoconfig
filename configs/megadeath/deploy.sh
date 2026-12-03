#!/bin/sh
# Deploy script for MegaDeath router

set -e

# Load environment variables
source /etc/tachyon/subscription.env

echo "Deploying Tachyon config for ${ROUTER_HOSTNAME}..."

# Calculate CIDR from LAN IP
ROUTER_LAN_CIDR="${ROUTER_LAN_IP%.*}.0/24"

# Generate HWID from MAC (same as Tachyon does)
MAC=$(cat /sys/class/net/br-lan/address 2>/dev/null | tr -d ':' | tr '[:lower:]' '[:upper:]')
HWID=$(echo -n "${MAC}${ROUTER_MODEL}" | md5sum | cut -c1-16 | sed 's/\(....\)/-/g;s/-$//')

# Download template from GitHub
wget -q -O /tmp/tachyon.template.conf "https://raw.githubusercontent.com/Uranator/router-autoconfig/main/configs/templates/tachyon-base.template.conf"

# Replace all placeholders
sed   -e "s|{{VPN_SUBSCRIPTION_URL}}|${VPN_SUBSCRIPTION_URL}|g"   -e "s|{{ROUTER_LAN_CIDR}}|${ROUTER_LAN_CIDR}|g"   -e "s|{{HWID}}|${HWID}|g"   -e "s|{{ROUTER_MODEL}}|${ROUTER_MODEL}|g"   /tmp/tachyon.template.conf > /tmp/tachyon.ready.conf

# Apply config
cp /tmp/tachyon.ready.conf /etc/config/tachyon
uci set tachyon.settings.default_route='direct'
uci commit tachyon

# Restart tachyon
/etc/init.d/tachyon restart
echo "Done. Config for ${ROUTER_HOSTNAME} applied."
