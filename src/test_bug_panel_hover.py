"""Bug 复现：鼠标未悬停"设置"时，面板不应因进入隐形面板区域而浮出。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import PhigrosNote as app


class TestPanelHoverBug(unittest.TestCase):
    def state(self):
        return {"pinned": False, "hide_at": 0.0}

    def test_hidden_panel_region_must_not_pop(self):
        mouse = (200, 220)  # 在隐形面板矩形内，但不在"设置"按钮上
        self.assertFalse(app.SETTINGS_BTN.collidepoint(mouse))
        self.assertTrue(app.get_panel_rect().collidepoint(mouse))
        self.assertFalse(app.is_panel_visible(self.state(), mouse, 10.0),
                         "BUG: 鼠标未到设置按钮，面板却已浮出")

    def test_settings_hover_still_pops(self):
        mouse = app.SETTINGS_BTN.center
        self.assertTrue(app.is_panel_visible(self.state(), mouse, 10.0))

    def test_pinned_always_visible(self):
        s = self.state()
        s["pinned"] = True
        self.assertTrue(app.is_panel_visible(s, (1200, 800), 10.0))

    def test_visible_panel_keeps_alive_during_grace(self):
        s = self.state()
        s["hide_at"] = 10.25
        self.assertTrue(app.is_panel_visible(s, (200, 220), 10.1))

    def test_panel_hides_after_grace_expires(self):
        s = self.state()
        s["hide_at"] = 10.25
        self.assertFalse(app.is_panel_visible(s, (200, 220), 10.4))


if __name__ == "__main__":
    unittest.main(verbosity=2)
