#!/bin/sh
# Auto-update check script for Tachyon router config
# Runs via cron on the router to pull latest config from GitHub

set -e

# Configuration
REPO_BASE="https://raw.githubusercontent.com/uranator/router-autoconfig/main"
TEMPLATE_URL="${REPO_BASE}/configs/templates/tachyon-base.template.conf"
CONFIG_DIR="/etc/tachyon"
LOCAL_CONFIG="${CONFIG_DIR}/tachyon.conf"
LOCAL_SUBSCRIPTION="${CONFIG_DIR}/subscription.env"
TEMP_TEMPLATE="/tmp/tachyon.template.conf"
TEMP_SUBSCRIPTION="/tmp/subscription.env"
TEMP_CONFIG="/tmp/tachyon.new.conf"
HASH_FILE="${CONFIG_DIR}/.config_hash"

# Get router hostname from UCI
ROUTER_NAME=$(uci -q get system.@system[0].hostname 2>/dev/null || hostname)
[ -z "${ROUTER_NAME}" ] && ROUTER_NAME="unknown"

# Router-specific config URL (e.g., configs/anton/subscription.env)
ROUTER_CONFIG_URL="${REPO_BASE}/configs/${ROUTER_NAME}/subscription.env"

log() {
    logger -t "tachyon-update" "$1"
    echo "$1"
}

# Compute hash of a file
file_hash() {
    [ -f "$1" ] && sha256sum "$1" | cut -d' ' -f1 || echo "none"
}

log "Starting config update check for router: ${ROUTER_NAME}"

# Download template
log "Downloading template from ${TEMPLATE_URL}"
if ! wget -q -O "${TEMP_TEMPLATE}" "${TEMPLATE_URL}"; then
    log "ERROR: Failed to download template"
    exit 1
fi

# Download router-specific subscription.env
log "Downloading subscription.env from ${ROUTER_CONFIG_URL}"
if ! wget -q -O "${TEMP_SUBSCRIPTION}" "${ROUTER_CONFIG_URL}"; then
    log "ERROR: Failed to download subscription.env for ${ROUTER_NAME}"
    exit 1
fi

# Load subscription URL from downloaded subscription.env
if [ -f "${TEMP_SUBSCRIPTION}" ]; then
    . "${TEMP_SUBSCRIPTION}"
else
    log "ERROR: subscription.env not downloaded"
    exit 1
fi

[ -z "${VPN_SUBSCRIPTION_URL}" ] && { log "ERROR: VPN_SUBSCRIPTION_URL not set in subscription.env"; exit 1; }

# Generate new config by substituting placeholder
log "Generating new config with subscription URL"
sed "s|{{VPN_SUBSCRIPTION_URL}}|${VPN_SUBSCRIPTION_URL}|g" "${TEMP_TEMPLATE}" > "${TEMP_CONFIG}"

# Compare hashes
NEW_HASH=$(file_hash "${TEMP_CONFIG}")
OLD_HASH=$(file_hash "${LOCAL_CONFIG}")

if [ "${NEW_HASH}" = "${OLD_HASH}" ]; then
    log "Config unchanged (hash: ${NEW_HASH}), skipping update"
    # Still update subscription.env if it changed
    SUB_NEW_HASH=$(file_hash "${TEMP_SUBSCRIPTION}")
    SUB_OLD_HASH=$(file_hash "${LOCAL_SUBSCRIPTION}")
    if [ "${SUB_NEW_HASH}" != "${SUB_OLD_HASH}" ]; then
        log "subscription.env changed, updating"
        cp "${TEMP_SUBSCRIPTION}" "${LOCAL_SUBSCRIPTION}"
    fi
    exit 0
fi

log "Config changed (old: ${OLD_HASH}, new: ${NEW_HASH}), applying update"

# Apply new config
cp "${TEMP_CONFIG}" "${LOCAL_CONFIG}"
cp "${TEMP_SUBSCRIPTION}" "${LOCAL_SUBSCRIPTION}"

# Save new hash
echo "${NEW_HASH}" > "${HASH_FILE}"

# Set default route to direct via UCI
uci set tachyon.settings.default_route='direct'
uci commit tachyon

# Restart tachyon service
log "Restarting tachyon service"
/etc/init.d/tachyon restart

log "Update complete"