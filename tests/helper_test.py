import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "helper"))
import dial
from dial import KEY, REL, LEFT, CTRL, SHIFT, Z, ZERO, REL_X, WHEEL, WHEEL_HI


class FakeClip:
    def __init__(self, text=""): self.text, self.copied, self.cleared = text, None, 0
    def clear(self): self.cleared += 1
    def read(self): return self.text
    def copy(self, text): self.copied = text


class GestureTest(unittest.TestCase):
    def setUp(self):
        self.ev = []; self.g = dial.Gestures(self.ev.append)

    def click(self, at, length=0.15):
        self.g.press(at); self.g.release(at + length)

    def test_single_click_waits_for_a_possible_second(self):
        self.click(0); self.g.tick(0.44); self.assertEqual(self.ev, [])
        self.g.tick(0.45); self.g.tick(1); self.assertEqual(self.ev, [{"ev": "click"}])

    def test_double_click_replaces_the_click(self):
        self.click(0); self.click(0.35); self.g.tick(2)
        self.assertEqual(self.ev, [{"ev": "double"}])

    def test_slow_full_presses_can_double_click(self):
        self.click(0, 0.78); self.click(1.0, 0.78); self.g.tick(5)
        self.assertEqual(self.ev, [{"ev": "double"}])

    def test_two_separate_clicks(self):
        self.click(0); self.click(1); self.g.tick(2)
        self.assertEqual(self.ev, [{"ev": "click"}] * 2)

    def test_late_tick_does_not_turn_two_clicks_into_a_double(self):
        self.click(0); self.g.press(0.6); self.assertEqual(self.ev, [{"ev": "click"}])

    def test_hold_does_nothing(self):
        self.g.press(0); self.g.tick(3); self.g.release(3); self.g.tick(9)
        self.assertEqual(self.ev, [])

    def test_turns_between_clicks_follow_the_click_or_are_dropped(self):
        self.click(0); self.g.turn(1); self.g.turn(1); self.assertEqual(self.ev, [])
        self.g.tick(1); self.assertEqual(self.ev, [{"ev": "click"}, {"ev": "turn", "d": 2}])
        self.ev.clear(); self.click(2); self.g.turn(1); self.click(2.3); self.g.tick(9)
        self.assertEqual(self.ev, [{"ev": "double"}])

    def test_turn_passes_straight_through_otherwise(self):
        self.g.turn(-1); self.assertEqual(self.ev, [{"ev": "turn", "d": -1}])

    def test_instant_click_does_not_wait_and_swallows_a_second(self):
        self.g.instant = True; self.click(0); self.assertEqual(self.ev, [{"ev": "click"}])
        self.g.instant = False; self.click(0.3); self.g.tick(2); self.assertEqual(self.ev, [{"ev": "click"}])
        self.click(3); self.g.tick(4); self.assertEqual(self.ev, [{"ev": "click"}] * 2)

    def test_reset_drops_everything_pending(self):
        self.click(0); self.g.turn(1); self.g.reset(); self.g.tick(5)
        self.g.press(6); self.g.reset(); self.g.release(6.1); self.g.tick(9)
        self.assertEqual(self.ev, [])


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.w = []; self.o = dial.Output(lambda *e: self.w.append(e))

    def test_clockwise_scrolls_down(self):
        self.o.scroll(240)
        self.assertEqual(self.w, [((REL, WHEEL_HI, -240), (REL, WHEEL, -2))])

    def test_fine_scroll_sends_a_whole_notch_only_when_one_adds_up(self):
        for _ in range(10): self.o.scroll(12)
        self.assertEqual(self.w[:9], [((REL, WHEEL_HI, -12),)] * 9)
        self.assertEqual(self.w[9], ((REL, WHEEL_HI, -12), (REL, WHEEL, -1)))

    def test_changing_direction_starts_a_new_notch(self):
        self.o.scroll(108); self.o.scroll(-12); self.o.scroll(108); self.o.scroll(12)
        self.assertEqual([e for g in self.w for e in g if e[1] == WHEEL], [(REL, WHEEL, -1)])

    def test_zoom_wraps_wheel_in_ctrl_and_clockwise_zooms_in(self):
        self.o.zoom(1)
        self.assertEqual(self.w, [((KEY, CTRL, 1),), ((REL, WHEEL, 1), (REL, WHEEL_HI, 120)), ((KEY, CTRL, 0),)])

    def test_undo_redo_and_reset_keys(self):
        self.o.key("undo")
        self.assertEqual(self.w, [((KEY, CTRL, 1),), ((KEY, Z, 1),), ((KEY, Z, 0),), ((KEY, CTRL, 0),)])
        self.w.clear(); self.o.key("redo")
        self.assertEqual(self.w, [((KEY, CTRL, 1),), ((KEY, SHIFT, 1),), ((KEY, Z, 1),), ((KEY, Z, 0),), ((KEY, SHIFT, 0),), ((KEY, CTRL, 0),)])
        self.w.clear(); self.o.key("zoom-reset")
        self.assertIn(((KEY, ZERO, 1),), self.w)

    def test_unknown_key_sends_nothing(self):
        self.o.key("rm"); self.assertEqual(self.w, [])

    def test_release_all_lifts_everything_held(self):
        self.o.button(True); self.w.clear(); self.o.release_all()
        self.assertEqual(self.w, [((KEY, LEFT, 0),)])
        self.w.clear(); self.o.release_all(); self.assertEqual(self.w, [])

    def test_failed_write_mid_combo_still_lifts_modifier(self):
        w = []
        def write(*e):
            if e[0][1] == Z and e[0][2] == 1: raise OSError("boom")
            w.append(e)
        o = dial.Output(write)
        with self.assertRaises(OSError): o.key("undo")
        self.assertEqual(w[-1], ((KEY, CTRL, 0),))


class SelectionTest(unittest.TestCase):
    def make(self, text="a\nb\nc"):
        self.w, self.ev = [], []; self.clip = FakeClip(text)
        self.out = dial.Output(lambda *e: self.w.append(e))
        return dial.Selection(self.out, self.clip, self.ev.append)

    def test_scroll_is_followed_by_a_nudge_there_and_back(self):
        s = self.make(); s.start(0); self.w.clear(); s.scroll(120, 1)
        self.assertEqual(self.w[0], ((REL, WHEEL_HI, -120), (REL, WHEEL, -1)))
        self.assertEqual([e[0][:2] for e in self.w[1:]], [(REL, REL_X)] * 2)
        self.assertEqual(sum(e[0][2] for e in self.w[1:]), 0)

    def test_fine_scroll_nudges_every_third_of_a_notch(self):
        s = self.make(); s.start(0); self.w.clear()
        for _ in range(8): s.scroll(12, 1)
        self.assertEqual(sum(1 for g in self.w if g[0][1] == REL_X), 4)

    def test_finish_nudges_then_releases_then_copies(self):
        s = self.make(); s.start(0); self.assertEqual(self.clip.cleared, 1); self.w.clear(); s.finish()
        self.assertEqual(self.w[-1], ((KEY, LEFT, 0),))
        self.assertEqual(self.w[0][0][:2], (REL, REL_X))
        self.assertEqual(self.clip.copied, "a\nb\nc")
        self.assertEqual(self.ev, [{"ev": "copied", "lines": 3}])

    def test_nothing_selected_leaves_clipboard_alone(self):
        s = self.make(""); s.start(0); s.finish()
        self.assertIsNone(self.clip.copied); self.assertEqual(self.ev, [{"ev": "empty"}])

    def test_cancel_releases_without_copying(self):
        s = self.make(); s.start(0); s.cancel()
        self.assertEqual(self.w[-1], ((KEY, LEFT, 0),)); self.assertIsNone(self.clip.copied)
        self.assertFalse(s.active)

    def test_expires_after_120s_without_dial_input(self):
        s = self.make(); s.start(0); s.scroll(1, 100); s.expire(219); self.assertTrue(s.active)
        s.expire(220); self.assertFalse(s.active)
        self.assertEqual(self.w[-1], ((KEY, LEFT, 0),)); self.assertIsNone(self.clip.copied)
        self.assertEqual(self.ev, [{"ev": "released"}])

    def test_commands_without_a_selection_do_nothing(self):
        s = self.make(); s.scroll(1, 0); s.finish(); s.cancel(); s.expire(999)
        self.assertEqual((self.w, self.ev), ([], []))


class CommandTest(unittest.TestCase):
    def test_bad_lines_are_ignored_and_amounts_bounded(self):
        for line in (b"nope", b"[]", b'{"cmd":"scroll"}', b'{"cmd":"scroll","n":"x"}', b'{"cmd":"scroll","n":true}', b'{"cmd":"what"}'):
            self.assertIsNone(dial.parse(line), line)
        self.assertEqual(dial.parse(b'{"cmd":"scroll","n":9999}'), ("scroll", 400))
        self.assertEqual(dial.parse(b'{"cmd":"key","name":"undo"}'), ("key", "undo"))
        self.assertEqual(dial.parse(b'{"cmd":"steps","n":360}'), ("steps", 360))
        self.assertEqual(dial.settings_report(360, False), bytes([1, 0x68, 0x01, 0, 2, 0, 0, 0]))
        self.assertEqual(dial.settings_report(12, True), bytes([1, 12, 0, 0, 3, 0, 0, 0]))
        self.assertEqual(dial.parse(b'{"cmd":"select-start"}'), ("select-start", None))


if __name__ == "__main__":
    unittest.main()
