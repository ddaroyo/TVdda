#!/usr/bin/env bash
# TVdda WebApp & Cloudflare Tunnel Stopper
systemctl --user stop tvwa-tunnel tvwa-server
echo "Stopped TVdda Server and Cloudflare Tunnel."
