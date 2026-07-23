# Rune Theme Builder

Theme Builder is a keyboard-driven Rune extension for designing the 16 colors
in Rune's ANSI palette. It opens as a centered floating window and uses Rich
for its live code preview, color table, RGB controls, swatches, and generated
configuration preview.

![Rune Theme Builder](assets/theme-builder.png)

## Features

- Live sample file on the left, rendered with the palette you are editing.
- All 8 regular and 8 bright ANSI slots on the right.
- Direct RGB-channel adjustment and six-digit hex entry.
- Mouse selection for palette rows and RGB controls.
- Automatic foreground contrast for readable color swatches.
- Generated Rune YAML preview containing exactly the 16 ANSI overrides.
- Reset one color or the complete palette to Rune's defaults.

## Install

Once this repository is available from a public Git host, install it from
Rune's command prompt:

```text
pkg install github.com/unstablebuild/rune-extension-themebuilder
```

For local development, start the checked-out entrypoint directly:

```text
extensions start themebuilder /absolute/path/to/rune-extension-themebuilder/main.py
```

After editing the source, reload it with:

```text
extensions restart themebuilder
```

## Use

Open the builder from Rune's command prompt:

```text
themebuilder
```

| Key | Action |
| --- | --- |
| `Up` / `Down`, `j` / `k` | Select an ANSI color |
| `Tab` | Select the red, green, or blue channel |
| `Left` / `Right`, `h` / `l` | Adjust the channel by 1 |
| `[` / `]`, `-` / `+`, `Page Down` / `Page Up` | Adjust by 16 |
| `Enter` or `#` | Enter a six-digit hex color |
| `r` / `R` | Reset the selected color / all colors |
| `y` | Toggle between the sample file and generated YAML |
| `Ctrl-C` | Copy the generated YAML to the system clipboard |
| `q` or `Esc` | Close the builder |

You can also click a palette row to select it, use the mouse wheel to move
through colors, click an RGB row to select that channel, or click its progress
bar to set the value directly. Rich renders the interface; the Rune handler
provides coordinate-aware mouse hit testing around the Rich layout.

While entering a hex color, `Backspace` removes a digit and `Esc` cancels the
edit without closing the window.

Clipboard copy uses `pbcopy` on macOS, `clip.exe` on Windows, or the first
available Linux command from `wl-copy`, `xclip`, and `xsel`.

The YAML view can be copied into your Rune configuration under `gui`. Rename
`mytheme` if desired, then activate it with:

```text
guitheme mytheme
```

## Development

The extension requires Python 3.11 or newer. Rune runs it with `uv`, which
installs `rune-sdk[rich]` from `pyproject.toml`.

Run the checks with:

```sh
uv run ruff check .
uv run mypy
uv run pytest
```

`pytest` also runs `spec.star` end-to-end when `xsandbox` is available. Set
`XSANDBOX=/absolute/path/to/xsandbox` to test a specific WIP build. You can run
the spec directly with:

```sh
xsandbox --spec spec.star -- "$(pwd)/.venv/bin/python" "$(pwd)/main.py"
```

## License

Apache-2.0