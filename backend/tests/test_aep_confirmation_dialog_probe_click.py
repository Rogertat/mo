"""The confirmation-dialog probe must answer through a BUTTON, never the container.

Live 0-calls (2026-07-13, aep_modal_tracking closure): a role=alertdialog whose only button
said "Dismiss" fell through the Confirm/OK/Yes and Cancel/No heuristics, so the probe clicked
the dialog DIV — which no `… button` click-rule selector can match — three runs straight.
_dialog_interact_builder now prefers ANY visible button before the container fallback.
"""

import asyncio

from core.interaction.probes.feedback_probe import _dialog_interact_builder


class _StubButton:
    def __init__(self, visible: bool, log: list, name: str):
        self._visible = visible
        self._log = log
        self._name = name

    async def is_visible(self, **_):
        return self._visible

    async def click(self, **_):
        self._log.append(self._name)


class _StubLocator:
    def __init__(self, button: _StubButton):
        self.first = button


class _StubDialog:
    """Dialog container whose selector lookups resolve per the `visible` map."""

    def __init__(self, log: list, visible: dict):
        self._log = log
        self._visible = visible

    def locator(self, selector: str):
        if "Confirm" in selector:
            return _StubLocator(_StubButton(self._visible.get("confirm", False), self._log, "confirm"))
        if "Cancel" in selector:
            return _StubLocator(_StubButton(self._visible.get("cancel", False), self._log, "cancel"))
        return _StubLocator(_StubButton(self._visible.get("any", False), self._log, "any-button"))

    async def click(self, **_):
        self._log.append("container")


def _run(dialog) -> None:
    asyncio.run(_dialog_interact_builder(dialog)())


def test_dismiss_only_dialog_clicks_the_button_not_the_container():
    log: list = []
    _run(_StubDialog(log, {"any": True}))
    assert log == ["any-button"]


def test_explicit_confirm_still_wins():
    log: list = []
    _run(_StubDialog(log, {"confirm": True, "any": True}))
    assert log == ["confirm"]


def test_cancel_beats_generic_button():
    log: list = []
    _run(_StubDialog(log, {"cancel": True, "any": True}))
    assert log == ["cancel"]


def test_container_remains_the_last_resort():
    log: list = []
    _run(_StubDialog(log, {}))
    assert log == ["container"]
