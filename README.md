# Tiling Terminal

A terminal for GNOME that tiles itself. Instead of opening tabs, **Ctrl+T splits the window into panes**, and the panes slide into place with smooth, Hyprland-style animations.

- **Ctrl+T splits the focused pane.** A wide pane splits side by side, a tall one splits top and bottom. If you keep splitting, the panes spiral inwards (Hyprland's "dwindle" layout).
- **Panes animate.** They glide and stretch into their new places. New panes grow in and closed ones shrink away.
- **There is one window.** If you launch the terminal again (from the dock, your terminal shortcut or "Open in Terminal"), it splits the window you already have instead of opening a second one.
- **Closing a pane** gives its space to the pane next to it. Closing the last pane closes the window.
- **New panes open in the same folder** as the pane you split.
- **Panes never get too small.** When there isn't room for another pane, a short message says so and nothing splits.
- **A new window opens with a banner:** a 3D ASCII logo, slowly turning, beside a hardware summary (CPU and SSD temperatures, CPU load, RAM, swap, disk space, battery and uptime, colour-coded green, yellow or red). It is laid out for the pane's size and redrawn when the pane is resized, so it never wraps into a mess. The logo keeps turning while you work, until your output scrolls it out of sight. It waits while a full-screen program such as vim or htop is open, and never draws over anything else.
- It uses your system's monospace font and follows GNOME's light and dark mode.

## Requirements

- Linux with GNOME, GTK 4 and libadwaita. Ubuntu 24.04 or newer, Fedora 40 or newer, or another recent GNOME desktop.
- Python 3 with PyGObject and VTE for GTK 4.

Install the dependencies for your distribution:

```sh
# Ubuntu / Debian
sudo apt install git python3-gi gir1.2-adw-1 gir1.2-vte-3.91

# Fedora
sudo dnf install git python3-gobject libadwaita vte291-gtk4

# Arch
sudo pacman -S git python-gobject libadwaita vte4
```

## Install

1. Download the source code. The terminal runs from this folder, so keep it where it is:

   ```sh
   git clone https://github.com/ZyrusAlvez/Splitty-Tiling-Terminal.git ~/tiling-terminal
   ```

2. Run the installer:

   ```sh
   ~/tiling-terminal/install.sh
   ```

   This doesn't need `sudo` and installs only for your user. It adds:
   - a `tiling-terminal` command in `~/.local/bin`
   - a **Tiling Terminal** entry in Activities and the app grid

3. Open **Tiling Terminal** from Activities, or run `tiling-terminal` in any terminal.

If you get `tiling-terminal: command not found`, `~/.local/bin` isn't on your `PATH` yet. Log out and back in (Ubuntu adds it automatically once the folder exists), or add this line to `~/.bashrc`:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

### Update

```sh
git -C ~/tiling-terminal pull
```

Then run `~/tiling-terminal/install.sh` again to refresh the app launcher, and close and reopen the terminal.

### Uninstall

```sh
rm ~/.local/bin/tiling-terminal
rm ~/.local/share/applications/io.github.zyrusalvez.TilingTerminal.desktop
rm -f ~/.config/xdg-terminals.list   # only if you made it your default terminal
rm -rf ~/tiling-terminal
```

## Make it your default terminal

You can make your terminal shortcut (Super+T on Ubuntu), **Open in Terminal** in Files, and apps that need a terminal all open Tiling Terminal:

```sh
echo io.github.zyrusalvez.TilingTerminal.desktop > ~/.config/xdg-terminals.list
```

To switch back to your system's default terminal, delete that file:

```sh
rm ~/.config/xdg-terminals.list
```

These launchers pass `-e COMMAND` and `--working-directory=DIR`, and Tiling Terminal accepts both, so you can use them yourself too:

```sh
tiling-terminal --working-directory="$HOME/Projects" -e htop
```

## Keyboard shortcuts

| Keys | What it does |
| --- | --- |
| Ctrl+T (or Ctrl+Shift+T) | Split the focused pane |
| Ctrl+W (or Ctrl+Shift+W) | Close the focused pane |
| Super+Tab / Super+Shift+Tab | Move focus to the next / previous pane |
| Alt+arrow keys | Move focus to the pane on that side |
| Super+drag a pane | Swap it with the pane you drop it on, position and size |
| Ctrl+Shift+C / Ctrl+Shift+V | Copy / paste |
| Ctrl+plus / Ctrl+minus / Ctrl+0 | Make text bigger / smaller / normal size |

With the mouse, click a pane to focus it, or drag the gap between two panes to resize them. To rearrange panes, hold Super and drag one onto another; let go anywhere else and it slides back.

## Configuration

There's no settings window yet. Settings are plain values near the top of the source files in `~/tiling-terminal/tiling_terminal/`. Edit one with any text editor, then close and reopen the terminal.

| Setting | Where to change it | Default |
| --- | --- | --- |
| Gap between panes | `GAP` in `tiles.py` | `6` px |
| Smallest pane a split can make | `MIN_WIDTH`, `MIN_HEIGHT` in `tiles.py` | `240` × `120` px |
| Animation length | `DURATION` in `tiles.py` | `0.45` seconds |
| Animation curve | `HYPRLAND` in `motion.py` | `cubic_bezier(0.05, 0.9, 0.1, 1.05)` |
| Text colours | `PALETTE`, `DARK`, `LIGHT` in `pane.py` | GNOME Terminal's palette |
| Banner when a window opens | `SHOW_LOGO = False` in `pane.py` turns it off | on |
| Hardware summary beside the logo | `SHOW_HARDWARE` in `pane.py` | on |
| How fast the logo turns | `TURN_SECONDS` in `pane.py` | once every `8` seconds |
| The logo itself | see [Changing the logo](#changing-the-logo) | a solid, bevelled Z |
| Pane borders and corners | `style.css` | rounded corners, a brighter grey border on the focused pane |

For example, to make the gap between panes wider, open `~/tiling-terminal/tiling_terminal/tiles.py` and change `GAP = 6` to `GAP = 12`.

To turn animations off, turn on **Settings → Accessibility → Reduce Animation** in GNOME. Panes then jump straight to their new places.

### Changing the logo

The logo comes in several sizes, one text file per width in `tiling_terminal/logo/`, and each pane shows the largest that fits. Each file holds one full turn, frame after frame, separated by form feeds. To make a new set from any SVG (a single letter or a simple shape works best):

```sh
cd ~/tiling-terminal
tools/make_logo.py path/to/logo.svg
```

The tool extrudes the shape into a solid and renders it turning, shaded with ASCII characters. `--depth` sets how thick the solid is, and `--frames` how many frames make up a turn (more is smoother). If the logo looks squashed or stretched in your font, adjust `--aspect` (a character's width over its height, `0.44` by default). Run `tools/make_logo.py --help` for every option.

You can also put plain text in that folder by hand, one file per size: a file without form feeds is a logo that stays still.

`git pull` won't overwrite your changes unless the same line also changed upstream. To see what you've changed, run `git -C ~/tiling-terminal diff`.

## Good to know

- Tiling Terminal uses Ctrl+T and Ctrl+W itself, so bash's Ctrl+W (delete the previous word) and Ctrl+T (swap two letters) don't reach the shell. To delete the previous word, press Alt+Backspace.
- GNOME uses Super+Tab to switch apps, so it never reaches Tiling Terminal until you free it. This removes only the Super+Tab bindings and leaves Alt+Tab as it is:

  ```sh
  python3 -c '
  from gi.repository import Gio
  s = Gio.Settings.new("org.gnome.desktop.wm.keybindings")
  for key in ("switch-applications", "switch-applications-backward"):
      s.set_strv(key, [b for b in s.get_strv(key) if not ("<Super>" in b and b.endswith(">Tab"))])
  Gio.Settings.sync()
  '
  ```

  It takes effect straight away. To undo it, run `gsettings reset org.gnome.desktop.wm.keybindings switch-applications`, and the same for `switch-applications-backward`.
- GNOME also uses Super+drag, to move whole windows, so dragging a pane with Super moves the window instead until you free it:

  ```sh
  gsettings set org.gnome.desktop.wm.preferences mouse-button-modifier ''
  ```

  You can still move windows by dragging their title bar. To undo it, run `gsettings reset org.gnome.desktop.wm.preferences mouse-button-modifier`.
- While a pane animates, its text is stretched for a moment, the same way Hyprland animates windows. The shell inside is resized only once, at the start of the animation.

## Development

To run it straight from the source folder without installing:

```sh
bin/tiling-terminal
```

The layout and animation code (`tiling_terminal/tree.py`, `tiling_terminal/motion.py`) doesn't import GTK, so the tests run without a display:

```sh
python3 -m unittest
```

## License

MIT. See [LICENSE](LICENSE).
