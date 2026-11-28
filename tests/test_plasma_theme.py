import unittest
from types import SimpleNamespace

from vboard.constants import COLOR_CHOICES, PLASMA_BACKGROUND_PRESET
from vboard.window import VirtualKeyboard


def render_css(style_variant):
    loaded = []
    window = SimpleNamespace(
        style_variant=style_variant,
        bg_color="0,0,0",
        text_color="white",
        opacity="0.90",
        dock_active=False,
        suggestion_font_size=14,
        css_provider=SimpleNamespace(load_from_data=loaded.append),
        get_screen=lambda: None,
        _css_provider_registered=False,
    )
    VirtualKeyboard.apply_css(window)
    return loaded[0].decode("utf-8")


class PlasmaThemeTest(unittest.TestCase):
    def test_return_breeze_colors_and_radius_when_variant_is_plasma(self):
        css = render_css("plasma")

        self.assertIn("background-color: rgb(36, 39, 44)", css)
        self.assertIn("background-color: rgb(47, 51, 57)", css)
        self.assertIn("background-color: rgb(28, 30, 34)", css)
        self.assertIn("color: rgb(241, 241, 242)", css)
        self.assertIn("border-radius: 5px", css)

    def test_return_flat_keys_when_variant_is_plasma(self):
        css = render_css("plasma")

        self.assertNotIn("linear-gradient", css)
        self.assertNotIn("inset", css)

    def test_return_accent_for_latched_modifiers_when_variant_is_plasma(self):
        css = render_css("plasma")

        self.assertIn("#vboard-main #grid button.active-modifier,", css)
        self.assertIn("#vboard-main #grid button.active-command-modifier {", css)
        self.assertIn("rgba(86, 159, 204, 0.3)", css)
        self.assertIn("color: rgb(86, 159, 204)", css)

    def test_return_plasma_option_when_color_choices_are_listed(self):
        self.assertIn(("Plasma Breeze Dark", PLASMA_BACKGROUND_PRESET), COLOR_CHOICES)

    def test_return_classic_css_when_variant_is_unknown(self):
        css = render_css("no-such-variant")

        self.assertNotIn("rgb(47, 51, 57)", css)
        self.assertIn("rgba(0,0,0, 0.90)", css)


if __name__ == "__main__":
    unittest.main()
