#!/bin/sh
# Deploy script for L-Jeans router

set -e

# Load environment variables
source /etc/tachyon/subscription.env

# Download template from GitHub
wget -q -O /tmp/tachyon.template.conf "https://raw.githubusercontent.com/uranator/router-autoconfig/main/configs/templates/tachyon-base.template.conf"

# Replace placeholder with subscription URL
sed "s|{{VPN_SUBSCRIPTION_URL}}|${VPN_SUBSCRIPTION_URL}|g" /tmp/tachyon.template.conf > /etc/config/tachyon

# Set default route to direct
uci set tachyon.settings.default_route='direct'
uci commit tachyon

# Restart tachyon service
/etc/init.d/tachyon restart