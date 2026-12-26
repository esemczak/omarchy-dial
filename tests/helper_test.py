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

    def press(self, length, at=10):
        self.ev.clear(); self.g.reset(); self.g.press(at); self.g.release(at + length); return self.ev

    def test_recorded_light_presses_click(self):
        for length in (0.14, 0.15, 0.17, 0.23): self.assertEqual(self.press(length), [{"ev": "click", "n": 1}], length)

    def test_recorded_full_presses_push(self):
        for length in (0.39, 0.40, 0.44, 0.46, 0.57, 0.59, 0.67, 0.69, 0.78): self.assertEqual(self.press(length), [{"ev": "push"}], length)

    def test_hold_does_nothing(self):
        for length in (1.0, 1.02, 3.87, 60): self.assertEqual(self.press(length), [], length)

    def test_each_press_counts_once(self):
        self.g.press(0); self.g.release(0.15); self.g.release(0.5); self.g.press(0.9); self.g.release(1.05)
        self.assertEqual(self.ev, [{"ev": "click", "n": 1}, {"ev": "click", "n": 1}])

    def counts(self, *presses):
        self.ev.clear(); self.g.reset()
        for at, length in presses: self.g.press(at); self.g.release(at + length)
        return [e.get("n") for e in self.ev]

    def test_quick_light_presses_are_counted(self):
        self.assertEqual(self.counts((0, .1), (.3, .1), (.6, .1)), [1, 2, 3])
        self.assertEqual(self.counts((0, .1), (.6, .1)), [1, 1], "too far apart")

    def test_turning_or_a_full_press_restarts_the_count(self):
        self.assertEqual(self.counts((0, .1), (.2, .5), (.8, .1)), [1, None, 1])
        self.g.reset(); self.ev.clear(); self.g.press(0); self.g.release(.1); self.g.turn(1); self.g.press(.2); self.g.release(.3)
        self.assertEqual(self.ev[-1], {"ev": "click", "n": 1})

    def test_turn_passes_straight_through(self):
        self.g.turn(-1); self.g.press(0); self.g.turn(2); self.g.release(0.1)
        self.assertEqual(self.ev, [{"ev": "turn", "d": -1}, {"ev": "turn", "d": 2}, {"ev": "click", "n": 1}])

    def test_reset_drops_a_press(self):
        self.g.press(0); self.g.reset(); self.g.release(0.1); self.assertEqual(self.ev, [])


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

    def test_top_is_ctrl_home_and_jump_is_one_long_scroll(self):
        self.o.key("top"); self.assertEqual(self.w[1], ((KEY, dial.HOME, 1),)); self.w.clear()
        self.o.key("save"); self.assertEqual(self.w[1], ((KEY, dial.S, 1),)); self.w.clear()
        self.o.jump(1500); self.assertEqual(self.w, [((REL, WHEEL, -1500), (REL, WHEEL_HI, -180000))])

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
        self.assertEqual(dial.settings_report(360, False), bytes([1, 0x68, 0x01, 0, 0, 0, 0, 0]))
        self.assertEqual(dial.settings_report(12, True), bytes([1, 12, 0, 0, 3, 0, 0, 0]))
        self.assertEqual(dial.parse(b'{"cmd":"select-start"}'), ("select-start", None))


if __name__ == "__main__":
    unittest.main()
