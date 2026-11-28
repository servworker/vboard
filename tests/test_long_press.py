import functools
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from vboard.constants import MODIFIER_KEYS
from vboard.gesture import GestureTypingController
from vboard.layouts import load_keyboard_layout
from vboard.window import VirtualKeyboard


BOUND_METHODS = (
    "get_long_press_key",
    "get_long_press_hint_markup",
    "get_button_label",
    "get_active_key_labels",
    "get_active_shifted_map",
    "fire_long_press",
    "emit_long_press_alternate",
    "fire_touch_long_press",
    "start_touch_repeat",
    "repeat_touch_key",
    "stop_key_repeat",
    "reset_modifiers",
    "start_repeat",
    "repeat_key",
)


class FakeGLib:
    def __init__(self):
        self.next_source = 1
        self.callbacks = {}

    def timeout_add(self, interval, callback, *args):
        source = self.next_source
        self.next_source += 1
        self.callbacks[source] = (interval, callback, args)
        return source

    def source_remove(self, source):
        self.callbacks.pop(source, None)

    def fire_all(self):
        for source in list(self.callbacks):
            _interval, callback, args = self.callbacks.pop(source)
            callback(*args)

    @staticmethod
    def markup_escape_text(text):
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class FakeButton:
    def __init__(self):
        self.labels = []

    def set_label(self, label):
        self.labels.append(label)


class FakeGestureController:
    def __init__(self, takes_press=False, swiping=False):
        self.takes_press = takes_press
        self.swiping = swiping
        self.cancelled = []
        self.released = []

    def handle_key_press(self, widget, event, key_event):
        return self.takes_press

    def handle_key_release(self, widget, event, key_event):
        self.released.append(key_event)
        return self.takes_press

    def cancel_key_press_unless_swipe(self, widget):
        if self.swiping:
            return False
        self.cancelled.append(widget)
        return True

    def cancel_key_gesture(self, widget):
        self.cancelled.append(widget)
        return True


def make_keyboard(long_press=None, gesture_controller=None):
    layout = {
        "rows": [["T", "A", "M"]],
        "long_press": {"T": "`", "M": "]"} if long_press is None else long_press,
        "labels": {"T": "е", "`": "ё", "M": "ь", "]": "ъ"},
        "shifted": {},
    }
    keyboard = SimpleNamespace(
        layout=layout,
        modifiers={modifier: False for modifier in MODIFIER_KEYS},
        held_touch_modifiers={},
        active_touch_keys={},
        caps_lock_active=False,
        gesture_controller=gesture_controller,
        pending_long_press=None,
        emitted=[],
        visual_resets=0,
        label_refreshes=0,
        KEY_REPEAT_DELAY_MS=400,
        KEY_REPEAT_INTERVAL_MS=100,
    )
    keyboard.get_layout_config = lambda: keyboard.layout
    for name in BOUND_METHODS:
        setattr(keyboard, name, functools.partial(getattr(VirtualKeyboard, name), keyboard))
    keyboard.emit_key = lambda key: (
        keyboard.emitted.append((key, keyboard.modifiers["Shift_L"])),
        keyboard.reset_modifiers(),
    )
    keyboard.update_key_labels = lambda: setattr(
        keyboard, "label_refreshes", keyboard.label_refreshes + 1
    )
    keyboard.update_modifier = lambda key, value: keyboard.modifiers.__setitem__(
        key, value
    )
    keyboard.is_pointer_emulated_event = lambda event: False
    keyboard.clear_key_button_visual_states = lambda except_button=None: None
    keyboard.clear_suggestion_override = lambda update=False: None
    keyboard.mark_active_touch_modifiers_used = lambda: None
    keyboard.schedule_key_button_visual_reset = lambda: setattr(
        keyboard, "visual_resets", keyboard.visual_resets + 1
    )
    keyboard.finish_touch_key = lambda *args, **kwargs: VirtualKeyboard.finish_touch_key(
        keyboard, *args, **kwargs
    )
    return keyboard


PRESS = SimpleNamespace(type=None, button=1)


class GlibPatchedTestCase(unittest.TestCase):
    def setUp(self):
        self.glib = FakeGLib()
        patcher = mock.patch("vboard.window.GLib", self.glib)
        patcher.start()
        self.addCleanup(patcher.stop)

    def press(self, keyboard, widget, key):
        VirtualKeyboard.on_key_button_press_event(keyboard, widget, PRESS, key)

    def release(self, keyboard, widget, key):
        VirtualKeyboard.on_key_button_release_event(keyboard, widget, PRESS, key)


class LongPressSchemaTest(unittest.TestCase):
    def load(self, **layout_overrides):
        layout = {"id": "xx", "label": "Test", "rows": [["T"]], **layout_overrides}
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "layout.json")
            with open(path, "w", encoding="utf-8") as layout_file:
                json.dump(layout, layout_file)
            return load_keyboard_layout(path)

    def test_return_long_press_when_layout_defines_it(self):
        self.assertEqual(self.load(long_press={"T": "`"})["long_press"], {"T": "`"})

    def test_return_empty_long_press_when_layout_omits_it(self):
        self.assertEqual(self.load()["long_press"], {})

    def test_raise_value_error_on_non_object_long_press(self):
        with self.assertRaisesRegex(ValueError, "long_press must be an object"):
            self.load(long_press=["T"])

    def test_raise_value_error_on_non_string_alternate(self):
        with self.assertRaisesRegex(ValueError, "keys and values must be strings"):
            self.load(long_press={"T": 1})

    def test_raise_value_error_on_unknown_key(self):
        with self.assertRaisesRegex(ValueError, "unsupported key: Nope"):
            self.load(long_press={"Nope": "`"})

    def test_raise_value_error_on_unknown_alternate(self):
        with self.assertRaisesRegex(ValueError, "unsupported key: Nope"):
            self.load(long_press={"T": "Nope"})

    def test_raise_value_error_on_modifier_alternate(self):
        with self.assertRaisesRegex(ValueError, "unsupported key: Shift_L"):
            self.load(long_press={"T": "Shift_L"})

    def test_raise_value_error_on_modifier_key(self):
        with self.assertRaisesRegex(ValueError, "unsupported key: Ctrl_L"):
            self.load(long_press={"Ctrl_L": "T"})

    def test_raise_value_error_on_page_or_layout_alternate(self):
        for special in ("Page", "Layout"):
            with self.subTest(special=special):
                with self.assertRaisesRegex(ValueError, "unsupported key"):
                    self.load(long_press={"T": special})


class LongPressLookupTest(unittest.TestCase):
    def test_return_none_when_key_has_no_alternate(self):
        keyboard = make_keyboard()

        self.assertIsNone(VirtualKeyboard.get_long_press_key(keyboard, "A"))

    def test_return_alternate_when_key_has_one(self):
        keyboard = make_keyboard()

        self.assertEqual(VirtualKeyboard.get_long_press_key(keyboard, "T"), "`")

    def test_return_none_when_layout_has_no_long_press_field(self):
        keyboard = make_keyboard()
        del keyboard.layout["long_press"]

        self.assertIsNone(VirtualKeyboard.get_long_press_key(keyboard, "T"))

    def test_return_alternate_character_when_lookup_is_refreshed(self):
        keyboard = make_keyboard()

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertEqual(keyboard.layout_character_lookup["ё"], ("`", False))
        self.assertEqual(keyboard.layout_character_lookup["Ё"], ("`", True))
        self.assertEqual(keyboard.layout_character_lookup["е"], ("T", False))

    def test_return_main_row_key_when_alternate_shares_character_with_row_key(self):
        keyboard = make_keyboard()
        keyboard.layout["rows"].append(["Q"])
        keyboard.layout["labels"]["Q"] = "ё"

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertEqual(keyboard.layout_character_lookup["ё"], ("Q", False))

    def test_return_no_alternate_characters_when_layout_has_none(self):
        keyboard = make_keyboard(long_press={})

        VirtualKeyboard.refresh_layout_character_lookup(keyboard)

        self.assertNotIn("ё", keyboard.layout_character_lookup)


class LongPressHintTest(unittest.TestCase):
    def test_return_markup_with_alternate_label_when_key_has_alternate(self):
        keyboard = make_keyboard()

        markup = VirtualKeyboard.get_long_press_hint_markup(keyboard, "T")

        self.assertIn(">ё<", markup)

    def test_return_uppercase_alternate_when_shift_is_latched(self):
        keyboard = make_keyboard()
        keyboard.modifiers["Shift_L"] = True

        markup = VirtualKeyboard.get_long_press_hint_markup(keyboard, "T")

        self.assertIn(">Ё<", markup)

    def test_return_none_when_key_has_no_alternate(self):
        keyboard = make_keyboard()

        self.assertIsNone(VirtualKeyboard.get_long_press_hint_markup(keyboard, "A"))

    def test_return_escaped_markup_when_alternate_label_is_markup_character(self):
        keyboard = make_keyboard()
        keyboard.layout["labels"]["`"] = "<"
        with mock.patch("vboard.window.GLib", FakeGLib()):
            markup = VirtualKeyboard.get_long_press_hint_markup(keyboard, "T")

        self.assertIn("&lt;", markup)

    def test_return_without_drawing_when_key_has_no_alternate(self):
        keyboard = make_keyboard()
        button = mock.Mock()

        result = VirtualKeyboard.on_long_press_hint_draw(keyboard, button, mock.Mock(), "A")

        self.assertFalse(result)
        button.create_pango_layout.assert_not_called()


class MousePressTest(GlibPatchedTestCase):
    def test_return_no_emission_when_long_press_key_is_pressed(self):
        keyboard = make_keyboard()

        self.press(keyboard, FakeButton(), "T")

        self.assertEqual(keyboard.emitted, [])

    def test_return_main_key_on_release_when_released_before_threshold(self):
        keyboard = make_keyboard()
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("T", False)])
        self.assertEqual(self.glib.callbacks, {})

    def test_return_alternate_once_and_nothing_on_release_when_held(self):
        keyboard = make_keyboard()
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.glib.fire_all()
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("`", False)])
        self.assertEqual(widget.labels, ["ё"])
        self.assertEqual(keyboard.label_refreshes, 2)
        self.assertEqual(self.glib.callbacks, {})

    def test_return_key_on_press_and_repeat_timer_when_key_has_no_alternate(self):
        keyboard = make_keyboard()
        widget = FakeButton()

        self.press(keyboard, widget, "A")
        self.assertEqual(keyboard.emitted, [("A", False)])
        self.glib.fire_all()
        (interval, _callback, _args), = self.glib.callbacks.values()
        self.assertEqual(interval, VirtualKeyboard.KEY_REPEAT_INTERVAL_MS)
        self.glib.fire_all()
        self.release(keyboard, widget, "A")

        self.assertEqual(keyboard.emitted, [("A", False), ("A", False)])
        self.assertEqual(self.glib.callbacks, {})

    def test_return_alternate_with_shift_and_reset_modifiers_when_shift_is_latched(self):
        keyboard = make_keyboard()
        keyboard.modifiers["Shift_L"] = True
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.glib.fire_all()
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("`", True)])
        self.assertFalse(keyboard.modifiers["Shift_L"])

    def test_return_main_key_with_shift_and_reset_modifiers_when_tapped_with_latched_shift(self):
        keyboard = make_keyboard()
        keyboard.modifiers["Shift_L"] = True
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("T", True)])
        self.assertFalse(keyboard.modifiers["Shift_L"])

    def test_return_no_press_or_release_in_backend_when_long_press_key_is_held(self):
        keyboard = make_keyboard()
        keyboard.backend = mock.Mock()

        self.press(keyboard, FakeButton(), "T")
        self.glib.fire_all()

        keyboard.backend.press_key.assert_not_called()
        keyboard.backend.release_key.assert_not_called()

    def test_return_pending_cleared_when_another_key_is_pressed(self):
        keyboard = make_keyboard()

        self.press(keyboard, FakeButton(), "T")
        self.press(keyboard, FakeButton(), "A")

        self.assertIsNone(keyboard.pending_long_press)
        self.assertEqual(keyboard.emitted, [("A", False)])


class MouseGestureTest(GlibPatchedTestCase):
    def test_return_no_window_emission_when_gesture_handles_tap(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(takes_press=True))
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [])
        self.assertEqual(keyboard.gesture_controller.released, ["T"])

    def test_return_gesture_cancelled_and_alternate_emitted_when_held_still(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(takes_press=True))
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.glib.fire_all()

        self.assertEqual(keyboard.gesture_controller.cancelled, [widget])
        self.assertEqual(keyboard.emitted, [("`", False)])

    def test_return_no_emission_when_swipe_is_in_progress_at_threshold(self):
        keyboard = make_keyboard(
            gesture_controller=FakeGestureController(takes_press=True, swiping=True)
        )
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.glib.fire_all()
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [])

    def test_return_alternate_only_when_held_after_gesture_was_cancelled(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(takes_press=True))
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.glib.fire_all()
        keyboard.gesture_controller.takes_press = False
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("`", False)])

    def test_return_main_key_on_release_when_gesture_controller_declines_press(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(takes_press=False))
        widget = FakeButton()

        self.press(keyboard, widget, "T")
        self.release(keyboard, widget, "T")

        self.assertEqual(keyboard.emitted, [("T", False)])


class TriggerLongPressTest(GlibPatchedTestCase):
    def test_return_true_and_emit_alternate_when_no_gesture_controller(self):
        keyboard = make_keyboard()
        widget = FakeButton()

        self.assertTrue(VirtualKeyboard.emit_long_press_alternate(keyboard, widget, "`"))

        self.assertEqual(keyboard.emitted, [("`", False)])
        self.assertEqual(widget.labels, ["ё"])

    def test_return_false_and_emit_nothing_when_swipe_is_in_progress(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(swiping=True))
        widget = FakeButton()

        self.assertFalse(VirtualKeyboard.emit_long_press_alternate(keyboard, widget, "`"))

        self.assertEqual(keyboard.emitted, [])
        self.assertEqual(widget.labels, [])

    def test_return_false_and_emit_nothing_when_fire_runs_without_pending_press(self):
        keyboard = make_keyboard()
        keyboard.delay_source = 1

        result = VirtualKeyboard.fire_long_press(keyboard)

        self.assertFalse(result)
        self.assertEqual(keyboard.emitted, [])


class TouchLongPressTest(GlibPatchedTestCase):
    def begin(self, keyboard, sequence, widget, key):
        VirtualKeyboard.begin_touch_key(keyboard, sequence, widget, object(), key)

    def finish(self, keyboard, sequence, cancelled=False):
        VirtualKeyboard.finish_touch_key(keyboard, sequence, cancelled=cancelled)

    def test_return_no_emission_when_long_press_key_is_touched(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "T")

        self.assertEqual(keyboard.emitted, [])

    def test_return_main_key_on_finish_when_released_before_threshold(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "T")
        self.finish(keyboard, 1)

        self.assertEqual(keyboard.emitted, [("T", False)])
        self.assertEqual(self.glib.callbacks, {})

    def test_return_alternate_once_and_nothing_on_finish_when_held(self):
        keyboard = make_keyboard()
        widget = FakeButton()

        self.begin(keyboard, 1, widget, "T")
        self.glib.fire_all()
        self.finish(keyboard, 1)

        self.assertEqual(keyboard.emitted, [("`", False)])
        self.assertEqual(widget.labels, ["ё"])
        self.assertEqual(keyboard.label_refreshes, 2)
        self.assertEqual(self.glib.callbacks, {})

    def test_return_nothing_when_touch_is_cancelled_before_threshold(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "T")
        self.finish(keyboard, 1, cancelled=True)

        self.assertEqual(keyboard.emitted, [])

    def test_return_labels_restored_when_touch_is_cancelled_after_threshold(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "T")
        self.glib.fire_all()
        refreshes = keyboard.label_refreshes
        self.finish(keyboard, 1, cancelled=True)

        self.assertEqual(keyboard.emitted, [("`", False)])
        self.assertEqual(keyboard.label_refreshes, refreshes + 1)

    def test_return_key_on_touch_and_repeat_timer_when_key_has_no_alternate(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "A")
        self.glib.fire_all()

        self.assertEqual(keyboard.emitted, [("A", False)])
        self.assertEqual(len(self.glib.callbacks), 1)

    def test_return_alternate_with_shift_and_reset_modifiers_when_shift_is_latched(self):
        keyboard = make_keyboard()
        keyboard.modifiers["Shift_L"] = True

        self.begin(keyboard, 1, FakeButton(), "T")
        self.glib.fire_all()
        self.finish(keyboard, 1)

        self.assertEqual(keyboard.emitted, [("`", True)])
        self.assertFalse(keyboard.modifiers["Shift_L"])

    def test_return_no_press_or_release_in_backend_when_long_press_key_is_held(self):
        keyboard = make_keyboard()
        keyboard.backend = mock.Mock()

        self.begin(keyboard, 1, FakeButton(), "T")
        self.glib.fire_all()
        self.finish(keyboard, 1)

        keyboard.backend.press_key.assert_not_called()
        keyboard.backend.release_key.assert_not_called()

    def test_return_gesture_cancelled_and_alternate_emitted_when_held_still(self):
        keyboard = make_keyboard(gesture_controller=FakeGestureController(takes_press=True))
        keyboard.gesture_controller.active_gesture = None
        widget = FakeButton()

        self.begin(keyboard, 1, widget, "T")
        self.glib.fire_all()
        self.finish(keyboard, 1)

        self.assertEqual(keyboard.gesture_controller.cancelled, [widget])
        self.assertEqual(keyboard.emitted, [("`", False)])
        self.assertEqual(keyboard.gesture_controller.released, [])

    def test_return_gesture_release_only_when_swipe_is_in_progress_at_threshold(self):
        keyboard = make_keyboard(
            gesture_controller=FakeGestureController(takes_press=True, swiping=True)
        )
        keyboard.gesture_controller.active_gesture = None

        self.begin(keyboard, 1, FakeButton(), "T")
        self.glib.fire_all()
        self.finish(keyboard, 1)

        self.assertEqual(keyboard.emitted, [])
        self.assertEqual(keyboard.gesture_controller.released, ["T"])

    def test_return_false_when_fire_runs_for_finished_touch(self):
        keyboard = make_keyboard()

        self.assertFalse(VirtualKeyboard.fire_touch_long_press(keyboard, 99))

    def test_return_independent_alternates_when_two_long_press_keys_are_held(self):
        keyboard = make_keyboard()

        self.begin(keyboard, 1, FakeButton(), "T")
        self.begin(keyboard, 2, FakeButton(), "M")
        self.glib.fire_all()

        self.assertEqual(keyboard.emitted, [("`", False), ("]", False)])


class CancelKeyPressUnlessSwipeTest(unittest.TestCase):
    def make_controller(self, key_path_length, distance):
        controller = object.__new__(GestureTypingController)
        controller.gesture_key_pitch = 10.0
        controller._pending_gesture_points = []
        controller.schedule_gesture_feedback_clear = mock.Mock()
        controller.widget = object()
        controller.active_gesture = {
            "widget": controller.widget,
            "points": [],
            "key_path": ["a"] * key_path_length,
            "total_distance": distance,
        }
        return controller

    def test_return_true_and_drop_gesture_when_press_is_still_a_tap(self):
        controller = self.make_controller(1, 0.0)

        self.assertTrue(controller.cancel_key_press_unless_swipe(controller.widget))
        self.assertIsNone(controller.active_gesture)

    def test_return_false_and_keep_gesture_when_swipe_is_in_progress(self):
        controller = self.make_controller(4, 100.0)

        self.assertFalse(controller.cancel_key_press_unless_swipe(controller.widget))
        self.assertIsNotNone(controller.active_gesture)

    def test_return_true_when_no_gesture_is_active(self):
        controller = self.make_controller(1, 0.0)
        controller.active_gesture = None

        self.assertTrue(controller.cancel_key_press_unless_swipe(object()))

    def test_return_true_when_gesture_belongs_to_another_widget(self):
        controller = self.make_controller(4, 100.0)

        self.assertTrue(controller.cancel_key_press_unless_swipe(object()))
        self.assertIsNotNone(controller.active_gesture)


if __name__ == "__main__":
    unittest.main()
