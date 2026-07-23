"""Rune extension entrypoint for the interactive theme builder."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from rune_sdk.api import browser, text
from rune_sdk.extension import (
    FloatingPlacement,
    Metadata,
    Permission,
    Workspace,
    serve_handler,
    serve_workspace_extension,
)

from themebuilder import ThemeBuilderHandler

META = Metadata(
    developer_id="Unstable Build",
    developer_email="it@unstable.build",
    developer_key="064D4ABCFA6D9338",
    extension_id="themebuilder",
    extension_name="Theme Builder",
    extension_version="0.1.0",
    permissions=frozenset(
        {
            Permission.BROWSER_WINDOW_MANAGER,
            Permission.COMMANDS,
            Permission.INTERRUPT,
            Permission.NOTIFICATIONS,
        }
    ),
)

THEMEBUILDER_COMMAND = text.CommandManual(
    name="themebuilder",
    summary="Interactively build and preview a 16-color ANSI theme.",
)

_TASKS: set[asyncio.Task[None]] = set()


class ThemeBuilderCommand:
    """Open at most one theme builder window per workspace."""

    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace
        self._window_task: asyncio.Task[None] | None = None

    async def handle(self, _command: text.Command) -> None:
        """Start the floating UI without blocking command dispatch."""
        if self._window_task is not None and not self._window_task.done():
            return

        task = asyncio.create_task(self._serve())
        self._window_task = task
        _TASKS.add(task)
        task.add_done_callback(self._window_closed)

    def _window_closed(self, task: asyncio.Task[None]) -> None:
        if self._window_task is task:
            self._window_task = None
        _TASKS.discard(task)

        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            print(f"themebuilder: {error}", file=sys.stderr)

    async def _serve(self) -> None:
        interrupter = self._workspace.interrupter()
        notifications = self._workspace.notifications()
        redraws: set[asyncio.Task[None]] = set()
        notices: set[asyncio.Task[str]] = set()

        def request_redraw() -> None:
            task = asyncio.get_running_loop().create_task(interrupter.interrupt())
            redraws.add(task)
            task.add_done_callback(redraws.discard)

        def notify_copied() -> None:
            task = asyncio.get_running_loop().create_task(
                notifications.notify(
                    browser.NotificationLevel.SUCCESS,
                    "Copied to clipboard",
                )
            )
            notices.add(task)
            task.add_done_callback(notices.discard)

        handler = ThemeBuilderHandler(
            on_dirty=request_redraw,
            on_copied=notify_copied,
        )
        try:
            await serve_handler(
                self._workspace,
                handler,
                placement=FloatingPlacement(
                    browser.FloatingConfig(
                        alignment=browser.Alignment.CENTERED,
                        title="Theme Builder",
                    )
                ),
            )
        finally:
            if redraws:
                await asyncio.gather(*redraws, return_exceptions=True)
            if notices:
                await asyncio.gather(*notices, return_exceptions=True)


async def extend(workspace: Workspace, _config: dict[str, Any]) -> None:
    """Register the themebuilder command."""
    command = ThemeBuilderCommand(workspace)
    await workspace.register_command(THEMEBUILDER_COMMAND, command.handle)


if __name__ == "__main__":
    serve_workspace_extension(extend, META)
