# Splitty

A terminal for GNOME where new tabs are **split panes** in one window, animated like Hyprland.

- Ctrl+T splits the focused pane instead of opening a tab: side by side when the pane is wide, top and bottom when it's tall. Keep going and the panes spiral inwards (Hyprland's "dwindle" layout).
- Panes **glide and stretch** into their new places. New panes grow in, closed ones shrink away, all on Hyprland's default animation curve.
- There's only ever one Splitty window: opening Splitty again (from the dock, your terminal shortcut, or "Open in Terminal") splits it instead of opening another window.
- Closing a pane hands its space to its neighbour. Closing the last one closes the window.
- A new pane opens in the same folder as the one you split.
- Splitting stops with a short message when a pane would get too small, so panes never spill out of the window.
- Uses your system monospace font and follows light/dark mode.

## Requirements

- GNOME with GTK 4 and libadwaita (Ubuntu 24.04 or newer).
- Python 3 with PyGObject, and VTE for GTK 4:

  ```sh
  sudo apt install python3-gi gir1.2-adw-1 gir1.2-vte-3.91
  ```

## Install

```sh
git clone https://github.com/ZyrusAlvez/splitty.git ~/splitty
~/splitty/install.sh
```

Then open **Splitty** from Activities, or run `splitty` in a terminal. To update later, run `git -C ~/splitty pull`.

## Make it your default terminal

So that your "open terminal" shortcut (Super+T on Ubuntu), "Open in Terminal" in Files, and apps that run in a terminal all use Splitty:

```sh
echo io.github.zyrusalvez.Splitty.desktop > ~/.config/xdg-terminals.list
```

To go back to the system default, delete that file. Splitty accepts `-e COMMAND` and `--working-directory=DIR`, as these launchers expect.

## Shortcuts

| Keys | What it does |
| --- | --- |
| Ctrl+T (or Ctrl+Shift+T) | Split the focused pane |
| Ctrl+W (or Ctrl+Shift+W) | Close the focused pane |
| Alt+arrow keys | Focus the pane on that side |
| Ctrl+Shift+C / Ctrl+Shift+V | Copy / paste |
| Ctrl+plus / Ctrl+minus / Ctrl+0 | Bigger / smaller / normal text |

Drag the gap between two panes to resize them. Click a pane to focus it.

## Customising

The numbers live at the top of the files:

| What | Where | Default |
| --- | --- | --- |
| Gap between panes | `GAP` in `splitty/tiles.py` | `6` px |
| Smallest pane a split may make | `MIN_WIDTH`, `MIN_HEIGHT` in `splitty/tiles.py` | `240` × `120` px |
| Animation length | `DURATION` in `splitty/tiles.py` | `0.45` s |
| Animation curve | `HYPRLAND` in `splitty/motion.py` | `cubic_bezier(0.05, 0.9, 0.1, 1.05)` |
| Colours | `PALETTE`, `DARK`, `LIGHT` in `splitty/pane.py` | GNOME's terminal palette |
| Pane look | `splitty/style.css` | rounded, brighter grey border on focus |

Restart Splitty after changing them.

## Good to know

- Splitty takes Ctrl+T and Ctrl+W for itself, so inside it bash's own Ctrl+W (delete the previous word) and Ctrl+T (swap two letters) don't reach the shell. Alt+Backspace still deletes the previous word.
- Animations follow GNOME's **Settings → Accessibility → Reduce Animation**. With it on, panes jump straight to their places.
- While a pane animates, its text is drawn stretched for a moment, the same way Hyprland animates windows. The shell itself is resized only once, at the start.

## Development

Run it straight from the source folder:

```sh
bin/splitty
```

The layout and easing logic (`splitty/tree.py`, `splitty/motion.py`) has no GTK imports, so the tests run on their own:

```sh
python3 -m unittest
```

## License

MIT. See [LICENSE](LICENSE).
