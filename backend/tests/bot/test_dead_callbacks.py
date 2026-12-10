"""Dead-callback scan: every callback constant in keyboards.py must be handled
by a non-guard handler.

Run::

    pytest tests/bot/test_dead_callbacks.py -q
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.bot import keyboards

# ---------------------------------------------------------------------------
# 1. Collect real callback constants from keyboards.py
#
# Only UPPER_CASE string attributes whose value looks like callback data
# (contains ":" or matches a known callback prefix pattern).
# ---------------------------------------------------------------------------

_CALLBACK_PREFIX_RE = re.compile(
    r"^(hub|menu|item|attach|rem|date|quick|capture|set|notif|prio|type):"
)

KEYBOARD_CONSTANTS: dict[str, str] = {}
for name in dir(keyboards):
    if name.startswith("_"):
        continue
    value = getattr(keyboards, name)
    if isinstance(value, str) and _CALLBACK_PREFIX_RE.match(value):
        KEYBOARD_CONSTANTS[name] = value

# ---------------------------------------------------------------------------
# 2. Scan handler source for callback_data literals and handler registrations
# ---------------------------------------------------------------------------

HANDLER_DIR = Path(__file__).resolve().parents[2] / "app" / "bot" / "handlers"

# Matches callback_data="..." or callback_data='...' literals.
CB_DATA_LITERAL_RE = re.compile(
    r'callback_data\s*=\s*(["\'])(.*?)(?<!\\)\1', re.DOTALL
)

# Matches f-string prefixes used in startswith/== e.g.
# startswith(f"{CB_X}|") or F.data == f"{CB_X}|..."
FSTRING_PREFIX_RE = re.compile(r'f["\']\{([A-Z_]+)\}')

# Matches decorator filters:
#   F.data == CB_CONST       -> resolve CB_CONST via KEYBOARD_CONSTANTS
#   F.data == "literal"      -> use literal directly
#   F.data.startswith(f"{CB_CONST}|") -> resolve CB_CONST
#   F.data.startswith("literal|") -> use literal
#   F.data.in_(tuple(...))   -- resolve known tuples like _ADD_TYPE_BY_CALLBACK
DECORATOR_CONST_RE = re.compile(r"F\.data\s*==\s*([A-Z_]+)")
DECORATOR_LITERAL_RE = re.compile(r'F\.data\s*==\s*(["\'])(.*?)(?<!\\)\1')
DECORATOR_STARTSWITH_FSTRING_RE = re.compile(
    r'startswith\(f["\']\{([A-Z_]+)\}\|'
)
DECORATOR_STARTSWITH_LITERAL_RE = re.compile(
    r'startswith\((["\'])(.*?)(?<!\\)\1\|'
)
DECORATOR_IN_RE = re.compile(r"F\.data\.in_\((.+)\)\)\s*$", re.MULTILINE)


def _resolve_constant(name: str) -> str | None:
    """Resolve a decorator constant name (e.g. CB_REMINDER_SNOOZE) to its
    callback value (e.g. rem:snooze)."""
    return KEYBOARD_CONSTANTS.get(name)


def collect_handled_prefixes() -> set[str]:
    """Return callback prefixes actually handled by feature routers.

    Excludes callback_guard.py (the catch-all).
    """
    prefixes: set[str] = set()
    for py_file in sorted(HANDLER_DIR.glob("*.py")):
        if py_file.name in {"__init__.py", "callback_guard.py"}:
            continue
        source = py_file.read_text(encoding="utf-8")

        # F.data == CB_CONST  -> resolve name to value
        for m in DECORATOR_CONST_RE.finditer(source):
            resolved = _resolve_constant(m.group(1))
            if resolved:
                prefixes.add(resolved.split("|")[0])

        # F.data == "literal"
        for m in DECORATOR_LITERAL_RE.finditer(source):
            body = m.group(2)
            if ":" in body:
                prefixes.add(body.split("|")[0])

        # F.data.startswith(f"{CB_CONST}|") -> resolve name to value
        for m in DECORATOR_STARTSWITH_FSTRING_RE.finditer(source):
            resolved = _resolve_constant(m.group(1))
            if resolved:
                prefixes.add(resolved.split("|")[0])

        # F.data.startswith("literal|")
        for m in DECORATOR_STARTSWITH_LITERAL_RE.finditer(source):
            body = m.group(2)
            if ":" in body:
                prefixes.add(body.split("|")[0])

        # F.data.in_(...)
        for m in DECORATOR_IN_RE.finditer(source):
            inner = m.group(1)
            for part in inner.split(","):
                part = part.strip().strip('"').strip("'")
                if ":" in part:
                    prefixes.add(part)
                elif part in KEYBOARD_CONSTANTS:
                    prefixes.add(KEYBOARD_CONSTANTS[part].split("|")[0])
            # F.data.in_(tuple(_SOME_DICT)) — resolve the dict's keys, e.g.
            # hubs.py registers hub:add:* via tuple(_ADD_TYPE_BY_CALLBACK).
            for name in re.findall(r"tuple\(\s*([A-Z_]+)\s*\)", inner):
                dict_re = re.compile(rf"^{re.escape(name)}\s*=\s*\{{(.*?)^\}}", re.M | re.S)
                dict_match = dict_re.search(source)
                if not dict_match:
                    continue
                for const_name in re.findall(r"([A-Z_]+)\s*:", dict_match.group(1)):
                    if const_name in KEYBOARD_CONSTANTS:
                        prefixes.add(KEYBOARD_CONSTANTS[const_name].split("|")[0])

    return prefixes


def collect_handler_callback_data() -> set[str]:
    """Return every callback_data string literal used in handler keyboards."""
    literals: set[str] = set()
    for py_file in sorted(HANDLER_DIR.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        source = py_file.read_text(encoding="utf-8")
        for _quote, body in CB_DATA_LITERAL_RE.findall(source):
            if ":" in body and "{" not in body:
                literals.add(body)
        # f-string callback_data like f"{CB_X}|{item_id}" -> CB_X
        for m in FSTRING_PREFIX_RE.finditer(source):
            resolved = _resolve_constant(m.group(1))
            if resolved:
                literals.add(resolved)
    return literals


# ---------------------------------------------------------------------------
# 3. Tests
# ---------------------------------------------------------------------------


def test_keyboard_constants_collected() -> None:
    """Sanity check: we collected real keyboard callback constants."""
    assert KEYBOARD_CONSTANTS, "No keyboard callback constants found"
    assert "CB_HUB_MAIN" in KEYBOARD_CONSTANTS
    assert "CB_ITEM_VIEW" in KEYBOARD_CONSTANTS


def test_dead_callback_scan() -> None:
    """Every keyboard callback constant must be handled by a handler.

    Reports dead callbacks — constants in keyboards.py whose prefix has no
    matching handler registration in any feature module.
    """
    handled = collect_handled_prefixes()
    literals = collect_handler_callback_data()

    dead: list[str] = []
    for const_name, const_value in sorted(KEYBOARD_CONSTANTS.items()):
        prefix = const_value.split("|")[0]
        if prefix not in handled:
            dead.append(
                f"{const_name}={const_value!r} (no handler for prefix {prefix!r})"
            )

    # Also flag callback_data literals used in handlers that aren't keyboard
    # constants (inconsistency between what's rendered and what's handled).
    for lit in sorted(literals):
        prefix = lit.split("|")[0]
        if prefix not in handled and lit not in KEYBOARD_CONSTANTS.values():
            dead.append(
                f"handler literal={lit!r} (no handler for prefix {prefix!r})"
            )

    if dead:
        report = "\n  ".join(dead)
        pytest.fail(
            f"Found {len(dead)} dead/unhandled callbacks:\n  {report}\n"
            "Fix: add a handler for each, or remove the callback from keyboards."
        )


def test_handler_registrations_detected() -> None:
    """Sanity check: the decorator scanner actually finds handlers."""
    handled = collect_handled_prefixes()
    # callbacks.py handles item:view and rem:snooze via startswith f-strings
    assert "item:view" in handled
    assert "rem:snooze" in handled
