#!/bin/sh
# Install Splitty for the current user: a `splitty` command and an app launcher.
set -e
here=$(dirname "$(readlink -f "$0")")

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -sf "$here/bin/splitty" "$HOME/.local/bin/splitty"
ln -sf "$here/data/io.github.zyrusalvez.Splitty.desktop" \
    "$HOME/.local/share/applications/io.github.zyrusalvez.Splitty.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Installed. Open Splitty from Activities, or run: splitty"
