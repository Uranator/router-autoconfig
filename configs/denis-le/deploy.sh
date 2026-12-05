#!/bin/sh
# Deploy script for router

set -e

# Load environment variables
. /etc/tachyon/subscription.env

# Calculate CIDR from LAN IP
ROUTER_LAN_CIDR="${ROUTER_LAN_IP%.*}.0/24"

# Escape sed special chars in VPN_SUBSCRIPTION_URL
escaped_url=$(printf '%s\n' "${VPN_SUBSCRIPTION_URL}" | sed 's/[[\.*^$()+?{|\\]/\\&/g')

# Escape sed special chars in VPN_OUTBOUND_JSON
escaped_outbound=$(printf '%s\n' "${VPN_OUTBOUND_JSON}" | sed 's/[[\.*^$()+?{|\\]/\\&/g')

# Download template from GitHub
wget -q -O /tmp/tachyon.template.conf "https://raw.githubusercontent.com/uranator/router-autoconfig/main/configs/templates/tachyon-base.template.conf" || {
    echo "Failed to download template" >&2
    exit 1
}

# Replace all placeholders
sed   -e "s|{{VPN_SUBSCRIPTION_URL}}|${escaped_url}|g"   -e "s|{{ROUTER_LAN_CIDR}}|${ROUTER_LAN_CIDR}|g"   -e "s|{{VPN_OUTBOUND_JSON}}|${escaped_outbound}|g"   /tmp/tachyon.template.conf > /etc/config/tachyon

# Set default route to direct
uci set tachyon.settings.default_route='direct'
uci commit tachyon

# Restart tachyon service
/etc/init.d/tachyon restart