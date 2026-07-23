"""Tests for the Rich theme builder handler."""

from __future__ import annotations

from rune_sdk import term
from rune_sdk.tui.testing import draw_handler

from themebuilder import ANSI_COLORS, ThemeBuilderHandler


def key(
    *,
    key: term.Key = term.Key.NULL,
    ch: str = "\x00",
    mod: term.Mod = term.Mod.NONE,
) -> term.Event:
    return term.Event(type=term.EventType.KEY, key=key, ch=ch, mod=mod)


def test_exposes_exactly_runes_16_ansi_slots() -> None:
    assert [spec.name for spec in ANSI_COLORS] == [
        "black",
        "maroon",
        "green",
        "olive",
        "navy",
        "purple",
        "teal",
        "silver",
        "gray",
        "red",
        "lime",
        "yellow",
        "blue",
        "fuchsia",
        "aqua",
        "white",
    ]


def test_defaults_match_runes_romero_theme() -> None:
    assert {spec.name: spec.default for spec in ANSI_COLORS} == {
        "black": "#000000",
        "maroon": "#ff2400",
        "green": "#98be65",
        "olive": "#ecbe7b",
        "navy": "#5f0000",
        "purple": "#e50000",
        "teal": "#46d9ff",
        "silver": "#666666",
        "gray": "#282c34",
        "red": "#990000",
        "lime": "#98be65",
        "yellow": "#ecbe7b",
        "blue": "#ba0e2e",
        "fuchsia": "#ff6c6b",
        "aqua": "#46d9ff",
        "white": "#bbc2cf",
    }


def test_navigation_and_rgb_adjustment_refresh_the_view() -> None:
    redraws = 0

    def on_dirty() -> None:
        nonlocal redraws
        redraws += 1

    handler = ThemeBuilderHandler(on_dirty=on_dirty)

    assert handler.handle(key(key=term.Key.ARROW_DOWN)) == (False, True)
    assert handler.selected_spec.name == "maroon"

    assert handler.handle(key(key=term.Key.TAB)) == (False, True)
    assert handler.channel == 1

    before = handler.colors["maroon"]
    assert handler.handle(key(key=term.Key.ARROW_RIGHT)) == (False, True)
    assert before == "#ff2400"
    assert handler.colors["maroon"] == "#ff2500"
    assert redraws == 3


def test_direct_hex_input_applies_only_six_digit_colors() -> None:
    handler = ThemeBuilderHandler()

    handler.handle(key(key=term.Key.ENTER))
    for digit in "123abc":
        handler.handle(key(ch=digit))
    handler.handle(key(key=term.Key.ENTER))

    assert handler.colors["black"] == "#123abc"
    assert handler.hex_buffer is None


def test_escape_cancels_hex_input_before_closing_window() -> None:
    handler = ThemeBuilderHandler()

    handler.handle(key(key=term.Key.ENTER))
    assert handler.handle(key(key=term.Key.ESC)) == (False, True)
    assert handler.hex_buffer is None
    assert handler.handle(key(key=term.Key.ESC)) == (True, True)


def test_yaml_contains_only_the_16_editable_palette_slots() -> None:
    handler = ThemeBuilderHandler()
    yaml = handler.theme_yaml("ocean")

    assert "default_theme: ocean" in yaml
    assert '      black: "#000000"' in yaml
    assert '      white: "#bbc2cf"' in yaml
    assert "foreground:" not in yaml
    assert "background:" not in yaml
    assert "cursor:" not in yaml
    assert sum(f"      {spec.name}:" in yaml for spec in ANSI_COLORS) == 16


def test_ctrl_c_copies_yaml_and_opens_yaml_preview() -> None:
    copied: list[str] = []
    notifications = 0

    def on_copied() -> None:
        nonlocal notifications
        notifications += 1

    handler = ThemeBuilderHandler(
        copy_to_clipboard=copied.append,
        on_copied=on_copied,
    )

    result = handler.handle(key(ch="c", mod=term.Mod.CTRL))

    assert result == (False, True)
    assert copied == [handler.theme_yaml()]
    assert handler.show_yaml is True
    assert notifications == 1


def test_mouse_click_selects_palette_row() -> None:
    handler = ThemeBuilderHandler()
    controls_x, _, body_y, _ = handler._controls_geometry()

    result = handler.handle(
        term.Event(
            type=term.EventType.MOUSE,
            key=term.Key.MOUSE_LEFT,
            mouse_x=controls_x + 2,
            mouse_y=body_y + 1 + 9,
        )
    )

    assert result == (False, True)
    assert handler.selected_spec.name == "red"


def test_mouse_wheel_moves_palette_selection() -> None:
    handler = ThemeBuilderHandler()

    assert handler.handle(
        term.Event(type=term.EventType.MOUSE, key=term.Key.MOUSE_WHEEL_DOWN)
    ) == (False, True)
    assert handler.selected_spec.name == "maroon"
    assert handler.handle(
        term.Event(type=term.EventType.MOUSE, key=term.Key.MOUSE_WHEEL_UP)
    ) == (False, True)
    assert handler.selected_spec.name == "black"


def test_mouse_click_selects_channel_and_sets_progress_value() -> None:
    handler = ThemeBuilderHandler()
    controls_x, _, body_y, body_height = handler._controls_geometry()
    editor_y = body_y + body_height - 8

    result = handler.handle(
        term.Event(
            type=term.EventType.MOUSE,
            key=term.Key.MOUSE_LEFT,
            mouse_x=controls_x + 11 + 17,
            mouse_y=editor_y + 2 + 2,
        )
    )

    assert result == (False, True)
    assert handler.channel == 2
    assert handler.colors["black"] == "#0000ff"


def test_rich_view_renders_sample_and_complete_palette() -> None:
    handler = ThemeBuilderHandler()
    width, height = handler.dimensions()
    handler.resize(width, height)

    rendered = draw_handler(handler, width, height)

    assert "sample.py" in rendered
    assert "ANSI palette" in rendered
    for spec in ANSI_COLORS:
        assert spec.name in rendered
    assert "live Rich preview" in rendered


def test_close_is_idempotent() -> None:
    handler = ThemeBuilderHandler()

    handler.close()
    handler.close()
