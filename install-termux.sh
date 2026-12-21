#!/data/data/com.termux/files/usr/bin/bash
# Install the filter on Android (Termux) as a runit service started at boot by Termux:Boot.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
service_dir="$PREFIX/var/service/promo-filter"
boot_dir="$HOME/.termux/boot"

cd "$project_dir"
[[ -f .env ]] || { echo "Falta o .env nesta pasta." >&2; exit 1; }

apt_opts=(-y -o Dpkg::Options::=--force-confnew)  # never stop on config prompts
pkg update "${apt_opts[@]}"
pkg install "${apt_opts[@]}" python termux-services termux-api
python -m venv .venv
.venv/bin/pip install --disable-pip-version-check -q -r requirements.txt
chmod 600 .env
find "$project_dir" -maxdepth 1 -name '*.session' -exec chmod 600 {} +

mkdir -p "$service_dir/log"
cat > "$service_dir/run" <<EOF
#!/data/data/com.termux/files/usr/bin/sh
cd "$project_dir"
export PYTHONPATH="$project_dir/src"
exec .venv/bin/python -m promo_filter 2>&1
EOF
# $1 is the exit code, or -1 after sv stop/restart. Exit code 2 means a fatal config or session
# problem: stay down instead of looping. Crashes wait 10 s before the restart.
cat > "$service_dir/finish" <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
case "$1" in
  -1) exit 0 ;;
  2) exec sv down promo-filter ;;
esac
sleep 10
EOF
ln -sf "$PREFIX/share/termux-services/svlogger" "$service_dir/log/run"
chmod +x "$service_dir/run" "$service_dir/finish"

mkdir -p "$boot_dir"
cat > "$boot_dir/start-promo-filter" <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
. "$PREFIX/etc/profile.d/start-services.sh"
EOF
chmod +x "$boot_dir/start-promo-filter"

termux-wake-lock
set +u
# shellcheck disable=SC1091
. "$PREFIX/etc/profile.d/start-services.sh"
set -u
sleep 3
sv up promo-filter || echo "Feche o Termux (Exit na notificação) e abra de novo para iniciar."
echo "Logs: tail -f \$PREFIX/var/log/sv/promo-filter/current"
