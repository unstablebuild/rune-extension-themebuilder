"""Rich-powered interactive ANSI theme editor for Rune."""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass

from rich import box
from rich.align import Align
from rich.console import Group, RenderableType
from rich.layout import Layout
from rich.padding import Padding
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.style import Style
from rich.table import Table
from rich.text import Text
from rune_sdk import term
from rune_sdk.adapt.rich import RichAdapter


@dataclass(frozen=True)
class ColorSpec:
    """One of Rune's 16 ANSI palette slots and its default value."""

    name: str
    family: str
    default: str


ANSI_COLORS: tuple[ColorSpec, ...] = (
    ColorSpec("black", "regular black", "#000000"),
    ColorSpec("maroon", "regular red", "#ff2400"),
    ColorSpec("green", "regular green", "#98be65"),
    ColorSpec("olive", "regular yellow", "#ecbe7b"),
    ColorSpec("navy", "regular blue", "#5f0000"),
    ColorSpec("purple", "regular magenta", "#e50000"),
    ColorSpec("teal", "regular cyan", "#46d9ff"),
    ColorSpec("silver", "regular white", "#666666"),
    ColorSpec("gray", "bright black", "#282c34"),
    ColorSpec("red", "bright red", "#990000"),
    ColorSpec("lime", "bright green", "#98be65"),
    ColorSpec("yellow", "bright yellow", "#ecbe7b"),
    ColorSpec("blue", "bright blue", "#ba0e2e"),
    ColorSpec("fuchsia", "bright magenta", "#ff6c6b"),
    ColorSpec("aqua", "bright cyan", "#46d9ff"),
    ColorSpec("white", "bright white", "#bbc2cf"),
)

_HEX_DIGITS = frozenset("0123456789abcdef")
_CHANNELS = ("R", "G", "B")


class ThemeBuilderHandler:
    """A floating, keyboard-driven Rune handler rendered entirely with Rich."""

    def __init__(
        self,
        on_dirty: Callable[[], None] | None = None,
        copy_to_clipboard: Callable[[str], None] | None = None,
        on_copied: Callable[[], None] | None = None,
    ) -> None:
        self.colors = {spec.name: spec.default for spec in ANSI_COLORS}
        self.selected = 0
        self.channel = 0
        self.show_yaml = False
        self.hex_buffer: str | None = None
        self.message = "Select a color, then tune it with the keyboard."
        self._closed = False
        self._width, self._height = self.dimensions()
        self._copy_to_clipboard = copy_to_clipboard or copy_to_system_clipboard
        self._on_copied = on_copied
        self._adapter = RichAdapter(self._build_view(), on_dirty=on_dirty)

    @property
    def selected_spec(self) -> ColorSpec:
        """Return the currently selected ANSI slot."""
        return ANSI_COLORS[self.selected]

    def dimensions(self) -> tuple[int, int]:
        """Return a roomy, but terminal-friendly, preferred window size."""
        return (108, 34)

    def resize(self, width: int, height: int) -> None:
        """Resize the Rich rendering surface."""
        self._width, self._height = width, height
        self._adapter.resize(width, height)

    def draw(self, writer: term.Writer) -> None:
        """Draw the current Rich view into Rune's terminal writer."""
        self._adapter.draw(writer)

    def cursor(self) -> tuple[term.Coordinates, term.CursorStyle, bool]:
        """Hide the host cursor; the selected row is the visual cursor."""
        return (term.Coordinates(), term.CursorStyle.DEFAULT, False)

    def selection(self) -> tuple[str, bool]:
        """The builder has no host text selection."""
        return ("", False)

    def close(self) -> None:
        """Release the handler. This operation is intentionally idempotent."""
        self._closed = True

    def handle(self, event: term.Event) -> tuple[bool, bool]:
        """Handle navigation, RGB adjustment, direct hex input, and reset keys."""
        if event.type is term.EventType.MOUSE:
            return self._handle_mouse(event)
        if event.type is not term.EventType.KEY:
            return (False, False)

        if event.mod is term.Mod.CTRL and event.ch.lower() == "c":
            self._copy_yaml()
            self._refresh()
            return (False, True)

        if self.hex_buffer is not None:
            return self._handle_hex_input(event)

        if event.key is term.Key.ESC or event.ch == "q":
            return (True, True)

        changed = True
        if event.key is term.Key.ARROW_UP or event.ch == "k":
            self.selected = (self.selected - 1) % len(ANSI_COLORS)
            self.message = f"Selected {self.selected_spec.name}."
        elif event.key is term.Key.ARROW_DOWN or event.ch == "j":
            self.selected = (self.selected + 1) % len(ANSI_COLORS)
            self.message = f"Selected {self.selected_spec.name}."
        elif event.key is term.Key.TAB:
            self.channel = (self.channel + 1) % len(_CHANNELS)
            self.message = f"Editing the {_CHANNELS[self.channel]} channel."
        elif event.key is term.Key.ARROW_LEFT or event.ch == "h":
            self._adjust_channel(-1)
        elif event.key is term.Key.ARROW_RIGHT or event.ch == "l":
            self._adjust_channel(1)
        elif event.key is term.Key.PGDN or event.ch in ("[", "-"):
            self._adjust_channel(-16)
        elif event.key is term.Key.PGUP or event.ch in ("]", "+", "="):
            self._adjust_channel(16)
        elif event.key is term.Key.ENTER or event.ch == "#":
            self.hex_buffer = ""
            self.message = "Type six hex digits, then press Enter to apply."
        elif event.ch == "r":
            self._reset_selected()
        elif event.ch == "R":
            self.colors = {spec.name: spec.default for spec in ANSI_COLORS}
            self.message = "Reset the complete ANSI palette."
        elif event.ch == "y":
            self.show_yaml = not self.show_yaml
            self.message = (
                "Showing theme YAML." if self.show_yaml else "Showing sample.py."
            )
        else:
            changed = False

        if changed:
            self._refresh()
        return (False, changed)

    def theme_yaml(self, theme_name: str = "mytheme") -> str:
        """Return a Rune configuration fragment for the edited ANSI palette."""
        lines = [
            "gui:",
            f"  default_theme: {theme_name}",
            "  themes:",
            f"    {theme_name}:",
        ]
        lines.extend(
            f'      {spec.name}: "{self.colors[spec.name]}"' for spec in ANSI_COLORS
        )
        return "\n".join(lines)

    def _handle_hex_input(self, event: term.Event) -> tuple[bool, bool]:
        buffer = self.hex_buffer
        if buffer is None:
            return (False, False)

        if event.key is term.Key.ESC:
            self.hex_buffer = None
            self.message = "Hex edit cancelled."
        elif event.key is term.Key.BACKSPACE:
            self.hex_buffer = buffer[:-1]
        elif event.key is term.Key.ENTER:
            if len(buffer) != 6:
                self.message = "A color needs exactly six hex digits."
            else:
                name = self.selected_spec.name
                self.colors[name] = f"#{buffer}"
                self.hex_buffer = None
                self.message = f"Set {name} to {self.colors[name]}."
        elif event.ch.lower() in _HEX_DIGITS and len(buffer) < 6:
            self.hex_buffer = buffer + event.ch.lower()
        else:
            return (False, False)

        self._refresh()
        return (False, True)

    def _handle_mouse(self, event: term.Event) -> tuple[bool, bool]:
        if event.key is term.Key.MOUSE_WHEEL_UP:
            self.selected = (self.selected - 1) % len(ANSI_COLORS)
            self.message = f"Selected {self.selected_spec.name}."
            self._refresh()
            return (False, True)
        if event.key is term.Key.MOUSE_WHEEL_DOWN:
            self.selected = (self.selected + 1) % len(ANSI_COLORS)
            self.message = f"Selected {self.selected_spec.name}."
            self._refresh()
            return (False, True)
        if event.key is not term.Key.MOUSE_LEFT:
            return (False, False)

        controls_x, controls_width, body_y, body_height = self._controls_geometry()
        palette_row = event.mouse_y - (body_y + 1)
        in_controls = controls_x <= event.mouse_x < controls_x + controls_width
        if in_controls and 0 <= palette_row < len(ANSI_COLORS):
            self.selected = palette_row
            self.message = f"Selected {self.selected_spec.name}."
            self._refresh()
            return (False, True)

        editor_y = body_y + body_height - 8
        channel = event.mouse_y - (editor_y + 2)
        if not in_controls or not 0 <= channel < len(_CHANNELS):
            return (False, False)

        self.channel = channel
        progress_x = controls_x + 11
        if progress_x <= event.mouse_x < progress_x + 18:
            position = event.mouse_x - progress_x
            amount = round(position * 255 / 17)
            self._set_channel(amount)
        else:
            self.message = f"Editing the {_CHANNELS[self.channel]} channel."
        self._refresh()
        return (False, True)

    def _adjust_channel(self, amount: int) -> None:
        name = self.selected_spec.name
        channels = list(_hex_to_rgb(self.colors[name]))
        channels[self.channel] = max(0, min(255, channels[self.channel] + amount))
        self._store_channels(name, channels)

    def _set_channel(self, amount: int) -> None:
        name = self.selected_spec.name
        channels = list(_hex_to_rgb(self.colors[name]))
        channels[self.channel] = amount
        self._store_channels(name, channels)

    def _store_channels(self, name: str, channels: list[int]) -> None:
        self.colors[name] = _rgb_to_hex(*channels)
        self.message = (
            f"Set {name} {_CHANNELS[self.channel]} to {channels[self.channel]}."
        )

    def _copy_yaml(self) -> None:
        try:
            self._copy_to_clipboard(self.theme_yaml())
        except (ClipboardError, OSError, subprocess.SubprocessError) as error:
            self.message = f"Could not copy theme YAML: {error}"
            return
        self.show_yaml = True
        if self._on_copied is not None:
            self._on_copied()

    def _reset_selected(self) -> None:
        spec = self.selected_spec
        self.colors[spec.name] = spec.default
        self.message = f"Reset {spec.name} to {spec.default}."

    def _controls_geometry(self) -> tuple[int, int, int, int]:
        inner_width = max(0, self._width - 2)
        extra_width = max(0, inner_width - 48 - 38)
        preview_width = 48 + extra_width * 3 // 5
        controls_x = 1 + preview_width
        controls_width = inner_width - preview_width

        inner_height = max(0, self._height - 2)
        body_y = 1 + 3
        body_height = max(0, inner_height - 3 - 3)
        return controls_x, controls_width, body_y, body_height

    def _refresh(self) -> None:
        self._adapter.set_renderable(self._build_view())

    def _build_view(self) -> RenderableType:
        background = self.colors["black"]
        foreground = self.colors["white"]
        accent = self.colors["blue"]

        root = Layout(name="root")
        root.split_column(
            Layout(self._header(), name="header", size=3),
            Layout(name="body", ratio=1),
            Layout(self._footer(), name="footer", size=3),
        )
        root["body"].split_row(
            Layout(self._preview(), name="preview", ratio=3, minimum_size=48),
            Layout(name="controls", ratio=2, minimum_size=38),
        )
        root["controls"].split_column(
            Layout(self._palette_panel(), name="palette", ratio=1, minimum_size=18),
            Layout(self._color_editor(), name="editor", size=8),
        )

        return Panel(
            root,
            box=box.ROUNDED,
            border_style=accent,
            style=Style(color=foreground, bgcolor=background),
            padding=0,
        )

    def _header(self) -> RenderableType:
        title = Text()
        title.append(
            " ◈ THEME BUILDER ",
            style=f"bold {self.colors['black']} on {self.colors['aqua']}",
        )
        title.append(" 16 ANSI slots · live Rich preview ", style=self.colors["white"])
        return Panel(
            Align.center(title, vertical="middle"),
            border_style=self.colors["teal"],
            padding=(0, 1),
        )

    def _preview(self) -> RenderableType:
        if self.show_yaml:
            content: RenderableType = self._yaml_preview()
            title = " theme.yaml · generated config "
        else:
            content = self._sample_file()
            title = " sample.py · live preview "
        return Panel(
            Padding(content, (0, 1)),
            title=title,
            title_align="left",
            border_style=self.colors["blue"],
            style=Style(bgcolor=self.colors["black"]),
        )

    def _sample_file(self) -> RenderableType:
        code = Table.grid(padding=(0, 1))
        code.add_column(width=3, justify="right", style=self.colors["gray"])
        code.add_column(ratio=1)

        rows = (
            self._code_line(
                ("from ", "yellow"),
                ("rune_sdk.extension ", "white"),
                ("import ", "yellow"),
                ("Workspace", "white"),
            ),
            Text(),
            self._code_line(
                ("ANSI_COLORS", "white"), (" = ", "white"), ("16", "red")
            ),
            Text(),
            self._code_line(
                ("async def ", "yellow"),
                ("build_theme", "white"),
                ("(", "white"),
                ("workspace", "white"),
                (": ", "white"),
                ("Workspace", "white"),
                (") -> ", "white"),
                ("None", "white"),
                (":", "white"),
            ),
            self._code_line(
                ("    palette", "white"), (" = ", "white"), ("{", "white")
            ),
            self._code_line(
                ("        ", "white"),
                ('"error"', "fuchsia"),
                (": ", "white"),
                ('"red"', "fuchsia"),
                (",", "white"),
            ),
            self._code_line(
                ("        ", "white"),
                ('"success"', "fuchsia"),
                (": ", "white"),
                ('"lime"', "fuchsia"),
                (",", "white"),
            ),
            self._code_line(
                ("        ", "white"),
                ('"warning"', "fuchsia"),
                (": ", "white"),
                ('"yellow"', "fuchsia"),
                (",", "white"),
            ),
            self._code_line(("    }", "white")),
            self._code_line(
                ("    await ", "yellow"),
                ("workspace", "white"),
                (".apply", "white"),
                ("(", "white"),
                ("palette", "white"),
                (")", "white"),
            ),
            Text(),
            self._code_line(("# Every named color above follows your edits.", "blue")),
        )

        for number, line in enumerate(rows, start=1):
            code.add_row(str(number), line)

        diagnostics = Text()
        diagnostics.append("● ", style=self.colors["lime"])
        diagnostics.append("0 errors  ", style=self.colors["green"])
        diagnostics.append("● ", style=self.colors["yellow"])
        diagnostics.append("1 hint  ", style=self.colors["olive"])
        diagnostics.append("branch ", style=self.colors["gray"])
        diagnostics.append("theme/live-preview", style=self.colors["aqua"])
        return Group(code, Text(), diagnostics)

    def _code_line(self, *parts: tuple[str, str]) -> Text:
        line = Text()
        for value, color_name in parts:
            line.append(value, style=self.colors[color_name])
        return line

    def _yaml_preview(self) -> RenderableType:
        text = Text()
        for line in self.theme_yaml().splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                text.append(line, style=self.colors["gray"])
            elif ": \"#" in line:
                key, value = line.split(": ", 1)
                text.append(key, style=self.colors["aqua"])
                text.append(": ", style=self.colors["white"])
                text.append(value, style=self.colors["green"])
            else:
                text.append(line, style=self.colors["blue"])
            text.append("\n")
        return text

    def _palette_panel(self) -> RenderableType:
        table = Table.grid(expand=True, padding=(0, 1))
        table.add_column(width=2)
        table.add_column(width=10)
        table.add_column(ratio=1)
        table.add_column(width=9, justify="right")

        for index, spec in enumerate(ANSI_COLORS):
            value = self.colors[spec.name]
            selected = index == self.selected
            marker = Text(
                "▶" if selected else " ", style=f"bold {self.colors['yellow']}"
            )
            name = Text(spec.name, style=f"bold {value}" if selected else value)
            role = Text(spec.family, style=self.colors["gray"])
            swatch = Text(f" {value} ", style=f"bold {_contrast(value)} on {value}")
            if selected:
                name.stylize(f"on {self.colors['navy']}")
                role.stylize(f"on {self.colors['navy']}")
            table.add_row(marker, name, role, swatch)

        return Panel(
            table,
            title=" ANSI palette ",
            title_align="left",
            border_style=self.colors["purple"],
            padding=(0, 0),
        )

    def _color_editor(self) -> RenderableType:
        spec = self.selected_spec
        value = self.colors[spec.name]
        red, green, blue = _hex_to_rgb(value)

        header = Text()
        header.append(f" {spec.name} ", style=f"bold {_contrast(value)} on {value}")
        header.append(f"  {value}", style=f"bold {self.colors['white']}")
        if self.hex_buffer is not None:
            pending = self.hex_buffer + "_" * (6 - len(self.hex_buffer))
            header.append(f"   new: #{pending}", style=self.colors["yellow"])

        channels = Table.grid(expand=True, padding=(0, 1))
        channels.add_column(width=2)
        channels.add_column(width=4, justify="right")
        channels.add_column(ratio=1)
        for index, (label, amount, color) in enumerate(
            (
                ("R", red, self.colors["red"]),
                ("G", green, self.colors["lime"]),
                ("B", blue, self.colors["blue"]),
            )
        ):
            label_style = (
                f"bold {_contrast(color)} on {color}"
                if index == self.channel
                else color
            )
            channels.add_row(
                Text(label, style=label_style),
                str(amount),
                ProgressBar(
                    total=255,
                    completed=amount,
                    width=18,
                    complete_style=color,
                    finished_style=color,
                    style=self.colors["gray"],
                ),
            )

        return Panel(
            Group(header, channels),
            title=" selected color ",
            title_align="left",
            border_style=value,
            padding=(0, 1),
        )

    def _footer(self) -> RenderableType:
        help_text = Text()
        for key, description in (
            ("↑↓/jk", "select"),
            ("Tab", "channel"),
            ("←→", "±1"),
            ("[/]", "±16"),
            ("Enter", "hex"),
            ("r/R", "reset"),
            ("y", "YAML"),
            ("Ctrl-C", "copy"),
            ("q/Esc", "close"),
        ):
            help_text.append(
                f" {key} ",
                style=f"bold {self.colors['black']} on {self.colors['aqua']}",
            )
            help_text.append(f" {description} ", style=self.colors["silver"])
        return Panel(
            Align.center(help_text, vertical="middle"),
            subtitle=self.message,
            subtitle_align="left",
            border_style=self.colors["teal"],
            padding=(0, 0),
        )


class ClipboardError(RuntimeError):
    """Raised when no supported system clipboard command is available."""


def copy_to_system_clipboard(text: str) -> None:
    """Copy text using the platform clipboard command available on PATH."""
    command = _clipboard_command()
    subprocess.run(
        command,
        input=text,
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _clipboard_command() -> list[str]:
    if sys.platform == "darwin":
        return [_require_command("pbcopy")]
    if sys.platform.startswith("linux"):
        candidates = (
            ("wl-copy",),
            ("xclip", "-selection", "clipboard"),
            ("xsel", "--clipboard", "--input"),
        )
        for candidate in candidates:
            executable = shutil.which(candidate[0])
            if executable is not None:
                return [executable, *candidate[1:]]
        raise ClipboardError(
            "install wl-clipboard, xclip, or xsel to enable clipboard copy"
        )
    if sys.platform == "win32":
        return [_require_command("clip.exe")]
    raise ClipboardError(f"unsupported platform {sys.platform!r}")


def _require_command(name: str) -> str:
    executable = shutil.which(name)
    if executable is None:
        raise ClipboardError(f"clipboard command {name!r} was not found on PATH")
    return executable


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.removeprefix("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _rgb_to_hex(red: int, green: int, blue: int) -> str:
    return f"#{red:02x}{green:02x}{blue:02x}"


def _contrast(value: str) -> str:
    red, green, blue = _hex_to_rgb(value)
    luminance = (red * 299 + green * 587 + blue * 114) / 1000
    return "#000000" if luminance >= 145 else "#ffffff"
