"""Regression checks for controls, particle motion and reusable render assets."""

import os
import ctypes
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import christmas as app
from window_placement import choose_launcher_rect


class AnimationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.pg.display.init()
        app.pg.font.init()
        app.pg.display.set_mode((app.W, app.H))
        cls.scene = app.WinterNight()
        cls.canvas = app.pg.Surface((app.W, app.H))

    @classmethod
    def tearDownClass(cls):
        app.pg.quit()

    def setUp(self):
        self.scene.restart()
        self.scene.auto_fireworks = True
        self.scene.firework_level = 2
        self.scene.set_snow(1)

    def test_manual_launch_survives_auto_toggle(self):
        scene = self.scene
        scene.toggle_fireworks()
        for _ in range(60):
            scene.update(1 / 6)
        self.assertFalse(scene.fireworks)
        scene.burst(240, 260, launch=False)
        self.assertEqual(len(scene.fireworks), 1)
        for _ in range(30):
            scene.update(1 / 6)
        self.assertFalse(scene.fireworks)
        scene.toggle_fireworks()
        scene.update(1 / 60)
        self.assertEqual(len(scene.fireworks), 1)
        active = scene.fireworks[0]
        scene.toggle_fireworks()
        self.assertIn(active, scene.fireworks)  # Switching off does not erase a burst.

    def test_shortcuts_follow_physical_keys_in_russian_layout(self):
        for scancode, key in ((app.pg.KSCAN_A, app.pg.K_a), (app.pg.KSCAN_H, app.pg.K_h),
                              (app.pg.KSCAN_R, app.pg.K_r), (app.pg.KSCAN_F, app.pg.K_f),
                              (app.pg.KSCAN_RIGHTBRACKET, app.pg.K_RIGHTBRACKET)):
            event = app.pg.event.Event(app.pg.KEYDOWN, key=0, scancode=scancode, unicode="ф")
            self.assertEqual(app.control_key(event), key)

    def test_replay_reuses_assets_and_preserves_intensities(self):
        scene = self.scene
        assets = (scene.tree, scene.gifts, scene.background, scene.firework_pool)
        scene.set_snow(2.5)
        scene.change_fireworks(3)
        scene.auto_fireworks = False
        scene.burst(240, 260, False)
        scene.restart()
        for before, after in zip(assets, (scene.tree, scene.gifts, scene.background, scene.firework_pool)):
            self.assertIs(before, after)
        self.assertEqual((scene.time, scene.snow_level, scene.firework_level), (0, 2.5, 5))
        self.assertFalse(scene.auto_fireworks)
        self.assertFalse(scene.fireworks)

    def test_snow_increase_adds_density_and_larger_foreground_flakes(self):
        scene = self.scene
        scene.set_snow(1)
        normal = scene.snow_layers[2][0][0].get_size()
        scene.set_snow(2.5)
        large = scene.snow_layers[2][0][0].get_size()
        self.assertGreater(large[1], normal[1])
        self.assertEqual(scene.set_snow(99), 2.5)
        self.assertEqual(scene.set_snow(-1), 0)

    def test_sparks_disperse_and_fall(self):
        scene = self.scene
        scene.auto_fireworks = False
        scene.burst(640, 200, False)
        firework = scene.fireworks[0]
        firework.update(0.25)
        firework.draw(self.canvas, scene.ink)
        early = [particle[6][0].center for particle in firework.particles]
        firework.update(1.1)
        firework.draw(self.canvas, scene.ink)
        late = [particle[6][0].center for particle in firework.particles]
        self.assertGreater(max(x for x, _ in late) - min(x for x, _ in late),
                           (max(x for x, _ in early) - min(x for x, _ in early)) * 2)
        self.assertGreater(sum(y for _, y in late) / len(late),
                           sum(y for _, y in early) / len(early) + 25)
        self.assertGreater(len(set(late)), 500)

    def test_long_animation_does_not_render_new_fonts_or_grow_pool(self):
        scene = self.scene
        scene.set_snow(2.5)
        scene.change_fireworks(3)
        initial_glyphs = len(scene.ink.glyphs)
        with patch.object(scene.ink, "font", side_effect=AssertionError("Font rendered during animation")):
            for _ in range(420):  # Seventy simulated seconds, including two finales.
                scene.update(1 / 6)
                scene.draw(self.canvas)
        self.assertEqual(len(scene.ink.glyphs), initial_glyphs)
        self.assertEqual(len(scene.firework_pool), 12)
        self.assertLessEqual(len(scene.fireworks), 12)
        self.assertEqual(len(set(map(id, scene.fireworks))), len(scene.fireworks))
        self.assertTrue(all(-30 <= f.x < app.W + 30 and -15 <= f.y <= app.H + 15 for f in scene.snow))


class MonitorResizeTests(unittest.TestCase):
    def presenter(self, position, size=(900, 675)):
        presenter = app.Presenter.__new__(app.Presenter)
        presenter.window = SimpleNamespace(position=position, size=size)
        presenter.windowed_size = size
        presenter.fullscreen = False
        presenter.texture = object()
        return presenter

    def test_resize_stays_on_secondary_displays_in_all_directions(self):
        for bounds in (app.pg.Rect(1920, 0, 2560, 1440),
                       app.pg.Rect(-2560, 0, 2560, 1440),
                       app.pg.Rect(0, -1440, 2560, 1440)):
            with self.subTest(bounds=bounds):
                presenter = self.presenter((bounds.x + 400, bounds.y + 250))
                center = app.pg.Rect(presenter.window.position, presenter.size).center
                texture = presenter.texture
                with patch.object(app, "display_usable_bounds", return_value=bounds), \
                     patch.object(app.pg.display, "get_desktop_sizes", side_effect=AssertionError("Used primary display")):
                    presenter.resize_window(1.15)
                    actual = app.pg.Rect(presenter.window.position, presenter.size)
                    self.assertEqual(actual.center, center)
                    self.assertTrue(app.window_resize_area(bounds).contains(actual))
                    presenter.reset_window_size()
                    actual = app.pg.Rect(presenter.window.position, presenter.size)
                    self.assertTrue(app.window_resize_area(bounds).contains(actual))
                    self.assertEqual(presenter.size, app.DEFAULT_WINDOW_SIZE)
                    self.assertIs(presenter.texture, texture)

    def test_large_window_is_clamped_to_current_monitor_not_primary(self):
        bounds = app.pg.Rect(-1920, -300, 1920, 1080)
        presenter = self.presenter((-980, 100))
        with patch.object(app, "display_usable_bounds", return_value=bounds):
            presenter.set_window_size((3000, 2250))
        actual = app.pg.Rect(presenter.window.position, presenter.size)
        self.assertTrue(app.window_resize_area(bounds).contains(actual))
        self.assertLess(actual.right, 0)
        self.assertAlmostEqual(actual.w / actual.h, 4 / 3, places=2)

    def test_unavailable_monitor_geometry_does_not_teleport_window(self):
        presenter = self.presenter((-2000, -1000))
        center = app.pg.Rect(presenter.window.position, presenter.size).center
        with patch.object(app, "display_usable_bounds", return_value=None), \
             patch.object(app.pg.display, "get_desktop_sizes", side_effect=AssertionError("Used primary display")):
            presenter.resize_window(1.15)
        self.assertEqual(app.pg.Rect(presenter.window.position, presenter.size).center, center)


class LaunchMonitorTests(unittest.TestCase):
    def window(self, pid, rect, layer=0):
        return {"kCGWindowOwnerPID": pid, "kCGWindowLayer": layer,
                "kCGWindowBounds": dict(zip(("X", "Y", "Width", "Height"), rect))}

    def test_terminal_ancestor_is_used_even_with_another_app_in_front(self):
        windows = [self.window(900, (20, 30, 1000, 700)),
                   self.window(123, (-1800, 100, 1000, 700))]
        self.assertEqual(choose_launcher_rect(windows, {123, 456}), (-1800, 100, 1000, 700))

    def test_frontmost_terminal_window_is_chosen_among_multiple_windows(self):
        windows = [self.window(123, (-913, -1152, 2752, 68)),
                   self.window(123, (2100, 100, 1100, 700)),
                   self.window(123, (100, 100, 900, 700))]
        self.assertEqual(choose_launcher_rect(windows, {123}), (2100, 100, 1100, 700))

    def test_front_window_fallback_ignores_panels(self):
        windows = [self.window(50, (0, 0, 1920, 30), layer=25),
                   self.window(60, (100, -1300, 1100, 800))]
        self.assertEqual(choose_launcher_rect(windows, set()), (100, -1300, 1100, 800))
        self.assertIsNone(choose_launcher_rect([], set()))

    def test_launcher_window_selects_secondary_monitor_before_creation(self):
        monitors = [app.pg.Rect(0, 0, 1920, 1080), app.pg.Rect(-2560, -200, 2560, 1440),
                    app.pg.Rect(0, -1440, 2560, 1440)]

        def get_bounds(index, pointer):
            rect = ctypes.cast(pointer, ctypes.POINTER(app._SDLRect)).contents
            rect.x, rect.y, rect.w, rect.h = monitors[index]
            return 0

        library = SimpleNamespace(SDL_GetNumVideoDisplays=lambda: len(monitors),
                                  SDL_GetDisplayBounds=get_bounds)
        for expected, launch in ((1, (-2300, 100, 1200, 800)), (2, (400, -1300, 1200, 800)),
                                 (0, (100, 100, 1000, 700))):
            with self.subTest(display=expected), patch.object(app, "_sdl_video_api", return_value=library), \
                 patch.object(app, "display_usable_bounds", side_effect=lambda window=None, display_index=0: monitors[display_index]):
                index, bounds = app.startup_display(launch)
                self.assertEqual(index, expected)
                self.assertEqual(bounds, monitors[expected])


if __name__ == "__main__":
    unittest.main()
