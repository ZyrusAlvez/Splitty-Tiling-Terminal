#!/bin/sh
# Install Tiling Terminal for the current user: a `tiling-terminal` command and an app launcher.
set -e
here=$(dirname "$(readlink -f "$0")")

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -sf "$here/bin/tiling-terminal" "$HOME/.local/bin/tiling-terminal"
ln -sf "$here/data/io.github.zyrusalvez.TilingTerminal.desktop" \
    "$HOME/.local/share/applications/io.github.zyrusalvez.TilingTerminal.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Installed. Open Tiling Terminal from Activities, or run: tiling-terminal"
