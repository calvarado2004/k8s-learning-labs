#!/usr/bin/env bash
# Install and configure a real XFCE desktop inside the lab VM.
# The desktop is exposed through TigerVNC + noVNC on localhost.
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive

say() { printf '\n\033[1;34m[xfce]\033[0m %s\n' "$*"; }
[ "$(id -u)" = 0 ] || { echo 'run as root' >&2; exit 1; }

say "Base XFCE packages"
if ! command -v xfce4-session >/dev/null 2>&1 || ! command -v Xvnc >/dev/null 2>&1 || ! command -v websockify >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal xfce4-whiskermenu-plugin xfce4-notifyd \
    mousepad tigervnc-standalone-server novnc websockify \
    greybird-gtk-theme elementary-xfce-icon-theme dbus-x11 xdg-utils
fi

say "XFCE session files and desktop icons"
install -d -m 755 -o candidate -g candidate /home/candidate/.vnc /home/candidate/Desktop
install -m 755 -o candidate -g candidate /lab/setup/xfce/xstartup /home/candidate/.vnc/xstartup
cat > /home/candidate/.vnc/tigervnc.conf <<'CONF'
$SecurityTypes = "None";
$localhost = "yes";
$geometry = "1440x900";
$depth = "24";
$desktopName = "K8s Learning Labs";
CONF
chown candidate:candidate /home/candidate/.vnc/tigervnc.conf
for f in notes.desktop terminal.desktop guide.desktop; do
  install -m 755 -o candidate -g candidate "/lab/setup/xfce/$f" "/home/candidate/Desktop/$f"
done
rm -f /home/candidate/Desktop/home.desktop /home/candidate/Desktop/files.desktop
for f in Lab-Notes.md Lab-Guide.md; do
  if [ ! -f "/home/candidate/$f" ]; then
    install -m 644 -o candidate -g candidate "/lab/setup/xfce/$f" "/home/candidate/$f"
  fi
done

say "XFCE wallpaper"
install -d -m 755 /usr/share/backgrounds/k8s-learning-labs
install -m 644 /lab/setup/xfce/lab-wallpaper.png /usr/share/backgrounds/k8s-learning-labs/xfce-wallpaper.png
install -m 644 /lab/setup/xfce/novnc-package.json /usr/share/novnc/package.json

say "TigerVNC and noVNC services"
install -m 644 /lab/setup/xfce/xfce-novnc.service /etc/systemd/system/k8s-learning-labs-novnc.service
grep -q '^:1=candidate' /etc/tigervnc/vncserver.users || printf '\n:1=candidate\n' >> /etc/tigervnc/vncserver.users
systemctl daemon-reload
systemctl enable tigervncserver@:1.service k8s-learning-labs-novnc.service >/dev/null
systemctl restart tigervncserver@:1.service

uid=$(id -u candidate)
run_x() {
  runuser -u candidate -- env HOME=/home/candidate DISPLAY=:1 \
    XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"
}
for _ in $(seq 1 60); do
  if pgrep -x xfce4-session >/dev/null 2>&1 && runuser -u candidate -- env \
    XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
    xfconf-query -c xfce4-desktop -l >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

# Apply Greybird/elementary-xfce and the wallpaper to every XFCE workspace.
run_x xfconf-query -c xsettings -p /Net/ThemeName -s Greybird >/dev/null 2>&1 || true
run_x xfconf-query -c xsettings -p /Net/IconThemeName -s elementary-xfce >/dev/null 2>&1 || true
while IFS= read -r path; do
  run_x xfconf-query -c xfce4-desktop -p "$path" -s /usr/share/backgrounds/k8s-learning-labs/xfce-wallpaper.png >/dev/null 2>&1 || true
  run_x xfconf-query -c xfce4-desktop -p "${path%/last-image}/image-style" -s 5 >/dev/null 2>&1 || true
  run_x xfconf-query -c xfce4-desktop -p "${path%/last-image}/color-style" -s 0 >/dev/null 2>&1 || true
done < <(run_x xfconf-query -c xfce4-desktop -l 2>/dev/null | grep '/last-image$' || true)
# On some KVM guests xfdesktop --reload hangs waiting on the session bus.
# It is only a convenience reload; bound it so provisioning cannot stall.
run_x timeout 15 xfdesktop --reload >/dev/null 2>&1 || true

# If the reload attempt failed (or the daemon died), make sure desktop icons
# and the wallpaper come back before we finish.
if ! pgrep -x xfdesktop >/dev/null 2>&1; then
  nohup runuser -u candidate -- env HOME=/home/candidate DISPLAY=:1 \
    XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
    xfdesktop >/tmp/xfdesktop.log 2>&1 &
  sleep 1
fi

# Do not blank or suspend the remote desktop.
run_x xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/dpms-enabled -n -t bool -s false >/dev/null 2>&1 || true
run_x xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/inactivity-on-ac -n -t int -s 0 >/dev/null 2>&1 || true

systemctl restart k8s-learning-labs-novnc.service
sleep 1
systemctl is-active --quiet tigervncserver@:1.service
systemctl is-active --quiet k8s-learning-labs-novnc.service
say "XFCE desktop ready on localhost:5901 (noVNC 127.0.0.1:6080)"
