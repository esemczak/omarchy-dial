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

    def test_short_press_is_one_click(self):
        self.g.press(0); self.g.tick(0.23); self.g.release(0.23)
        self.assertEqual(self.ev, [{"ev": "click"}])

    def test_hold_fires_while_held_and_release_is_silent(self):
        self.g.press(0); self.g.tick(0.29); self.assertEqual(self.ev, [])
        self.g.tick(0.3); self.assertEqual(self.ev, [{"ev": "hold"}])
        self.g.tick(1); self.g.release(1.2)
        self.assertEqual(self.ev, [{"ev": "hold"}])

    def test_late_tick_still_counts_as_hold(self):
        self.g.press(0); self.g.release(0.8)
        self.assertEqual(self.ev, [{"ev": "hold"}])

    def test_turn_during_press_cancels_neither(self):
        self.g.press(0); self.g.turn(2); self.g.release(0.2)
        self.assertEqual(self.ev, [{"ev": "turn", "d": 2}, {"ev": "click"}])

    def test_reset_drops_pending_press(self):
        self.g.press(0); self.g.reset(); self.g.tick(5); self.g.release(5)
        self.assertEqual(self.ev, [])


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.w = []; self.o = dial.Output(lambda *e: self.w.append(e))

    def test_clockwise_scrolls_down(self):
        self.o.scroll(2)
        self.assertEqual(self.w, [((REL, WHEEL, -2), (REL, WHEEL_HI, -240))])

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
        s = self.make(); s.start(0); self.w.clear(); s.scroll(1, 1)
        self.assertEqual(self.w[0], ((REL, WHEEL, -1), (REL, WHEEL_HI, -120)))
        self.assertEqual([e[0][:2] for e in self.w[1:]], [(REL, REL_X)] * 2)
        self.assertEqual(sum(e[0][2] for e in self.w[1:]), 0)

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
        self.assertEqual(dial.parse(b'{"cmd":"scroll","n":9999}'), ("scroll", 50))
        self.assertEqual(dial.parse(b'{"cmd":"key","name":"undo"}'), ("key", "undo"))
        self.assertEqual(dial.parse(b'{"cmd":"select-start"}'), ("select-start", None))


if __name__ == "__main__":
    unittest.main()
