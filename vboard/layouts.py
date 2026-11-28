import json
import os

from .constants import (
    DEFAULT_KEYBOARD_LAYOUT,
    MAIN_PAGE,
    MODIFIER_KEYS,
    PAGE_KEY_PREFIX,
    SHIFT_KEY_PREFIX,
)
from .input_backends import KEY_NAMES


SYSTEM_LAYOUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "layouts")
USER_LAYOUT_DIR = os.path.expanduser("~/.config/vboard/layouts")
REQUIRED_LAYOUT_FIELDS = ("id", "label", "rows")
LAYOUT_SHORT_LABELS = {
    "uk": "UA",
}


def get_shift_base_key(key_event):
    if key_event.startswith(SHIFT_KEY_PREFIX):
        return key_event[len(SHIFT_KEY_PREFIX) :]
    return None


def get_page_target(key_event):
    if key_event.startswith(PAGE_KEY_PREFIX):
        return key_event[len(PAGE_KEY_PREFIX) :]
    return None


def get_layout_directories(user_layout_dir=USER_LAYOUT_DIR):
    return (SYSTEM_LAYOUT_DIR, user_layout_dir)


def load_keyboard_layouts(user_layout_dir=USER_LAYOUT_DIR):
    layouts = {}
    for layout_dir in get_layout_directories(user_layout_dir):
        if not os.path.isdir(layout_dir):
            continue

        for filename in sorted(os.listdir(layout_dir)):
            if not filename.endswith(".json"):
                continue

            path = os.path.join(layout_dir, filename)
            try:
                layout = load_keyboard_layout(path)
            except (OSError, ValueError) as exc:
                print(f"Warning: Could not load keyboard layout {path} ({exc}).")
                continue

            layouts[layout["id"]] = layout

    if not layouts:
        searched_dirs = ", ".join(get_layout_directories(user_layout_dir))
        raise RuntimeError(f"No keyboard layouts found. Checked: {searched_dirs}")

    return layouts


def load_keyboard_layout(path):
    with open(path, "r", encoding="utf-8") as layout_file:
        layout = json.load(layout_file)

    validate_keyboard_layout(layout, path)
    return {
        "id": layout["id"],
        "label": layout["label"],
        "order": layout.get("order"),
        "rows": layout["rows"],
        "pages": layout.get("pages", {}),
        "key_widths": layout.get("key_widths", {}),
        "long_press": layout.get("long_press", {}),
        "labels": layout.get("labels", {}),
        "shifted": layout.get("shifted", {}),
    }


def validate_keyboard_layout(layout, path):
    if not isinstance(layout, dict):
        raise ValueError("layout must be a JSON object")

    for field in REQUIRED_LAYOUT_FIELDS:
        if field not in layout:
            raise ValueError(f"missing required field: {field}")

    if not isinstance(layout["id"], str) or not layout["id"]:
        raise ValueError("id must be a non-empty string")
    if not isinstance(layout["label"], str) or not layout["label"]:
        raise ValueError("label must be a non-empty string")
    if "order" in layout and not isinstance(layout["order"], int):
        raise ValueError("order must be an integer")

    validate_rows(layout["rows"], "rows")

    pages = layout.get("pages", {})
    if not isinstance(pages, dict):
        raise ValueError("pages must be an object")
    for name, rows in pages.items():
        if not name or name == MAIN_PAGE:
            raise ValueError(f"invalid page name: {name!r}")
        validate_rows(rows, f"page {name}")

    for rows in (layout["rows"], *pages.values()):
        for row in rows:
            for key in row:
                target = get_page_target(key)
                if target is not None and target != MAIN_PAGE and target not in pages:
                    raise ValueError(f"unknown page: {target}")
                base_key = get_shift_base_key(key)
                if base_key is not None:
                    validate_supported_key(base_key, "Shift+ key")

    if "key_widths" in layout:
        if not isinstance(layout["key_widths"], dict):
            raise ValueError("key_widths must be an object")
        for width in layout["key_widths"].values():
            if (
                not isinstance(width, int)
                or isinstance(width, bool)
                or width < 1
            ):
                raise ValueError("key_widths values must be positive integers")

    if "long_press" in layout:
        if not isinstance(layout["long_press"], dict):
            raise ValueError("long_press must be an object")
        for key, alternate in layout["long_press"].items():
            if not isinstance(key, str) or not isinstance(alternate, str):
                raise ValueError("long_press keys and values must be strings")
            for name in (key, alternate):
                validate_supported_key(get_shift_base_key(name) or name, "long_press")

    for field in ("labels", "shifted"):
        if field not in layout:
            continue
        if not isinstance(layout[field], dict):
            raise ValueError(f"{field} must be an object")
        for key, value in layout[field].items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError(f"{field} keys and values must be strings")


def validate_rows(rows, field):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{field} must be a non-empty list")
    for row in rows:
        if not isinstance(row, list) or not row:
            raise ValueError("each row must be a non-empty list")
        for key in row:
            if not isinstance(key, str) or not key:
                raise ValueError("each key must be a non-empty string")


def validate_supported_key(name, context):
    if name not in KEY_NAMES or name in MODIFIER_KEYS:
        raise ValueError(f"{context} uses an unsupported key: {name}")


def get_layout_choices(layouts):
    choices = []
    for layout_id, layout in layouts.items():
        choices.append((layout_id, layout["label"], layout.get("order")))
    sorted_choices = sorted(choices, key=get_layout_choice_sort_key)
    return tuple((layout_id, label) for layout_id, label, _order in sorted_choices)


def get_layout_choice_sort_key(choice):
    layout_id, label, order = choice
    if isinstance(order, int):
        return (0, order, label.lower(), layout_id)
    if layout_id == DEFAULT_KEYBOARD_LAYOUT:
        return (1, 0, "", "")
    return (1, 1, label.lower(), layout_id)


def get_default_layout_key(layouts):
    if DEFAULT_KEYBOARD_LAYOUT in layouts:
        return DEFAULT_KEYBOARD_LAYOUT
    return next(iter(layouts))


def get_layout_short_label(layout_id):
    if layout_id in LAYOUT_SHORT_LABELS:
        return LAYOUT_SHORT_LABELS[layout_id]
    if layout_id.isascii() and layout_id.isalpha() and 2 <= len(layout_id) <= 3:
        return layout_id.upper()
    return None


def get_layout_switch_label(primary_layout, secondary_layout):
    primary_label = get_layout_short_label(primary_layout)
    secondary_label = get_layout_short_label(secondary_layout)
    if (
        primary_layout == secondary_layout
        or primary_label is None
        or secondary_label is None
    ):
        return "🌐"
    return f"{secondary_label}/{primary_label}"
