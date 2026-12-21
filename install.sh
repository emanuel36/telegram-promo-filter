#!/usr/bin/env bash
# Install the filter as a systemd user service that starts with the machine.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
uv_bin="$(command -v uv)"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

cd "$project_dir"
[[ -f .env ]] || { echo "Crie o .env a partir do .env.example primeiro." >&2; exit 1; }
"$uv_bin" sync --frozen
chmod 600 .env
find "$project_dir" -maxdepth 1 -name '*.session' -exec chmod 600 {} +

mkdir -p "$unit_dir"
sed -e "s|@PROJECT_DIR@|$project_dir|" -e "s|@UV@|$uv_bin|" \
  deploy/promo-filter.service > "$unit_dir/promo-filter.service"
systemctl --user daemon-reload
systemctl --user enable promo-filter
systemctl --user restart promo-filter
loginctl enable-linger "$USER"
echo "Instalado. Logs: journalctl --user -u promo-filter -f"
