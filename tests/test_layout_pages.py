import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from vboard.constants import LAYOUT_SWITCH_KEY, MODIFIER_KEYS
from vboard.input_backends import KEY_NAMES
from vboard.layouts import (
    get_page_target,
    get_shift_base_key,
    load_keyboard_layout,
)
from vboard.window import VirtualKeyboard


COMPACT_LAYOUT_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "..",
    "layouts",
)


def make_layout_json(**overrides):
    layout = {
        "id": "xx",
        "label": "Test",
        "rows": [["A", "Page:123"]],
        "pages": {"123": [["1", "Page:main"]]},
    }
    layout.update(overrides)
    return layout


def load_from_dict(layout):
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "layout.json")
        with open(path, "w", encoding="utf-8") as layout_file:
            json.dump(layout, layout_file)
        return load_keyboard_layout(path)


class LayoutPageSchemaTest(unittest.TestCase):
    def test_return_pages_when_layout_defines_them(self):
        layout = load_from_dict(make_layout_json())

        self.assertEqual(layout["pages"], {"123": [["1", "Page:main"]]})

    def test_return_defaults_when_optional_fields_are_missing(self):
        layout = load_from_dict({"id": "xx", "label": "Test", "rows": [["A"]]})

        self.assertEqual(layout["pages"], {})
        self.assertEqual(layout["key_widths"], {})

    def test_raise_value_error_on_non_object_pages(self):
        with self.assertRaisesRegex(ValueError, "pages must be an object"):
            load_from_dict(make_layout_json(pages=[["1"]]))

    def test_raise_value_error_on_empty_page_rows(self):
        with self.assertRaisesRegex(ValueError, "page 123 must be a non-empty list"):
            load_from_dict(make_layout_json(pages={"123": []}))

    def test_raise_value_error_on_malformed_page_row(self):
        with self.assertRaisesRegex(ValueError, "each row must be a non-empty list"):
            load_from_dict(make_layout_json(pages={"123": [["1"], []]}))

    def test_raise_value_error_on_non_string_page_key(self):
        with self.assertRaisesRegex(ValueError, "each key must be a non-empty string"):
            load_from_dict(make_layout_json(pages={"123": [[1]]}))

    def test_raise_value_error_on_main_page_name(self):
        with self.assertRaisesRegex(ValueError, "invalid page name"):
            load_from_dict(make_layout_json(pages={"main": [["1"]]}))

    def test_raise_value_error_on_empty_page_name(self):
        with self.assertRaisesRegex(ValueError, "invalid page name"):
            load_from_dict(make_layout_json(pages={"": [["1"]]}))

    def test_raise_value_error_on_unknown_page_target_in_rows(self):
        with self.assertRaisesRegex(ValueError, "unknown page: sym"):
            load_from_dict(make_layout_json(rows=[["A", "Page:sym"]]))

    def test_raise_value_error_on_unknown_page_target_in_page(self):
        with self.assertRaisesRegex(ValueError, "unknown page: sym"):
            load_from_dict(make_layout_json(pages={"123": [["1", "Page:sym"]]}))

    def test_return_layout_when_page_targets_main(self):
        layout = load_from_dict(make_layout_json(rows=[["A", "Page:main", "Page:123"]]))

        self.assertIn("Page:main", layout["rows"][0])

    def test_raise_value_error_on_page_key_without_pages(self):
        with self.assertRaisesRegex(ValueError, "unknown page: 123"):
            load_from_dict({"id": "xx", "label": "T", "rows": [["A", "Page:123"]]})

    def test_return_shift_key_when_base_key_is_supported(self):
        layout = load_from_dict(make_layout_json(rows=[["Shift+7", "Shift+/"]]))

        self.assertEqual(layout["rows"], [["Shift+7", "Shift+/"]])

    def test_raise_value_error_on_shift_key_with_unknown_base(self):
        with self.assertRaisesRegex(ValueError, "Shift\\+ key uses an unsupported key: Nope"):
            load_from_dict(make_layout_json(rows=[["Shift+Nope"]]))

    def test_raise_value_error_on_shift_key_with_modifier_base(self):
        with self.assertRaisesRegex(ValueError, "unsupported key: Ctrl_L"):
            load_from_dict(make_layout_json(pages={"123": [["Shift+Ctrl_L"]]}))

    def test_raise_value_error_on_shift_key_with_empty_base(self):
        with self.assertRaisesRegex(ValueError, "unsupported key"):
            load_from_dict(make_layout_json(rows=[["Shift+"]]))

    def test_return_long_press_when_target_is_shift_key(self):
        layout = load_from_dict(make_layout_json(long_press={"-": "Shift+-"}))

        self.assertEqual(layout["long_press"], {"-": "Shift+-"})

    def test_raise_value_error_on_long_press_shift_key_with_unknown_base(self):
        with self.assertRaisesRegex(ValueError, "unsupported key"):
            load_from_dict(make_layout_json(long_press={"-": "Shift+Nope"}))

    def test_return_shift_base_key_when_key_has_shift_prefix(self):
        self.assertEqual(get_shift_base_key("Shift+7"), "7")
        self.assertEqual(get_shift_base_key("Shift+="), "=")

    def test_return_none_when_key_has_no_shift_prefix(self):
        self.assertIsNone(get_shift_base_key("Shift_L"))
        self.assertIsNone(get_shift_base_key("7"))

    def test_return_page_target_when_key_has_page_prefix(self):
        self.assertEqual(get_page_target("Page:#+="), "#+=")
        self.assertEqual(get_page_target("Page:main"), "main")

    def test_return_none_when_key_has_no_page_prefix(self):
        self.assertIsNone(get_page_target("PageUp"))
        self.assertIsNone(get_page_target("Layout"))

    def test_return_key_widths_when_layout_defines_them(self):
        layout = load_from_dict(make_layout_json(key_widths={"Space": 6}))

        self.assertEqual(layout["key_widths"], {"Space": 6})

    def test_raise_value_error_on_non_object_key_widths(self):
        with self.assertRaisesRegex(ValueError, "key_widths must be an object"):
            load_from_dict(make_layout_json(key_widths=[2]))

    def test_raise_value_error_on_zero_key_width(self):
        with self.assertRaisesRegex(ValueError, "positive integers"):
            load_from_dict(make_layout_json(key_widths={"Space": 0}))

    def test_raise_value_error_on_boolean_key_width(self):
        with self.assertRaisesRegex(ValueError, "positive integers"):
            load_from_dict(make_layout_json(key_widths={"Space": True}))


class CompactLayoutFilesTest(unittest.TestCase):
    def load_compact(self, layout_id):
        return load_keyboard_layout(os.path.join(COMPACT_LAYOUT_DIR, f"{layout_id}.json"))

    def row_width(self, layout, row):
        widths = layout["key_widths"]
        total = 0
        for key in row:
            if key.startswith("Spacer:"):
                total += int(key.split(":")[1])
            else:
                total += widths.get(key, VirtualKeyboard.get_key_width(key))
        return total

    def all_pages(self, layout):
        return {"main": layout["rows"], **layout["pages"]}

    def test_return_equal_row_widths_when_compact_layout_is_loaded(self):
        for layout_id, expected_width in (("en", 24), ("ru", 26)):
            layout = self.load_compact(layout_id)
            for name, rows in self.all_pages(layout).items():
                with self.subTest(layout=layout_id, page=name):
                    self.assertEqual(
                        [self.row_width(layout, row) for row in rows],
                        [expected_width] * len(rows),
                    )

    def test_return_four_rows_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            for name, rows in self.all_pages(layout).items():
                with self.subTest(layout=layout_id, page=name):
                    self.assertEqual(len(rows), 4)

    def test_return_main_123_and_symbols_pages_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            with self.subTest(layout=layout_id):
                self.assertEqual(
                    list(self.load_compact(layout_id)["pages"]), ["123", "#+="]
                )

    def test_return_no_arrow_keys_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            keys = {
                key
                for rows in self.all_pages(layout).values()
                for row in rows
                for key in row
            }
            with self.subTest(layout=layout_id):
                self.assertFalse(keys & set("←↓↑→"))

    def test_return_pc_keys_in_side_columns_when_compact_layout_is_loaded(self):
        left = ["Esc", "Tab", "Ctrl_L", "Alt_L"]
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            for name, rows in self.all_pages(layout).items():
                with self.subTest(layout=layout_id, page=name):
                    self.assertEqual([row[0] for row in rows], left)
                    if name == "main":
                        self.assertEqual(rows[0][-1], "Delete")
                        self.assertEqual(rows[-1][-1], "Shift+/" if layout_id == "en" else "Shift+7")
                    else:
                        self.assertEqual(
                            [row[-1] for row in rows],
                            ["Home", "End", "PageUp", "PageDown"],
                        )

    def test_return_page_switch_keys_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            self.assertIn("Page:123", layout["rows"][-1])
            self.assertIn("Layout", layout["rows"][-1])
            for name, rows in layout["pages"].items():
                with self.subTest(layout=layout_id, page=name):
                    self.assertIn("Page:main", rows[-1])
                    self.assertIn("Layout", rows[-1])
        self.assertIn("Page:#+=", self.load_compact("en")["pages"]["123"][2])
        self.assertIn("Page:123", self.load_compact("en")["pages"]["#+="][2])

    def test_return_shifted_label_for_every_shift_key_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            for name, rows in self.all_pages(layout).items():
                for key in (key for row in rows for key in row):
                    base_key = get_shift_base_key(key)
                    if base_key is None:
                        continue
                    with self.subTest(layout=layout_id, page=name, key=key):
                        self.assertIn(base_key, layout["shifted"])

    def test_return_expected_shift_labels_when_compact_layout_is_loaded(self):
        en = self.load_compact("en")["shifted"]
        ru = self.load_compact("ru")["shifted"]

        self.assertEqual((en["7"], en["/"], en["2"]), ("&", "?", "@"))
        self.assertEqual((ru["7"], ru["/"], ru["\\"], ru["3"]), ("?", ",", "/", "№"))

    def test_return_long_press_alternates_off_main_rows_when_russian_layout_is_loaded(self):
        layout = self.load_compact("ru")
        main_keys = {key for row in layout["rows"] for key in row}

        self.assertEqual(layout["long_press"], {"T": "`", "M": "]"})
        self.assertFalse(main_keys & {"`", "]"})

    def test_return_known_key_names_when_compact_layout_is_loaded(self):
        for layout_id in ("en", "ru"):
            layout = self.load_compact(layout_id)
            for rows in self.all_pages(layout).values():
                for key in (key for row in rows for key in row):
                    if (
                        get_page_target(key) is not None
                        or key == LAYOUT_SWITCH_KEY
                        or key.startswith("Spacer:")
                    ):
                        continue
                    with self.subTest(layout=layout_id, key=key):
                        self.assertIn(get_shift_base_key(key) or key, KEY_NAMES)

    def test_return_no_cyrillic_labels_when_russian_symbol_page_is_loaded(self):
        layout = self.load_compact("ru")
        for name, rows in layout["pages"].items():
            for key in (key for row in rows for key in row):
                if get_page_target(key) is not None:
                    continue
                base_key = get_shift_base_key(key)
                label = (
                    layout["shifted"].get(base_key, base_key)
                    if base_key
                    else layout["labels"].get(key, key)
                )
                with self.subTest(page=name, key=key):
                    self.assertFalse(
                        any("а" <= char.lower() <= "я" or char in "ёЁ" for char in label)
                    )

    def test_return_no_cyrillic_producing_keys_when_russian_symbol_page_is_loaded(self):
        layout = self.load_compact("ru")
        for name, rows in layout["pages"].items():
            keys = {key for row in rows for key in row}
            with self.subTest(page=name):
                self.assertFalse(keys & set("`[];',."))


class FakeBackend:
    def __init__(self):
        self.events = []

    def emit_key(self, key_event, modifiers):
        self.events.append(("emit", key_event, modifiers["Ctrl_L"]))

    def press_key(self, key_event):
        self.events.append(("down", key_event))

    def release_key(self, key_event):
        self.events.append(("up", key_event))


class PageToggleTest(unittest.TestCase):
    def make_keyboard(self, has_pages=True):
        layout = {
            "rows": [["A", "Page:123", "Page:sym"]],
            "pages": (
                {
                    "123": [["1", "Page:main"]],
                    "sym": [["Shift+1", "Shift+/", "Page:main"]],
                }
                if has_pages
                else {}
            ),
            "key_widths": {},
            "labels": {"Page:main": "ABC"},
            "shifted": {"1": "!", "/": "?"},
        }
        keyboard = SimpleNamespace(
            keyboard_layouts={"xx": layout, "yy": dict(layout)},
            keyboard_layout="xx",
            active_page="main",
            gesture_controller=None,
            backend=FakeBackend(),
            modifiers={modifier: False for modifier in MODIFIER_KEYS},
            held_touch_modifiers={},
            active_touch_keys={},
            modifier_buttons={},
            key_buttons={},
            primary_keyboard_layout="xx",
            secondary_keyboard_layout="yy",
            caps_lock_active=False,
            plasma_layout_controller=None,
            grid=mock.Mock(),
            emitted=[],
        )
        keyboard.get_layout_config = lambda: keyboard.keyboard_layouts[
            keyboard.keyboard_layout
        ]
        keyboard.rebuild_keyboard_grid = mock.Mock()
        keyboard.switch_page = lambda page: VirtualKeyboard.switch_page(keyboard, page)
        keyboard.get_shifted_label = lambda key: VirtualKeyboard.get_shifted_label(
            keyboard, key
        )
        keyboard.get_long_press_key = lambda key: VirtualKeyboard.get_long_press_key(
            keyboard, key
        )
        keyboard.get_active_key_labels = lambda: layout["labels"]
        keyboard.get_active_shifted_map = lambda: layout["shifted"]
        keyboard.update_modifier = lambda key, value: keyboard.modifiers.__setitem__(
            key, value
        )
        keyboard.update_key_labels = lambda: None
        keyboard.reset_modifiers = mock.Mock()
        keyboard.emit_key = lambda key: keyboard.emitted.append(key)
        keyboard.stop_key_repeat = lambda: None
        keyboard.clear_key_button_visual_states = lambda except_button=None: None
        keyboard.clear_suggestion_override = lambda update=False: None
        keyboard.mark_active_touch_modifiers_used = lambda: None
        keyboard.emit_shifted_key = lambda key: keyboard.emitted.append(("shift", key))
        return keyboard

    def test_return_named_page_rows_when_page_is_active(self):
        keyboard = self.make_keyboard()
        keyboard.active_page = "123"

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertEqual(rows[0][:2], [LAYOUT_SWITCH_KEY, "1"])

    def test_return_other_page_rows_when_another_page_is_active(self):
        keyboard = self.make_keyboard()
        keyboard.active_page = "sym"

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertEqual(rows[0][1], "Shift+1")

    def test_return_main_rows_when_main_page_is_active(self):
        keyboard = self.make_keyboard()

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertEqual(rows[0][1], "A")

    def test_return_main_rows_when_active_page_is_unknown(self):
        keyboard = self.make_keyboard(has_pages=False)
        keyboard.active_page = "123"

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertEqual(rows[0][1], "A")

    def test_return_rows_without_navigation_keys_when_layout_has_four_rows(self):
        keyboard = self.make_keyboard()
        keyboard.keyboard_layouts["xx"]["rows"] = [["A"]] * 4

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertNotIn("Delete", [key for row in rows for key in row])

    def test_return_navigation_keys_when_layout_has_five_rows(self):
        keyboard = self.make_keyboard()
        keyboard.keyboard_layouts["xx"]["rows"] = [["A"]] * 5
        keyboard.get_row_width = VirtualKeyboard.get_row_width
        keyboard.get_key_column = VirtualKeyboard.get_key_column
        keyboard.insert_spacer_before = VirtualKeyboard.insert_spacer_before
        keyboard.make_spacer_key = VirtualKeyboard.make_spacer_key

        rows = VirtualKeyboard.get_active_key_rows(keyboard)

        self.assertEqual(rows[0][-2:], ["Delete", "Insert"])

    def test_return_named_page_when_switched_and_main_page_when_switched_back(self):
        keyboard = self.make_keyboard()

        VirtualKeyboard.switch_page(keyboard, "123")
        self.assertEqual(keyboard.active_page, "123")
        VirtualKeyboard.switch_page(keyboard, "main")

        self.assertEqual(keyboard.active_page, "main")
        self.assertEqual(keyboard.rebuild_keyboard_grid.call_count, 2)

    def test_return_without_rebuild_when_page_is_already_active(self):
        keyboard = self.make_keyboard()

        VirtualKeyboard.switch_page(keyboard, "main")

        keyboard.rebuild_keyboard_grid.assert_not_called()

    def test_return_gesture_cache_refreshed_when_page_is_switched(self):
        keyboard = self.make_keyboard()
        keyboard.gesture_controller = mock.Mock()

        VirtualKeyboard.switch_page(keyboard, "123")

        keyboard.gesture_controller.refresh_layout_cache.assert_called_once_with()

    def test_return_page_name_label_when_layout_has_no_label_for_page_key(self):
        keyboard = self.make_keyboard()

        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Page:123"), "123")
        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Page:sym"), "sym")

    def test_return_layout_label_when_layout_labels_page_key(self):
        keyboard = self.make_keyboard()

        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Page:main"), "ABC")

    def test_return_shifted_label_when_key_has_built_in_shift(self):
        keyboard = self.make_keyboard()

        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Shift+1"), "!")
        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Shift+/"), "?")

    def test_return_same_label_when_shift_is_latched_on_built_in_shift_key(self):
        keyboard = self.make_keyboard()
        keyboard.modifiers["Shift_L"] = True
        keyboard.caps_lock_active = True

        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Shift+1"), "!")

    def test_return_uppercase_label_when_built_in_shift_key_has_no_shifted_entry(self):
        keyboard = self.make_keyboard()
        keyboard.keyboard_layouts["xx"]["labels"]["Q"] = "й"

        self.assertEqual(VirtualKeyboard.get_button_label(keyboard, "Shift+Q"), "Й")

    def test_return_unshifted_name_when_built_in_shift_key_is_not_a_character(self):
        keyboard = self.make_keyboard()

        self.assertEqual(VirtualKeyboard.get_shifted_label(keyboard, "Home"), "Home")
        self.assertEqual(VirtualKeyboard.get_shifted_label(keyboard, "1"), "!")

    def test_return_shift_added_when_built_in_shift_key_is_emitted(self):
        keyboard = self.make_keyboard()
        keyboard.track_current_word = mock.Mock()
        keyboard.reset_modifiers = mock.Mock()
        keyboard.backend = mock.Mock()

        VirtualKeyboard.emit_key(keyboard, "Shift+1")

        key, modifiers = keyboard.backend.emit_key.call_args.args
        self.assertEqual(key, "1")
        self.assertTrue(modifiers["Shift_L"])
        self.assertFalse(keyboard.modifiers["Shift_L"])
        keyboard.reset_modifiers.assert_called_once_with()

    def test_return_latched_ctrl_kept_when_built_in_shift_key_is_emitted(self):
        keyboard = self.make_keyboard()
        keyboard.modifiers["Ctrl_L"] = True
        keyboard.track_current_word = mock.Mock()
        keyboard.reset_modifiers = mock.Mock()
        keyboard.backend = mock.Mock()

        VirtualKeyboard.emit_key(keyboard, "Shift+1")

        _key, modifiers = keyboard.backend.emit_key.call_args.args
        self.assertTrue(modifiers["Ctrl_L"])
        self.assertTrue(modifiers["Shift_L"])

    def test_return_plain_key_when_key_has_no_built_in_shift(self):
        keyboard = self.make_keyboard()
        keyboard.track_current_word = mock.Mock()
        keyboard.reset_modifiers = mock.Mock()
        keyboard.backend = mock.Mock()

        VirtualKeyboard.emit_key(keyboard, "1")

        key, modifiers = keyboard.backend.emit_key.call_args.args
        self.assertEqual(key, "1")
        self.assertFalse(modifiers["Shift_L"])

    def test_return_built_in_shift_when_key_is_emitted_with_explicit_modifiers(self):
        keyboard = self.make_keyboard()
        keyboard.track_current_word = mock.Mock()
        keyboard.reset_modifiers = mock.Mock()
        keyboard.backend = mock.Mock()
        explicit = {modifier: False for modifier in MODIFIER_KEYS}

        VirtualKeyboard.emit_key(keyboard, "Shift+1", explicit)

        _key, modifiers = keyboard.backend.emit_key.call_args.args
        self.assertTrue(modifiers["Shift_L"])
        self.assertFalse(explicit["Shift_L"])

    def test_return_base_key_tracked_when_built_in_shift_key_is_emitted(self):
        keyboard = self.make_keyboard()
        keyboard.track_current_word = mock.Mock()
        keyboard.reset_modifiers = mock.Mock()
        keyboard.backend = mock.Mock()

        VirtualKeyboard.emit_key(keyboard, "Shift+1")

        tracked_key, tracked_modifiers = keyboard.track_current_word.call_args.args
        self.assertEqual(tracked_key, "1")
        self.assertTrue(tracked_modifiers["Shift_L"])

    def test_return_modifier_style_restored_when_grid_is_rebuilt(self):
        keyboard = self.make_keyboard()
        keyboard.modifiers["Ctrl_L"] = True
        keyboard.modifiers["Alt_L"] = True
        keyboard.grid.get_children.return_value = []
        keyboard.update_suggestion_bar_scale = lambda: None
        keyboard.get_active_key_rows = lambda: [["Ctrl_L"]]
        keyboard.create_row = lambda grid, index, keys: keyboard.modifier_buttons.update(
            {"Ctrl_L": object()}
        )
        keyboard.update_modifier = mock.Mock()

        VirtualKeyboard.rebuild_keyboard_grid(keyboard)

        keyboard.update_modifier.assert_called_once_with("Ctrl_L", True)

    def test_return_no_style_update_when_no_modifier_is_latched(self):
        keyboard = self.make_keyboard()
        keyboard.grid.get_children.return_value = []
        keyboard.update_suggestion_bar_scale = lambda: None
        keyboard.get_active_key_rows = lambda: []
        keyboard.update_modifier = mock.Mock()

        VirtualKeyboard.rebuild_keyboard_grid(keyboard)

        keyboard.update_modifier.assert_not_called()

    def test_return_main_page_when_keyboard_layout_changes(self):
        keyboard = self.make_keyboard()
        keyboard.active_page = "sym"
        keyboard.suggestion_engine = mock.Mock()
        keyboard.normalize_keyboard_layout = lambda key: key
        keyboard.refresh_layout_character_lookup = mock.Mock()
        keyboard.clear_suggestion_override = mock.Mock()
        keyboard.update_suggestions = mock.Mock()
        keyboard.sync_tray_items = mock.Mock()
        keyboard.save_settings = mock.Mock()
        keyboard.text_prediction_enabled = False

        VirtualKeyboard.set_keyboard_layout(keyboard, "yy")

        self.assertEqual(keyboard.active_page, "main")
        keyboard.rebuild_keyboard_grid.assert_called_once_with()

    def test_return_page_active_when_selected_layout_is_unchanged(self):
        keyboard = self.make_keyboard()
        keyboard.active_page = "sym"
        keyboard.normalize_keyboard_layout = lambda key: key

        VirtualKeyboard.set_keyboard_layout(keyboard, "xx")

        self.assertEqual(keyboard.active_page, "sym")

    def test_return_page_rows_characters_when_lookup_is_refreshed(self):
        keyboard = self.make_keyboard()

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertEqual(keyboard.layout_character_lookup["!"], ("1", True))
        self.assertEqual(keyboard.layout_character_lookup["1"], ("1", False))

    def test_return_shifted_character_when_only_a_built_in_shift_key_has_it(self):
        keyboard = self.make_keyboard()

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertEqual(keyboard.layout_character_lookup["?"], ("/", True))

    def test_return_character_from_every_page_when_lookup_is_refreshed(self):
        keyboard = self.make_keyboard()
        keyboard.keyboard_layouts["xx"]["pages"]["other"] = [["Z"]]

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertEqual(keyboard.layout_character_lookup["z"], ("Z", False))

    def test_return_no_character_when_page_key_is_in_lookup_rows(self):
        keyboard = self.make_keyboard()

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertNotIn("Page:123", keyboard.layout_character_lookup)
        self.assertNotIn("123", keyboard.layout_character_lookup)

    def test_return_no_backend_event_when_page_key_is_clicked(self):
        keyboard = self.make_keyboard()
        event = SimpleNamespace(type=None, button=1)
        keyboard.is_pointer_emulated_event = lambda event: False

        VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "Page:123")

        self.assertEqual(keyboard.active_page, "123")
        self.assertEqual(keyboard.backend.events, [])
        self.assertEqual(keyboard.emitted, [])
        keyboard.reset_modifiers.assert_not_called()

    def test_return_no_backend_event_when_page_key_is_right_clicked(self):
        keyboard = self.make_keyboard()
        event = SimpleNamespace(type=None, button=3)
        keyboard.is_pointer_emulated_event = lambda event: False

        VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "Page:123")

        self.assertEqual(keyboard.active_page, "main")
        self.assertEqual(keyboard.emitted, [])

    def test_return_shifted_emit_when_built_in_shift_key_is_right_clicked(self):
        keyboard = self.make_keyboard()
        event = SimpleNamespace(type=None, button=3)
        keyboard.is_pointer_emulated_event = lambda event: False

        VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "Shift+1")

        self.assertEqual(keyboard.emitted, [("shift", "Shift+1")])

    def test_return_key_emitted_once_when_built_in_shift_key_is_clicked(self):
        keyboard = self.make_keyboard()
        event = SimpleNamespace(type=None, button=1)
        keyboard.is_pointer_emulated_event = lambda event: False
        keyboard.delay_source = None
        keyboard.KEY_REPEAT_DELAY_MS = 400
        keyboard.start_repeat = None

        with mock.patch("vboard.window.GLib"):
            VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "Shift+1")

        self.assertEqual(keyboard.emitted, ["Shift+1"])
        self.assertEqual(keyboard.active_page, "main")

    def test_return_key_emitted_when_built_in_shift_key_is_touched(self):
        keyboard = self.make_keyboard()
        keyboard.KEY_REPEAT_DELAY_MS = 400
        keyboard.start_touch_repeat = None
        with mock.patch("vboard.window.GLib"):
            VirtualKeyboard.begin_touch_key(keyboard, 1, object(), object(), "Shift+1")

        self.assertEqual(keyboard.emitted, ["Shift+1"])
        self.assertEqual(keyboard.active_touch_keys[1]["kind"], "key")

    def test_return_no_backend_event_when_page_key_is_touched(self):
        keyboard = self.make_keyboard()
        with mock.patch("vboard.window.GLib"):
            VirtualKeyboard.begin_touch_key(keyboard, 1, object(), object(), "Page:sym")

        self.assertEqual(keyboard.active_page, "sym")
        self.assertEqual(keyboard.backend.events, [])
        self.assertEqual(keyboard.emitted, [])
        self.assertEqual(keyboard.active_touch_keys[1]["kind"], "special")

    def test_return_ctrl_with_digit_when_ctrl_latched_before_page_switch(self):
        keyboard = self.make_keyboard()
        keyboard.modifiers["Ctrl_L"] = True
        event = SimpleNamespace(type=None, button=1)
        keyboard.is_pointer_emulated_event = lambda event: False
        keyboard.emit_key = lambda key: keyboard.backend.emit_key(
            key, dict(keyboard.modifiers)
        )
        keyboard.gesture_controller = None
        keyboard.delay_source = None
        keyboard.KEY_REPEAT_DELAY_MS = 400
        keyboard.start_repeat = None

        VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "Page:123")
        with mock.patch("vboard.window.GLib"):
            VirtualKeyboard.on_key_button_press_event(keyboard, None, event, "1")

        self.assertEqual(keyboard.backend.events, [("emit", "1", True)])


if __name__ == "__main__":
    unittest.main()
