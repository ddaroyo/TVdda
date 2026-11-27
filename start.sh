#!/usr/bin/env bash
# TVdda WebApp Starter
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "Starting TVdda Server..."
systemctl --user daemon-reload
systemctl --user restart tvwa-server

# Check Tailscale Funnel
FUNNEL_URL=""
if command -v tailscale >/dev/null 2>&1; then
    DNS_NAME=$(tailscale status --json 2>/dev/null | grep -m1 '"DNSName"' | cut -d'"' -f4 | sed 's/\.$//')
    if [ -n "$DNS_NAME" ]; then
        FUNNEL_URL="https://$DNS_NAME"
    fi
fi

# Optional: Cloudflare Tunnel as fallback
if systemctl --user is-active --quiet tvwa-tunnel 2>/dev/null; then
    CLOUDFLARE_URL=$(grep -oE "https://[a-zA-Z0-9-]+\.trycloudflare\.com" "$DIR/tunnel.log" 2>/dev/null | tail -n 1)
fi

PRIMARY_URL="${FUNNEL_URL:-$CLOUDFLARE_URL}"
if [ -n "$PRIMARY_URL" ]; then
    echo "$PRIMARY_URL" > "$DIR/current_url.txt"
fi

echo "=========================================================="
echo "  [TVdda WebApp Running]"
echo "  Local Wi-Fi:   http://192.168.0.12:8080"
echo "  Tailscale IP:   http://100.72.49.30:8080"
if [ -n "$FUNNEL_URL" ]; then
echo "  Fixed Public:  $FUNNEL_URL"
fi
if [ -n "$CLOUDFLARE_URL" ]; then
echo "  Cloudflare:    $CLOUDFLARE_URL"
fi
echo "=========================================================="
