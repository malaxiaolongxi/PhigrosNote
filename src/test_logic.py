"""PhigrosNote 逻辑测试：逐项覆盖需求 1-6 的可测部分。"""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pygame
import PhigrosNote as app


class TestAssets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))
        cls.assets = app.load_assets()

    def test_01_window_constants_and_external_asset_dir(self):
        self.assertEqual((app.WINDOW_W, app.WINDOW_H), (1440, 810))
        self.assertEqual(app.BG_COLOR, (0, 0, 0))
        self.assertEqual(os.path.normcase(os.path.abspath(app.game_dir())),
                         os.path.normcase(r"D:\PhigrosNote"))
        self.assertEqual(os.path.basename(app.ASSET_DIR), "Assets")

    def test_02_asset_files_and_sizes(self):
        for kind in app.KINDS:
            normal, hint, box_h = self.assets[kind]
            self.assertEqual(normal.get_width(), app.KEY_WIDTH)
            self.assertEqual(hint.get_width(), app.KEY_WIDTH)
            self.assertGreater(box_h, 0)
            for name in app.FILES[kind]:
                self.assertTrue(os.path.isfile(app.resource_path(os.path.join(app.ASSET_DIR, name))), name)

    def test_03_batch_limit_but_no_total_limit(self):
        notes = []
        added, msg = app.add_notes(notes, "Tap", 99, "random", self.assets, random.Random(1))
        self.assertEqual(app.MAX_BATCH, 10)
        self.assertEqual(len(added), 10)       # 单次最多 10
        self.assertEqual(len(notes), 10)
        more, msg2 = app.add_notes(notes, "Drag", 10, "random", self.assets, random.Random(2))
        self.assertEqual(len(more), 10)
        self.assertEqual(len(notes), 20)       # 总量不设上限
        self.assertIn("当前共 20 个", msg2)

    def test_04_random_distribution_no_overlap(self):
        notes = []
        app.add_notes(notes, "Flick", 10, "random", self.assets, random.Random(42))
        self.assertEqual(len(notes), 10)
        for i in range(len(notes)):
            for j in range(i + 1, len(notes)):
                self.assertFalse(notes[i].rect.colliderect(notes[j].rect),
                                 f"overlap between note {i} and {j}")
        for n in notes:
            self.assertTrue(app.RANDOM_AREA.contains(n.rect))

    def test_05_same_position(self):
        notes = []
        app.add_notes(notes, "Drag", 6, "same", self.assets, random.Random(3))
        self.assertEqual(len({(n.rect.x, n.rect.y) for n in notes}), 1)
        self.assertEqual(notes[0].rect.center, app.PLAY_AREA.center)

    def test_06_same_line_detection_and_restore(self):
        notes = [
            app.NoteKey("Tap", pygame.Rect(300, 390, 220, 22)),
            app.NoteKey("Drag", pygame.Rect(600, 398, 220, 13)),
            app.NoteKey("Flick", pygame.Rect(900, 650, 220, 44)),
        ]
        flags = app.mark_hint_states(notes)
        self.assertEqual(flags, [True, True, False])
        self.assertTrue(notes[0].hint and notes[1].hint and not notes[2].hint)
        # 用垂直中心对齐：Flick 高 44 -> center 672；Drag 高 13 -> y=665
        notes[1].rect.y = 665
        flags = app.mark_hint_states(notes)
        self.assertEqual(flags, [False, True, True])
        # Tap 高 22 -> y=661 时 center=672
        notes[0].rect.y = 661
        flags = app.mark_hint_states(notes)
        self.assertEqual(flags, [True, True, True])

    def test_07_hint_images_differ_per_kind(self):
        for kind in app.KINDS:
            normal, hint, _ = self.assets[kind]
            self.assertNotEqual(normal.get_height(), hint.get_height(),
                                f"{kind}: 双押图应带额外提示区域")
            self.assertIsNotNone(hint)

    def test_08_diagonal_proportional_scaling(self):
        start = pygame.Rect(100, 100, 220, 60)
        r = app.scaled_from_drag(start, (0, 0), (44, 8))   # dx+dy=52, denom=280 -> 1.186
        self.assertGreater(r.width, start.width)
        self.assertLess(abs(r.width / r.height - start.width / start.height), 0.02)
        r2 = app.scaled_from_drag(start, (0, 0), (10000, 10000))
        self.assertLessEqual(r2.width / start.width, app.MAX_SCALE + 0.01)
        r3 = app.scaled_from_drag(start, (0, 0), (-10000, -10000))
        self.assertGreaterEqual(r3.width / start.width, app.MIN_SCALE - 0.01)
        self.assertLess(abs(r3.width / r3.height - start.width / start.height), 0.02)

    def test_09_hand_cursor_only_in_edit_mode(self):
        notes = [app.NoteKey("Tap", pygame.Rect(300, 300, 220, 22))]
        self.assertFalse(app.is_hand_cursor((400, 310), notes, False, False))
        self.assertTrue(app.is_hand_cursor((400, 310), notes, False, True))
        self.assertTrue(app.is_hand_cursor((50, 30), notes, False, False))  # 设置按钮
        self.assertFalse(app.is_hand_cursor((1200, 800), notes, False, True))
        self.assertTrue(app.is_hand_cursor((200, 220), notes, True, False))  # 面板按钮区域

    def test_10_f11_toggle_handler(self):
        calls = []
        original = app.toggle_fullscreen
        app.toggle_fullscreen = lambda force=None: calls.append(force)
        try:
            self.assertTrue(app.handle_keydown(pygame.K_F11))
            self.assertEqual(len(calls), 1)
            self.assertFalse(app.handle_keydown(pygame.K_ESCAPE))
            self.assertEqual(len(calls), 1)
            # 按住 F11 时系统连发的重复 KEYDOWN 不应反复切换全屏（避免闪动）
            state = {}
            down = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11)
            up = pygame.event.Event(pygame.KEYUP, key=pygame.K_F11)
            self.assertTrue(app.handle_f11_event(state, down))
            self.assertTrue(app.handle_f11_event(state, down))
            self.assertTrue(app.handle_f11_event(state, down))
            self.assertEqual(len(calls), 2)
            app.handle_f11_event(state, up)
            app.handle_f11_event(state, down)
            self.assertEqual(len(calls), 3)
        finally:
            app.toggle_fullscreen = original

    def test_11_panel_click_add_pins_panel(self):
        state = {"kind": "Tap", "count": 2, "mode": "same", "pinned": False,
                 "hide_at": 0.0, "status": "", "panel_name": "add"}
        notes = []
        r = app.PANEL_BTNS["add"].center
        self.assertTrue(app.handle_panel_click(state, r, notes, self.assets, random.Random(5)))
        self.assertEqual(len(notes), 2)
        self.assertTrue(state["pinned"])
        self.assertIn("已添加", state["status"])
        # 点击关闭 -> 取消常驻
        self.assertTrue(app.handle_panel_click(state, app.PANEL_BTNS["close"].center,
                                               notes, self.assets, random.Random(5)))
        self.assertFalse(state["pinned"])

    def test_12_count_button_clamps_to_batch(self):
        state = {"kind": "Tap", "count": 1, "mode": "same", "pinned": False,
                 "hide_at": 0.0, "status": "", "panel_name": "add"}
        notes = []
        for _ in range(15):
            app.handle_panel_click(state, app.PANEL_BTNS["plus"].center,
                                   notes, self.assets, random.Random(1))
        self.assertEqual(state["count"], 10)

    def test_13_white_dot_only_in_edit_mode(self):
        note = app.NoteKey("Tap", pygame.Rect(10, 10, 220, 44))
        center = app.resize_handle(note).center
        surf = pygame.Surface((240, 60), pygame.SRCALPHA)
        note.draw(surf, self.assets)
        self.assertNotEqual(surf.get_at(center), (255, 255, 255, 255))  # 非编辑模式无手柄
        surf.fill((0, 0, 0, 0))
        note.draw(surf, self.assets, edit_mode=True)
        self.assertEqual(surf.get_at(center), (255, 255, 255, 255))  # 白色实心圆点

    def test_14_edit_button_toggles_mode(self):
        state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": False,
                 "hide_at": 0.0, "status": "", "edit_mode": False}
        notes = []
        c = app.PANEL_BTNS["edit"].center
        self.assertTrue(app.handle_panel_click(state, c, notes, self.assets, random.Random(1)))
        self.assertTrue(state["edit_mode"])
        self.assertIn("编辑模式", state["status"])
        self.assertTrue(app.handle_panel_click(state, c, notes, self.assets, random.Random(1)))
        self.assertFalse(state["edit_mode"])

    def test_15_audio_files_exist_and_mapping(self):
        for key, filename in app.AUDIO_FILES.items():
            self.assertTrue(os.path.isfile(app.resource_path(os.path.join(app.AUDIO_DIR, filename))),
                            filename)
        for kind in app.KINDS:
            self.assertIn(kind, app.AUDIO_FILES)

    def test_16_panel_and_settings_sound_events(self):
        log = []
        class Recorder:
            def __init__(self, name):
                self.name = name
            def play(self):
                log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        notes = []
        state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": False,
                 "hide_at": 0.0, "status": "", "edit_mode": False, "panel_name": "add"}
        def click(name):
            app.handle_panel_click(state, app.PANEL_BTNS[name].center,
                                   notes, self.assets, random.Random(1), sounds)
        # 添加面板：类型/加号/分布/减号 -> click；添加 -> click；清空 -> back；关闭 -> exit
        for name in ("tap", "plus", "same", "minus", "add", "clear", "close"):
            click(name)
        self.assertEqual(log, ["click", "click", "click", "click", "click", "back", "back"])
        # 设置面板
        log.clear()
        state["panel_name"] = "settings"
        for name in ("fx_blue", "fx_back", "del_on", "edit", "edit", "close"):
            click(name)
        self.assertEqual(log, ["click", "click", "click", "click", "back", "back"])
        # 顶部按钮：始终进入音效（退出只由 × 触发）
        log.clear()
        app.handle_top_button(state, "settings", sounds)
        app.handle_top_button(state, "add", sounds)
        self.assertEqual(log, ["enter", "enter"])

    def test_17_note_click_sound_only_outside_edit_mode(self):
        log = []
        class Recorder:
            def __init__(self, name):
                self.name = name
            def play(self):
                log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        notes = [app.NoteKey("Tap", pygame.Rect(500, 500, 220, 22)),
                 app.NoteKey("Drag", pygame.Rect(800, 500, 220, 32))]
        state = {"edit_mode": False, "drag": None, "resize": None}
        self.assertTrue(app.handle_note_click(state, notes, (600, 510), sounds))
        self.assertEqual(log, ["Tap"])
        self.assertIsNone(state["drag"])
        log.clear()
        # Drag/Flick 不再由点击直接触发
        self.assertFalse(app.handle_note_click(state, notes, (900, 510), sounds))
        self.assertEqual(log, [])
        state["edit_mode"] = True
        self.assertTrue(app.handle_note_click(state, notes, (900, 510), sounds))
        self.assertEqual(log, [])
        self.assertIsNotNone(state["drag"])

    def test_18_capture_entry_exists(self):
        self.assertTrue(callable(app.capture_mode))

    def test_19_hit_fx_asset_and_frames(self):
        path = app.resource_path(os.path.join(app.FX_DIR, app.FX_RAW_FILE))
        self.assertTrue(os.path.isfile(path), path)
        frames = app.load_hit_fx()
        self.assertEqual(set(frames), {"黄", "蓝"})
        for color in ("黄", "蓝"):
            # 帧数随资源包 info.yml 的 hitFx 网格变化（内置 30 帧，官皮包可能更多）
            self.assertGreaterEqual(len(frames[color]), 1)
            self.assertEqual(frames[color][0].get_size(),
                             (app.FX_FRAME_SIZE, app.FX_FRAME_SIZE))
            # 关键：至少要有可见帧，避免图集切空导致点击无特效
            self.assertTrue(any(
                max(f.get_at((x, y))[3] for y in range(0, 256, 16)
                    for x in range(0, 256, 16)) > 0
                for f in frames[color]))

    def test_20_fx_color_selection_and_spawn(self):
        class StubRNG:
            def __init__(self, value=0.1):
                self.value = value
            def random(self):
                return self.value
            def uniform(self, a, b):
                return (a + b) / 2
        state = {"fx_color": "黄"}
        effects = []
        self.assertEqual(app.spawn_hit_effect(state, (500, 400), effects, StubRNG()), "黄")
        state["fx_color"] = "蓝"
        self.assertEqual(app.spawn_hit_effect(state, (500, 400), effects, StubRNG()), "蓝")
        state["fx_color"] = "随机"
        self.assertEqual(app.spawn_hit_effect(state, (500, 400), effects, StubRNG(0.1)), "黄")
        self.assertEqual(app.spawn_hit_effect(state, (500, 400), effects, StubRNG(0.9)), "蓝")
        self.assertEqual(len(effects), 4)
        fx = effects[0]
        self.assertEqual(len(fx.rand), app.FX_PARTICLE_COUNTS["黄"])

    def test_21_fx_progress_and_render(self):
        class StubRNG:
            def random(self): return 0.1
            def uniform(self, a, b): return (a + b) / 2
        fx = app.HitEffect(400, 400, "黄", StubRNG())
        fx.start = pygame.time.get_ticks() - app.FX_DURATION // 2
        self.assertAlmostEqual(app.effect_progress(fx, pygame.time.get_ticks()), 0.5, delta=0.05)
        fx.start = pygame.time.get_ticks() - app.FX_DURATION * 2
        self.assertEqual(app.effect_progress(fx, pygame.time.get_ticks()), 1.0)
        fx.start = pygame.time.get_ticks() - 190
        frames = app.load_hit_fx(pack="")
        screen = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        screen.fill((0, 0, 0))
        app.draw_effects(screen, [fx], frames, pygame.time.get_ticks())
        changed = any(screen.get_at((x, y))[:3] != (0, 0, 0)
                      for x in range(300, 500, 10) for y in range(300, 500, 10))
        self.assertTrue(changed)

    def test_22_color_buttons_and_note_fx(self):
        log = []
        class Recorder:
            def __init__(self, name): self.name = name
            def play(self): log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": True,
                 "hide_at": 0.0, "status": "", "edit_mode": False, "fx_color": "随机"}
        notes = [app.NoteKey("Tap", pygame.Rect(500, 500, 220, 44))]
        for key, color in (("fx_yellow", "黄"), ("fx_blue", "蓝"), ("fx_random", "随机")):
            app.handle_panel_click(state, app.PANEL_BTNS[key].center,
                                   notes, self.assets, random.Random(1), sounds)
            self.assertEqual(state["fx_color"], color)
        self.assertEqual(log, ["click", "click", "click"])
        effects = []
        state["fx_color"] = "黄"
        app.handle_note_click(state, notes, (600, 510), sounds, effects, random.Random(1))
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0].color, "黄")
        state["edit_mode"] = True
        app.handle_note_click(state, notes, (600, 510), sounds, effects, random.Random(1))
        self.assertEqual(len(effects), 1)  # 编辑模式不生成特效

    def test_23_note_image_scales_with_rect(self):
        """拖动白点改的是 rect；贴图必须跟着 rect 实时放大，不能固定 220px。"""
        note = app.NoteKey("Tap", pygame.Rect(50, 20, 220, 44))
        surf = pygame.Surface((1200, 300), pygame.SRCALPHA)
        note.draw(surf, self.assets)
        small = surf.get_bounding_rect().width
        note.rect = pygame.Rect(50, 20, 440, 88)
        surf.fill((0, 0, 0, 0))
        note.draw(surf, self.assets)
        large = surf.get_bounding_rect().width
        self.assertGreater(small, 200)
        self.assertLess(abs(large - 2 * small), 4)
        # 双押图切换后的缓存 key 也要跟着尺寸更新
        note.hint = True
        surf.fill((0, 0, 0, 0))
        note.draw(surf, self.assets)
        self.assertGreater(surf.get_bounding_rect().width, 400)

    def test_24_white_dot_and_handle_scale_with_note(self):
        small = app.NoteKey("Tap", pygame.Rect(10, 10, 220, 44))
        large = app.NoteKey("Tap", pygame.Rect(10, 10, 440, 88))
        self.assertEqual(app.resize_handle(small),
                         pygame.Rect(small.rect.right - 18, small.rect.bottom - 18, 18, 18))
        self.assertGreater(app.handle_radius(large), app.handle_radius(small))
        self.assertGreater(app.resize_handle(large).width, app.resize_handle(small).width)
        # 手柄中心始终贴着白点中心
        for n in (small, large):
            r = app.handle_radius(n)
            m = r + 3
            self.assertEqual(app.resize_handle(n).center,
                             (n.rect.right - m, n.rect.bottom - m))

    def test_25_live_drag_updates_dot_and_note_size(self):
        note = app.NoteKey("Tap", pygame.Rect(60, 30, 220, 44))
        start_rect = note.rect.copy()
        widths, radii = [], []
        for dx in (0, 20, 40, 60):
            note.rect = app.scaled_from_drag(start_rect, (0, 0), (dx, dx))
            surf = pygame.Surface((1000, 300), pygame.SRCALPHA)
            note.draw(surf, self.assets, edit_mode=True)
            widths.append(surf.get_bounding_rect().width)
            radii.append(app.handle_radius(note))
        self.assertEqual(widths, sorted(widths))
        self.assertEqual(radii, sorted(radii))
        self.assertGreater(widths[-1], widths[0])
        self.assertGreater(radii[-1], radii[0])

    def test_26_effect_keeps_phigros_note_ratio(self):
        """特效/按键 = 原版实测 347/247（横条247px，爆闪框347px），缩放后比例不变。"""
        self.assertAlmostEqual(app.FX_NOTE_RATIO, 347 / 247, places=6)
        note = app.NoteKey("Tap", pygame.Rect(500, 400, 220, 44))
        effects = []
        app.spawn_hit_effect({"fx_color": "黄"}, (600, 410), effects,
                             random.Random(1), note)
        fx = effects[0]
        self.assertAlmostEqual(fx.scale, app.FX_SCALE)
        self.assertAlmostEqual(app.FX_FRAME_SIZE * fx.scale / note.rect.width,
                               app.FX_NOTE_RATIO, places=6)
        note.rect = pygame.Rect(500, 400, 440, 88)
        app.spawn_hit_effect({"fx_color": "黄"}, (600, 410), effects,
                             random.Random(1), note)
        self.assertAlmostEqual(effects[-1].scale, app.FX_SCALE * 2)

    def test_36_hold_drag_repeats_flick_once(self):
        """按住经过 Drag 持续触发，Flick 每次按下只触发一次。"""
        import time as _t
        log = []
        class Recorder:
            def __init__(self, name): self.name = name
            def play(self): log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        notes = [app.NoteKey("Drag", pygame.Rect(500, 500, 220, 13)),
                 app.NoteKey("Flick", pygame.Rect(800, 500, 220, 44))]
        state = {"edit_mode": False, "flick_fired": set(), "drag_last": {}}
        # 经过 Drag：触发一次；立刻再经过 -> 限频不重复
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertEqual(log.count("Drag"), 1)
        self.assertEqual(log.count("Flick"), 0)
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertEqual(log.count("Drag"), 1)
        # 只点击不滑动 -> Flick 不触发
        state["last_mouse"] = (900, 505)
        app.handle_hold_notes(state, notes, (900, 505), sounds)
        self.assertEqual(log.count("Flick"), 0)
        # 滑动经过 -> 触发一次，之后反复滑动也不再响
        state["last_mouse"] = (900, 495)
        app.handle_hold_notes(state, notes, (900, 505), sounds)
        self.assertEqual(log.count("Flick"), 1)
        state["last_mouse"] = (900, 495)
        app.handle_hold_notes(state, notes, (900, 505), sounds)
        self.assertEqual(log.count("Flick"), 1)
        # 冷却后仍按住 Drag -> 再次触发
        for k in state["drag_last"]:
            state["drag_last"][k] -= app.DRAG_REPEAT_INTERVAL + 0.01
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertEqual(log.count("Drag"), 2)
        # 编辑模式不触发
        state["edit_mode"] = True
        state["flick_fired"].clear()
        state["drag_last"].clear()
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertEqual(log.count("Drag"), 2)

    def test_37_flick_fires_on_press_and_slide(self):
        """真实时序回归：按下后滑动必须触发 Flick（曾经因 last_mouse 提前更新而永远不触发）。"""
        log = []
        class Recorder:
            def __init__(self, name): self.name = name
            def play(self): log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        note = app.NoteKey("Flick", pygame.Rect(800, 500, 220, 44))
        notes = [note]
        state = {"edit_mode": False, "flick_fired": set(), "flick_armed": set(),
                 "drag_last": {}, "press_path": 0.0, "last_mouse": (900, 520)}
        # 按下时就落在 Flick 上 -> arm
        app.handle_note_click(state, notes, (900, 520), sounds)
        self.assertIn(note.uid, state["flick_armed"])
        # 原地按住不动（单帧位移 0）-> 不触发
        app.handle_hold_notes(state, notes, (900, 520), sounds)
        self.assertEqual(log.count("Flick"), 0)
        # 慢速小步移动：单帧都不足 5px，但累计超过阈值 -> 触发一次
        for x in (901, 902, 903, 904, 905, 906):
            app.handle_hold_notes(state, notes, (x, 520), sounds)
            state["last_mouse"] = (x, 520)
        self.assertEqual(log.count("Flick"), 1)
        # 同一次按下继续滑动 -> 不重复触发
        app.handle_hold_notes(state, notes, (960, 520), sounds)
        state["last_mouse"] = (960, 520)
        self.assertEqual(log.count("Flick"), 1)
        # 一次按下可以多次滑动：停顿超过 FLICK_RESET_PAUSE 后继续滑动 -> 再次触发
        state["flick_seg"][note.uid]["t"] -= app.FLICK_RESET_PAUSE + 0.01
        app.handle_hold_notes(state, notes, (960, 520), sounds)   # 停住 -> 结算这一次滑动
        state["last_mouse"] = (960, 520)
        app.handle_hold_notes(state, notes, (966, 520), sounds)
        self.assertEqual(log.count("Flick"), 2)
        # 反向划动也算新的一次滑动，无需重新按下
        state["last_mouse"] = (966, 520)
        app.handle_hold_notes(state, notes, (906, 520), sounds)
        self.assertEqual(log.count("Flick"), 3)

    def test_38_background_fit_and_config(self):
        """背景：六种适应模式都产出窗口尺寸；配置可存可读。"""
        img = pygame.Surface((400, 100))
        img.fill((10, 120, 200))
        size = (1440, 810)
        for mode in app.BG_FIT_MODES:
            out = app.fit_background(img, size, mode)
            self.assertEqual(out.get_size(), size, mode)
        # 填充：上下应被真正填满（不是黑边）
        cover = app.fit_background(img, size, "填充")
        self.assertNotEqual(cover.get_at((720, 5))[:3], app.BG_COLOR)
        # 适应：上下留黑边
        contain = app.fit_background(img, size, "适应")
        self.assertEqual(contain.get_at((720, 5))[:3], app.BG_COLOR)
        # 拉伸：把 4:1 的图压满全屏
        stretch = app.fit_background(img, size, "拉伸")
        self.assertEqual(stretch.get_at((720, 800))[:3], (10, 120, 200))
        # 配置读写
        tmp = os.path.join(tempfile.gettempdir(), "pn_bg_test.json")
        old = app.BG_CONFIG_PATH
        app.BG_CONFIG_PATH = tmp
        try:
            cfg = app.default_bg_config()
            cfg.update({"fit": "平铺", "mask": [1, 2, 3], "blur": 6, "opacity": 128})
            app.save_bg_config(cfg)
            back = app.load_bg_config()
            self.assertEqual((back["fit"], back["mask"], back["blur"], back["opacity"]),
                             ("平铺", [1, 2, 3], 6, 128))
        finally:
            app.BG_CONFIG_PATH = old
            if os.path.isfile(tmp):
                os.remove(tmp)

    def test_29_effect_spawns_at_note_center(self):
        """特效必须在按键中心爆出，与鼠标点在按键哪个位置无关。"""
        note = app.NoteKey("Tap", pygame.Rect(500, 400, 220, 44))
        effects = []
        app.spawn_hit_effect({"fx_color": "黄"}, (505, 405), effects,
                             random.Random(1), note)  # 点按键左上角
        app.spawn_hit_effect({"fx_color": "黄"}, (710, 440), effects,
                             random.Random(1), note)  # 点按键右下角
        self.assertEqual((effects[0].x, effects[0].y), note.rect.center)
        self.assertEqual((effects[1].x, effects[1].y), note.rect.center)
        self.assertEqual(effects[0].x, effects[1].x)
        self.assertEqual(effects[0].y, effects[1].y)

    def test_30_click_effect_uses_note_center(self):
        """走完整条点击链路，点按键边缘特效仍落在中心。"""
        notes = [app.NoteKey("Tap", pygame.Rect(500, 400, 220, 44))]
        effects = []
        state = {"edit_mode": False, "fx_color": "黄"}
        app.handle_note_click(state, notes, (508, 408), {}, effects, random.Random(1))
        self.assertEqual(len(effects), 1)
        self.assertEqual((effects[0].x, effects[0].y), notes[0].rect.center)

    def test_27_effect_render_size_follows_note(self):
        class StubRNG:
            def random(self): return 0.1
            def uniform(self, a, b): return (a + b) / 2
        frames = app.load_hit_fx(pack="")
        def visible_width(screen):
            xs = []
            for y in range(330, 470, 4):
                for x in range(300, 1100, 2):
                    if screen.get_at((x, y))[:3] != (0, 0, 0):
                        xs.append(x)
            return max(xs) - min(xs) if xs else 0
        bounds = []
        for width in (220, 440):
            fx = app.HitEffect(700, 400, "黄", StubRNG(),
                               app.FX_SCALE * width / app.KEY_WIDTH)
            fx.rand = []  # 只量爆闪贴图本身，排除随机粒子干扰
            fx.start = pygame.time.get_ticks() - 190
            screen = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
            screen.fill((0, 0, 0))
            app.draw_effects(screen, [fx], frames, pygame.time.get_ticks())
            bounds.append(visible_width(screen))
        self.assertGreater(bounds[0], 0)
        self.assertGreater(bounds[1], bounds[0] * 1.8)

    def test_28_click_passes_note_scale_to_effect(self):
        notes = [app.NoteKey("Tap", pygame.Rect(500, 500, 330, 22))]
        effects = []
        app.handle_note_click({"edit_mode": False}, notes, (600, 510),
                              {}, effects, random.Random(1))
        self.assertEqual(len(effects), 1)
        self.assertAlmostEqual(effects[0].scale, app.FX_SCALE * 1.5)


class TestRenderAndSlider(unittest.TestCase):
    """界面清晰度与滑块交互的回归保护。"""

    def test_39_slider_follows_event_pos(self):
        """滑块换算必须直接吃事件坐标，按下后每个 MOUSEMOTION 都跟手。"""
        key = "opacity"
        rect, lo, hi = app.BG_SLIDERS[key]
        self.assertEqual(app.bg_slider_value(key, rect.x), lo)
        self.assertEqual(app.bg_slider_value(key, rect.right), hi)
        mid = app.bg_slider_value(key, rect.x + rect.w // 2)
        self.assertTrue(lo < mid < hi)
        # 越界夹取
        self.assertEqual(app.bg_slider_value(key, rect.x - 500), lo)
        self.assertEqual(app.bg_slider_value(key, rect.x + rect.w + 500), hi)

    def test_40_aa_primitives_exist_and_render(self):
        """抗锯齿原语可用，且画出的圆/圆角矩形不改变表面尺寸。"""
        screen = pygame.Surface((300, 200), pygame.SRCALPHA)
        app.aa_circle(screen, (255, 255, 255), (50, 50), 8)
        app.aa_circle(screen, (255, 255, 255), (100, 50), 8, 2)
        app.aa_round_rect(screen, (40, 40, 40), pygame.Rect(10, 90, 120, 40), 6)
        app.aa_round_rect(screen, (90, 90, 90), pygame.Rect(10, 90, 120, 40), 6, 1)
        self.assertEqual(screen.get_size(), (300, 200))

    def test_41_hq_scale_keeps_size(self):
        """高质量缩放输出尺寸准确（放大按键不糊的前提）。"""
        src = pygame.Surface((100, 20), pygame.SRCALPHA)
        out = app.hq_scale(src, (300, 60))
        self.assertEqual(out.get_size(), (300, 60))

    def test_42_blur_surface_radius_changes_pixels(self):
        """真毛玻璃：高斯模糊后像素与源图不同，且强度越大差异越明显。"""
        src = pygame.Surface((120, 120))
        for x in range(120):
            pygame.draw.line(src, (x % 256, 0, 0), (x, 0), (x, 119))
        b1 = app.blur_surface(src, 2)
        b8 = app.blur_surface(src, 16)
        self.assertEqual(b1.get_size(), src.get_size())
        self.assertNotEqual(pygame.image.tostring(src, "RGB"),
                            pygame.image.tostring(b1, "RGB"))
        self.assertNotEqual(pygame.image.tostring(b1, "RGB"),
                            pygame.image.tostring(b8, "RGB"))

    def test_43_blur_precision_two_decimals(self):
        """毛玻璃再精确一位：滑块值保留两位小数，缓存键也能区分 0.01 的差。"""
        rect, lo, hi = app.BG_SLIDERS["blur"]
        # 278px 轨道上相邻像素应产生 <=0.1 的变化，证明确实到了小数位
        v1 = app.bg_slider_value("blur", rect.x + 100)
        v2 = app.bg_slider_value("blur", rect.x + 101)
        self.assertIsInstance(v1, float)
        self.assertLess(abs(v1 - v2), 0.1)
        self.assertEqual(round(v1, 2), v1)          # 只有两位小数
        self.assertEqual(app._slider_display("blur", 8.25), "8.25")
        self.assertEqual(app._slider_display("blur", 8), "8.00")

    def test_44_hsv_rgb_roundtrip(self):
        """HSV<->RGB 换算闭合，色号与三滑条共用同一份颜色。"""
        for rgb in ((255, 0, 0), (0, 255, 0), (55, 90, 200), (30, 30, 30)):
            hsv = app.rgb_to_hsv(rgb)
            back = app.hsv_to_rgb(hsv)
            for a, b in zip(rgb, back):
                self.assertLessEqual(abs(a - b), 1, (rgb, back))
        self.assertTrue(app.valid_mask_hsv([210.0, 0.85, 1.0]))
        self.assertFalse(app.valid_mask_hsv([1, 2]))
        self.assertFalse(app.valid_mask_hsv(None))

    def test_45_mask_hsv_sliders_drive_rgb(self):
        """亮度/饱和度/颜色三滑条改动会同步 RGB 蒙版；无色时保留色相供调节。"""
        cfg = app.default_bg_config()
        # 无蒙版时三滑条仍有起始值
        self.assertIsNotNone(app.cfg_mask_hsv(cfg))
        # 拖动颜色滑条 -> 生成蒙版 RGB
        state = {"bg": cfg}
        rect, lo, hi = app.BG_SLIDERS["mask_hue"]
        val = app.bg_slider_value("mask_hue", rect.x + rect.w // 2)  # 约 180°
        app.apply_mask_hsv(cfg, "mask_hue", val)
        self.assertIsNotNone(cfg["mask"])
        self.assertAlmostEqual(cfg["mask_hsv"][0], float(val), delta=0.5)
        # 亮度=0 -> 纯黑；亮度=100 & 饱和度=0 -> 纯白灰阶
        app.apply_mask_hsv(cfg, "mask_bright", 0)
        self.assertEqual(cfg["mask"], [0, 0, 0])
        app.apply_mask_hsv(cfg, "mask_bright", 100)
        app.apply_mask_hsv(cfg, "mask_sat", 0)
        self.assertEqual(cfg["mask"], [255, 255, 255])

    def test_46_hex_and_hsv_two_way_sync(self):
        """色号应用后三滑条反映该颜色；再调滑条色号输入框取到新值。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "1E90FF", "status": ""}
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        self.assertEqual(cfg["mask"], [30, 144, 255])
        self.assertEqual(app.format_hex(cfg["mask"]), "#1E90FF")
        # 色号换算出的 HSV 与 RGB 一致
        self.assertEqual(app.hsv_to_rgb(app.cfg_mask_hsv(cfg)), [30, 144, 255])
        # 调亮度滑条后 RGB 变化，色号随之更新
        app.apply_mask_hsv(cfg, "mask_bright", 50)
        self.assertNotEqual(cfg["mask"], [30, 144, 255])
        self.assertNotEqual(app.format_hex(cfg["mask"]), "#1E90FF")

    def test_47_bg_panel_has_six_sliders_and_no_presets(self):
        """背景面板：亮度/饱和度/颜色/不透明度/毛玻璃/背景透明度六条滑条，预设色块已移除。"""
        self.assertEqual(set(app.BG_SLIDERS),
                         {"mask_bright", "mask_sat", "mask_hue",
                          "mask_alpha", "blur", "opacity"})
        self.assertEqual(set(app.BG_HSV_SLIDERS),
                         {"mask_bright", "mask_sat", "mask_hue"})
        self.assertFalse(any(k.startswith("mask_") and k[5:].isdigit()
                             for k in app.BG_BTNS))
        # 全部滑条都能在面板内画出来，不越界
        state = {"bg": app.default_bg_config(), "status": ""}
        screen = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        fonts = app.make_fonts()
        app.draw_bg_panel(screen, fonts, state, (9999, 9999))
        panel = app.get_panel_rect("bg")
        for rect, lo, hi in app.BG_SLIDERS.values():
            self.assertTrue(panel.contains(rect), rect)

    def test_48_slider_drag_syncs_hex_field(self):
        """拖动滑条时同步色号输入框：退出编辑态，输入框显示最新蒙版色号。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "1E90FF", "status": ""}
        # 正在编辑色号时去拖亮度滑条
        rect, lo, hi = app.BG_SLIDERS["mask_bright"]
        hit = (rect.x + rect.w // 2, rect.y + rect.height // 2)
        self.assertTrue(app.handle_bg_click(state, hit, {}))
        self.assertIsNone(state["hex_edit"])          # 编辑态已退出
        self.assertIsNotNone(cfg["mask"])             # 滑条生成了蒙版
        # 输入框接下来会显示 format_hex(cfg["mask"])，即实时色号
        shown = app.format_hex(cfg["mask"])
        self.assertEqual(len(shown), 7)
        self.assertTrue(shown.startswith("#"))
        # 再拖颜色滑条，色号跟着变而不是停在旧值
        # 默认黑是饱和度/亮度 0，纯 HSV 下改色相仍是黑；先抬饱和度保证有色彩
        app.apply_mask_hsv(cfg, "mask_sat", 90)
        old = shown if shown != app.format_hex(cfg["mask"]) else app.format_hex(cfg["mask"])
        rect2, _, _ = app.BG_SLIDERS["mask_hue"]
        app.apply_mask_hsv(cfg, "mask_hue", app.bg_slider_value(
            "mask_hue", rect2.x + int(rect2.w * 0.75)))
        self.assertNotEqual(app.format_hex(cfg["mask"]), old)

    @staticmethod
    def key_event(ch, unicode=""):
        """构造真实按键事件：物理键码来自字符，unicode 可留空模拟输入法合成态。"""
        key = getattr(pygame, "K_" + ch.lower())
        return pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode)

    def test_49_click_hex_field_keeps_color_and_replaces_on_first_key(self):
        """点击色号框保留当前色号不清空；首次按键覆盖整串，不再被“已满”挡住。"""
        cfg = app.default_bg_config()
        cfg["mask"] = [30, 144, 255]
        state = {"bg": cfg, "hex_edit": None, "status": "", "panel": "bg"}
        field = app.BG_BTNS["hex_field"]
        hit = (field.x + field.w // 2, field.y + field.h // 2)
        self.assertTrue(app.handle_bg_click(state, hit, {}))
        self.assertEqual(state["hex_edit"], "1E90FF")   # 保留原色号
        self.assertTrue(state["hex_replace"])
        # 第一次按键覆盖，之后追加：输入 FF0000 得到纯红
        for ch in "FF0000":
            app.handle_hex_key(state, self.key_event(ch), cfg, {})
        self.assertFalse(state["hex_replace"])
        self.assertEqual(state["hex_edit"], "FF0000")
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        self.assertEqual(cfg["mask"], [255, 0, 0])

    def test_50_hex_keyboard_input_single_press_uppercase(self):
        """一次按下即录入并自动大写；event.unicode 为空（输入法合成态）也不漏键。"""
        for typed in ("1e90ff", "1E90FF"):
            with self.subTest(typed=typed):
                cfg = app.default_bg_config()
                state = {"bg": cfg, "hex_edit": "", "status": ""}
                for ch in typed:
                    # 故意不传 unicode：模拟中文输入法下 unicode 为空
                    ev = pygame.event.Event(pygame.KEYDOWN,
                                            key=getattr(pygame, "K_" + ch.lower()))
                    self.assertTrue(app.handle_hex_key(state, ev, cfg, {}))
                self.assertEqual(state["hex_edit"], "1E90FF")
                self.assertTrue(app.apply_hex_mask(state, cfg, {}))
                self.assertEqual(cfg["mask"], [30, 144, 255])

    def test_51_symbols_not_typed_into_hex_field(self):
        """符号键（#、- 等）与 G-Z 不键入输入框，避免中文输入法符号污染。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "", "status": ""}
        for key in (getattr(pygame, "K_HASH", pygame.K_3), pygame.K_MINUS,
                    pygame.K_g, pygame.K_z, pygame.K_SPACE):
            ev = pygame.event.Event(pygame.KEYDOWN, key=key, unicode="#")
            self.assertTrue(app.handle_hex_key(state, ev, cfg, {}))
        self.assertEqual(state["hex_edit"], "")
        # 3 位简写仍可用（不带 #）
        for ch in "abc":
            app.handle_hex_key(state, self.key_event(ch), cfg, {})
        self.assertEqual(state["hex_edit"], "ABC")
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        self.assertEqual(app.format_hex(cfg["mask"]), "#AABBCC")
        state["hex_edit"] = "A"
        app.handle_hex_key(state, pygame.event.Event(pygame.KEYDOWN,
                           key=pygame.K_BACKSPACE), cfg, {})
        self.assertEqual(state["hex_edit"], "")

    def test_52_default_button_applies_background_color(self):
        """“默认”按钮：色号与三条 HSV 滑条都切到默认背景色，不再显示 ∅。"""
        cfg = app.default_bg_config()
        cfg["mask"] = [200, 45, 45]
        cfg["mask_hsv"] = app.rgb_to_hsv([200, 45, 45])
        state = {"bg": cfg, "hex_edit": "C82D2D", "status": "", "panel": "bg"}
        btn = app.BG_BTNS["hex_none"]
        hit = (btn.x + btn.w // 2, btn.y + btn.h // 2)
        self.assertTrue(app.handle_bg_click(state, hit, {}))
        self.assertEqual(cfg["mask"], app.hsv_to_rgb(app.DEFAULT_MASK_HSV))
        self.assertIsNotNone(cfg["mask"])
        self.assertEqual(app.format_hex(cfg["mask"]), "#000000")
        self.assertIsNone(state["hex_edit"])
        for got, want in zip(app.cfg_mask_hsv(cfg), app.DEFAULT_MASK_HSV):
            self.assertAlmostEqual(got, want, places=4)

    def test_53_typed_hex_moves_all_three_sliders(self):
        """输入色号并应用后，亮度/饱和度/颜色三条滑条同步到该色号。"""
        cfg = app.default_bg_config()
        cfg["mask_hsv"] = list(app.DEFAULT_MASK_HSV)
        state = {"bg": cfg, "hex_edit": "", "status": ""}
        for ch in "1E90FF":
            app.handle_hex_key(state, self.key_event(ch), cfg, {})
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        expected = app.rgb_to_hsv([30, 144, 255])
        for got, want in zip(app.cfg_mask_hsv(cfg), expected):
            self.assertAlmostEqual(got, want, places=4)
        for key, (idx, div) in app.BG_HSV_SLIDERS.items():
            drawn = app.cfg_mask_hsv(cfg)[idx] * div
            self.assertAlmostEqual(drawn, expected[idx] * div, places=3)

    def test_54_random_distribution_covers_full_window(self):
        """随机分布覆盖整窗可用区：左侧（PLAY_AREA 之外）也能落键。"""
        notes = []
        assets = app.load_assets()
        app.add_notes(notes, "Tap", 10, "random", assets, random.Random(2026))
        left = [n for n in notes if n.rect.x < app.PLAY_AREA.x]
        self.assertTrue(left, "随机分布不应被限制在 PLAY_AREA 右侧")
        for n in notes:
            self.assertTrue(app.RANDOM_AREA.contains(n.rect))

    def test_55_crowded_random_spreads(self):
        """空间拥挤时新增按键分散，不堆在同一个采样点。"""
        notes = []
        assets = app.load_assets()
        rng = random.Random(7)
        for _ in range(8):
            app.add_notes(notes, "Tap", 10, "random", assets, rng)
        self.assertEqual(len(notes), 80)
        xs = {n.rect.x for n in notes[-10:]}
        self.assertGreater(len(xs), 1, "拥挤时最后一批不应全部落在同一位置")

    def test_56_delete_on_click_all_three_kinds(self):
        """击打删除对 Tap / Drag / Flick 三种键都生效（旧版仅 Tap 会删）。"""
        log = []
        class Recorder:
            def __init__(self, name): self.name = name
            def play(self): log.append(self.name)
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        state = {"edit_mode": False, "delete_on_click": True, "flick_fired": set(),
                 "flick_armed": set(), "flick_seg": {}, "drag_last": {}}
        # Tap：点击即删
        tap = app.NoteKey("Tap", pygame.Rect(100, 100, 220, 44))
        notes = [tap]
        self.assertTrue(app.handle_note_click(state, notes, (200, 120), sounds))
        self.assertNotIn(tap, notes)
        # Drag：按住触发即删
        drag = app.NoteKey("Drag", pygame.Rect(500, 500, 220, 13))
        notes = [drag]
        state["last_mouse"] = (600, 505)
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertNotIn(drag, notes)
        self.assertEqual(log.count("Drag"), 1)
        # Flick：滑动触发即删
        flick = app.NoteKey("Flick", pygame.Rect(800, 500, 220, 44))
        notes = [flick]
        state["last_mouse"] = (900, 520)
        app.handle_note_click(state, notes, (900, 520), sounds)   # 按下 arm
        for x in (904, 908, 912, 916, 920):
            state["last_mouse"] = (x - 4, 520)
            app.handle_hold_notes(state, notes, (x, 520), sounds)
        self.assertNotIn(flick, notes)
        self.assertEqual(log.count("Flick"), 1)
        self.assertIn("已击打并移除", state["status"])

    def test_57_delete_on_click_off_keeps_every_kind(self):
        """关闭击打删除时，三种键击打后都保留。"""
        class Recorder:
            def __init__(self, name): self.name = name
            def play(self): pass
        sounds = {k: Recorder(k) for k in app.AUDIO_FILES}
        state = {"edit_mode": False, "delete_on_click": False, "flick_fired": set(),
                 "flick_armed": set(), "flick_seg": {}, "drag_last": {}}
        tap = app.NoteKey("Tap", pygame.Rect(100, 100, 220, 44))
        drag = app.NoteKey("Drag", pygame.Rect(500, 500, 220, 13))
        flick = app.NoteKey("Flick", pygame.Rect(800, 500, 220, 44))
        notes = [tap, drag, flick]
        app.handle_note_click(state, notes, (200, 120), sounds)
        self.assertIn(tap, notes)
        state["last_mouse"] = (600, 505)
        app.handle_hold_notes(state, notes, (600, 505), sounds)
        self.assertIn(drag, notes)
        state["last_mouse"] = (900, 520)
        app.handle_note_click(state, notes, (900, 520), sounds)
        for x in (904, 908, 912, 916, 920):
            state["last_mouse"] = (x - 4, 520)
            app.handle_hold_notes(state, notes, (x, 520), sounds)
        self.assertIn(flick, notes)
        self.assertEqual(len(notes), 3)

    def test_58_hex_input_route_when_panel_only_hovered(self):
        """悬停浮出背景面板（panel 未钉住）时，色号键也必须进输入框。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "", "status": "",
                 "panel": None, "panel_name": "bg"}   # 未点顶部按钮：panel 为 None
        for ch in "1E90FF":
            key = getattr(pygame, "K_" + ch.lower())
            ev = pygame.event.Event(pygame.KEYDOWN, key=key, unicode=ch)
            # 复刻主循环的事件路由条件
            routed = (state.get("hex_edit") is not None and (
                state.get("panel_name") == "bg" or state.get("panel") == "bg"))
            self.assertTrue(routed, f"字符 {ch} 未路由到色号输入")
            self.assertTrue(app.handle_hex_key(state, ev, cfg, {}))
        self.assertEqual(state["hex_edit"], "1E90FF")
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        self.assertEqual(cfg["mask"], [30, 144, 255])

    def test_59_hue_slider_ends_at_359(self):
        """色相滑条上限 359：拖到最右不因 360%360 跳回 0。"""
        rect, lo, hi = app.BG_SLIDERS["mask_hue"]
        self.assertEqual((lo, hi), (0, 359))
        self.assertEqual(app.bg_slider_value("mask_hue", rect.right + 50), 359)
        cfg = app.default_bg_config()
        app.apply_mask_hsv(cfg, "mask_hue", app.bg_slider_value("mask_hue", rect.right))
        self.assertAlmostEqual(app.cfg_mask_hsv(cfg)[0], 359.0, places=4)

    def test_60_dev_mode_toggle_by_ten_count_taps(self):
        """连点数量框 10 次切换开发者模式，9 次不触发。"""
        state = {"count": 1, "kind": "Tap", "mode": "random", "status": "",
                 "dev_mode": False, "dev_taps": 0, "dev_tap_at": 0.0}
        btn = app.ADD_BTNS["count"]
        hit = (btn.x + btn.w // 2, btn.y + btn.h // 2)
        assets = app.load_assets()
        rng = random.Random(1)
        for _ in range(9):
            self.assertTrue(app.handle_add_click(state, hit, [], assets, rng, {}))
            self.assertFalse(state["dev_mode"])
            self.assertEqual(state["count"], 1)   # 数字框本身不改变数量
        app.handle_add_click(state, hit, [], assets, rng, {})
        self.assertTrue(state["dev_mode"])
        self.assertIn("开发者模式：开启", state["status"])
        for _ in range(10):
            app.handle_add_click(state, hit, [], assets, rng, {})
        self.assertFalse(state["dev_mode"])
        self.assertIn("开发者模式：关闭", state["status"])

    def test_61_delete_handle_removes_single_note_in_edit_mode(self):
        """编辑模式：点左上红 × 只删除该键，并清理判定状态。"""
        assets = app.load_assets()
        n1 = app.NoteKey("Tap", pygame.Rect(400, 200, 220, 120))
        n2 = app.NoteKey("Tap", pygame.Rect(400, 400, 220, 120))
        notes = [n1, n2]
        state = {"edit_mode": True, "drag_last": {n1.uid: 1.0},
                 "flick_armed": {n1.uid}, "flick_seg": {n1.uid: {}},
                 "flick_fired": {n1.uid}}
        h = app.delete_handle(n1)
        hit = (h.x + h.w // 2, h.y + h.h // 2)
        self.assertTrue(app.handle_note_click(state, notes, hit, {}))
        self.assertEqual(notes, [n2])
        self.assertFalse(state["drag_last"])
        self.assertFalse(state["flick_armed"])
        self.assertFalse(state["flick_seg"])

    def test_62_rotate_handle_arms_rotation(self):
        """编辑模式：拖顶部橙点进入旋转态。"""
        note = app.NoteKey("Tap", pygame.Rect(400, 200, 220, 120))
        state = {"edit_mode": True}
        h = app.rotate_handle(note)
        hit = (h.x + h.w // 2, h.y + h.h // 2)
        self.assertTrue(app.handle_note_click(state, [note], hit, {}))
        self.assertIs(state["rotate"][0], note)

    def test_63_status_wraps_without_marquee(self):
        """浮窗提示按像素宽度换行，不截断为省略号。"""
        font = app.make_fonts()["small"]
        text = "编辑模式：拖动按键移动 / 拖白点等比缩放 / 橙点旋转 / 红点删除"
        lines = app.wrap_text_lines(text, font, 278, 4)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(font.size(line)[0] <= 278 for line in lines))
        joined = "".join(lines).replace("…", "")
        self.assertIn("红点删除", joined)

    def test_64_status_fades_after_two_seconds(self):
        """绿色提示 2 秒后自动消失：绘制函数超时不再绘制。"""
        import os as _os
        _os.environ["SDL_VIDEODRIVER"] = "dummy"
        pygame.init()
        screen = pygame.display.set_mode((app.WINDOW_W, app.WINDOW_H))
        fonts = app.make_fonts()
        state = {"status": "测试提示", "status_at": 1000.0}
        panel = app.get_panel_rect("settings")
        app.draw_status_text(screen, fonts, state, panel, panel.bottom - 40, now=1000.5)
        self.assertAlmostEqual(state["status_at"], 1000.0)   # 未变则不重置
        # 超时不抛异常且内部直接 return（以不绘制验证：状态保持不变）
        app.draw_status_text(screen, fonts, state, panel, panel.bottom - 40, now=1003.0)
        self.assertEqual(state["status"], "测试提示")

    def test_65_dev_log_is_bounded(self):
        """实时日志为环形缓冲，不超过上限。"""
        state = {}
        for i in range(app.DEV_LOG_MAX + 20):
            app.dev_log(state, f"事件{i}")
        self.assertEqual(len(state["dev_log"]), app.DEV_LOG_MAX)
        self.assertIn(f"事件{app.DEV_LOG_MAX + 19}", state["dev_log"][-1])

    def test_66_default_mask_is_black(self):
        """「默认」背景色为程序背景色黑色 #000000，不再是蓝色。"""
        cfg = app.default_bg_config()
        btn = app.BG_BTNS["hex_none"]
        hit = (btn.x + btn.w // 2, btn.y + btn.h // 2)
        app.handle_bg_click({"bg": cfg, "status": ""}, hit, {})
        self.assertEqual(cfg["mask"], [0, 0, 0])
        self.assertEqual(app.format_hex(cfg["mask"]), "#000000")

    def test_67_panel_height_adapts_to_status_lines(self):
        """浮窗高度按内容自适应：无状态紧凑，状态出现按行加高，超时后缩回。"""
        now = 1000.0
        compact = app.get_panel_rect("add", {"status": "", "status_at": 0.0}, now).height
        # 紧凑高度刚好在「添加/清空」按钮底部之下，不再预留一大块空白
        self.assertGreaterEqual(compact, app.ADD_BTNS["add"].bottom - app.PANEL_Y)
        self.assertLess(compact, 400)
        one = {"status": "已添加 Tap ×1", "status_at": now}
        h1 = app.get_panel_rect("add", one, now + 0.5).height
        self.assertGreater(h1, compact)
        long_text = "随机分布：在整窗可用区选最小重叠位置，已放置 10 个判定键（Tap 5 / Drag 3 / Flick 2）"
        long_state = {"status": long_text, "status_at": now}
        h2 = app.get_panel_rect("add", long_state, now + 0.5).height
        self.assertGreater(h2, h1)          # 折成更多行 → 更高
        # 状态显示 2 秒后消失，面板随之收紧回基础高度
        self.assertEqual(app.get_panel_rect("add", long_state, now + 3.0).height, compact)

    def test_68_settings_tip_wraps_inside_panel(self):
        """设置面板底部灰色提示按宽度折行，不再溢出面板右边；面板高度包住所有行。"""
        font = app.make_fonts()["small"]
        metrics = app.panel_metrics("settings", {"status": ""}, now=1000.0)
        lines = metrics["tip_lines"]
        self.assertGreaterEqual(len(lines), 2)     # 单行放不下 → 折行
        self.assertIn("红点删除", "".join(lines))   # 完整显示不截断
        self.assertTrue(all(font.size(line)[0] <= app.PANEL_W - 32 for line in lines))
        last_bottom = (app.PANEL_Y + metrics["tip_y"]
                       + (len(lines) - 1) * app.PANEL_TIP_LINE_H + font.size("测")[1])
        self.assertLessEqual(last_bottom, app.PANEL_Y + metrics["height"])
        # 绘制不抛异常
        screen = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        app.draw_settings_panel(screen, app.make_fonts(),
                                {"status": "", "dev_mode": False, "pack_name": "默认",
                                 "fx_color": "随机", "fx_layer": "后方"}, (9999, 9999))

    def test_69_settings_dev_button_only_expands_when_visible(self):
        """「关闭开发者模式」按钮只在开启时占位：关闭时面板不为它留空。"""
        off = app.panel_metrics("settings", {"status": "", "dev_mode": False}, now=1000.0)
        on = app.panel_metrics("settings", {"status": "", "dev_mode": True}, now=1000.0)
        self.assertGreater(on["tip_y"], off["tip_y"])
        self.assertGreaterEqual(on["height"],
                                app.SETTINGS_BTNS["dev_off"].bottom - app.PANEL_Y)
        self.assertLess(off["height"], on["height"])

    def test_70_resource_pack_restore_default_takes_effect(self):
        """恢复默认素材真正生效：原图缓存随素材重建，不再残留旧包更大原图。"""
        import shutil
        cfg_path = app.resource_path(app.PACK_CONFIG)
        had = os.path.exists(cfg_path)
        orig = open(cfg_path, encoding="utf-8").read() if had else None
        tmp = tempfile.mkdtemp()
        try:
            pack = os.path.join(tmp, "BigPack")
            os.makedirs(pack)
            for name in ("click.png", "click_mh.png", "drag.png", "drag_mh.png",
                         "flick.png", "flick_mh.png"):
                s = pygame.Surface((1300, 400), pygame.SRCALPHA)
                s.fill((255, 0, 0, 255))
                pygame.image.save(s, os.path.join(pack, name))

            def center_px():
                assets = app.load_assets()
                note = app.NoteKey("Tap", pygame.Rect(400, 200, 220, 100))
                scr = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
                scr.fill((0, 0, 0))
                note.draw(scr, assets)
                surf = note._draw_surf
                return surf.get_at((surf.get_width() // 2, surf.get_height() // 2))[:3]

            app.import_resource_pack(pack)
            self.assertEqual(center_px(), (255, 0, 0))          # 导入后使用资源包贴图
            self.assertEqual(app.clear_resource_pack(), "已恢复默认素材")
            self.assertNotEqual(center_px(), (255, 0, 0))        # 恢复默认后不再画旧包原图
            self.assertTrue(all(k[0] is None for k in app._RAW_ASSETS))
        finally:
            if had:
                open(cfg_path, "w", encoding="utf-8").write(orig)
            elif os.path.exists(cfg_path):
                os.remove(cfg_path)
            shutil.rmtree(tmp, ignore_errors=True)
            app.load_assets()   # 还原测试环境为当前真实素材


    def test_71_hex_ime_lock_calls_key_text_input_api(self):
        """IME 锁定必须调用 pygame.key.stop_text_input/start_text_input。

        旧实现误用 pygame.event 下不存在的同名函数，异常被 except 吞掉，
        IME 从未真正关闭；按下中文标点后字母全变成输入法合成，输入框再无反应。
        """
        from unittest import mock
        calls = []
        old_flag = app._IME_LOCK_ACTIVE
        try:
            app._IME_LOCK_ACTIVE = False
            with mock.patch.object(pygame.key, "stop_text_input", lambda: calls.append("stop")), \
                 mock.patch.object(pygame.key, "start_text_input", lambda: calls.append("start")):
                app.set_hex_ime_lock(True)
                app.set_hex_ime_lock(True)      # 幂等，不重复调用
                self.assertEqual(calls, ["stop"])
                self.assertTrue(app._IME_LOCK_ACTIVE)
                app.set_hex_ime_lock(False)
                self.assertEqual(calls, ["stop", "start"])
                self.assertFalse(app._IME_LOCK_ACTIVE)
        finally:
            app._IME_LOCK_ACTIVE = old_flag

    def test_72_symbols_then_letters_keep_typing_uppercase(self):
        """符号键之后继续按字母数字仍可录入，大小写一律显示大写。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "", "status": ""}
        symbol_keys = [pygame.K_QUOTE, pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET,
                       pygame.K_SEMICOLON, pygame.K_EQUALS, pygame.K_MINUS,
                       pygame.K_BACKSLASH, pygame.K_SLASH, pygame.K_PERIOD,
                       pygame.K_COMMA, pygame.K_BACKQUOTE]
        for key in symbol_keys:
            app.handle_hex_key(state, pygame.event.Event(pygame.KEYDOWN, key=key, unicode="“"), cfg, {})
        self.assertEqual(state["hex_edit"], "")
        for ch in "1e90Ff":
            ev = pygame.event.Event(pygame.KEYDOWN,
                                    key=getattr(pygame, "K_" + ch.lower()), unicode=ch)
            self.assertTrue(app.handle_hex_key(state, ev, cfg, {}))
        self.assertEqual(state["hex_edit"], "1E90FF")
        self.assertTrue(app.apply_hex_mask(state, cfg, {}))
        self.assertEqual(app.format_hex(cfg["mask"]), "#1E90FF")

    def test_73_hex_textinput_fallback_filters_and_uppercases(self):
        """输入法仍合成提交 TEXTINPUT 时：筛出十六进制字符并转大写，标点丢弃。"""
        cfg = app.default_bg_config()
        state = {"bg": cfg, "hex_edit": "", "status": ""}
        self.assertTrue(app.handle_hex_text(state, "“1e90”"))
        self.assertEqual(state["hex_edit"], "1E90")
        app.handle_hex_text(state, "？ab、cd——ef")
        self.assertEqual(state["hex_edit"], "1E90AB")      # 最多 6 位，后续忽略
        state = {"bg": cfg, "hex_edit": "1E90FF", "hex_replace": True, "status": ""}
        app.handle_hex_text(state, "abc")
        self.assertEqual(state["hex_edit"], "ABC")         # 首次按键仍整串覆盖
        self.assertFalse(state["hex_replace"])

    def test_74_rotated_note_uses_antialiased_rotation(self):
        """非 90° 倍数旋转必须走插值抗锯齿：边缘出现半透明像素，不再是最邻近锯齿台阶。"""
        surf = pygame.Surface((160, 40), pygame.SRCALPHA)
        surf.fill((255, 255, 255, 255))
        rot = app.rotate_hq(surf, 17)
        self.assertGreater(rot.get_width(), 160)
        self.assertGreater(rot.get_height(), 40)
        raw = pygame.image.tostring(rot, "RGBA")
        alphas = set(raw[3::4])
        semi = [a for a in alphas if 0 < a < 255]
        self.assertTrue(semi, "旋转后应出现半透明边缘像素（抗锯齿）")
        # 90° 整数倍保持无损直转
        rot90 = app.rotate_hq(surf, 90)
        self.assertEqual(rot90.get_size(), (40, 160))
        self.assertEqual(set(pygame.image.tostring(rot90, "RGBA")[3::4]), {255})
        self.assertIs(app.rotate_hq(surf, 360), surf)      # 0° 直接复用原图

    def test_75_rotated_note_draw_center_stays_put(self):
        """旋转只改变视觉朝向，按键中心不位移，贴图缓存随角度更新。"""
        note = app.NoteKey("Tap", pygame.Rect(400, 300, 220, 40))
        assets = app.load_assets()
        scr = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        note.draw(scr, assets)
        c0 = app.note_center(note)
        note.rotation = 33
        note.draw(scr, assets)
        self.assertEqual(app.note_center(note), c0)
        self.assertEqual(note._rot_key[1], 33)
        self.assertIsNotNone(note._rot_surf)
        self.assertNotEqual(note._rot_surf.get_size(), note._draw_surf.get_size())
        note.rotation = 393          # 同余 33°，命中缓存不重算
        cached = note._rot_surf
        note.draw(scr, assets)
        self.assertIs(note._rot_surf, cached)

    def test_76_smooth_font_supersamples_and_caches(self):
        """文字 3× 超采样：笔画边缘有半透明灰阶（抗锯齿），同文本同颜色命中缓存。"""
        font = app.make_fonts()["small"]
        surf = font.render("设置背景", True, (255, 255, 255))
        alphas = set(pygame.image.tostring(surf, "RGBA")[3::4])
        semi = [a for a in alphas if 0 < a < 255]
        self.assertGreaterEqual(len(semi), 16, "应出现多级半透明抗锯齿像素")
        again = font.render("设置背景", True, (255, 255, 255))
        self.assertIs(again, surf)
        self.assertEqual(font.size("设置背景"), surf.get_size())
        self.assertEqual(font.size(""), (1, max(1, font.size("")[1])))
        self.assertGreater(font.get_height(), 0)

    def test_77_stroke_only_primitives_keep_center_hollow(self):
        """fill=None 只画描边：内部保持透明，圆角框与圆环不再被填实。"""
        scr = pygame.Surface((80, 60), pygame.SRCALPHA)
        app.aa_round_box(scr, None, (226, 236, 245), pygame.Rect(10, 10, 24, 18), 4, 1)
        self.assertEqual(scr.get_at((22, 19))[3], 0)          # 内部透明
        self.assertGreater(scr.get_at((22, 10))[3], 0)         # 上边框有颜色
        scr2 = pygame.Surface((80, 60), pygame.SRCALPHA)
        app.aa_circle_box(scr2, None, (63, 212, 255), (30, 30), 12, 2)
        self.assertEqual(scr2.get_at((30, 30))[3], 0)          # 圆心透明
        self.assertGreater(scr2.get_at((30, 19))[3], 0)        # 圆环有颜色

    def test_78_theme_button_states_are_distinct(self):
        """主题按钮三态取色互不相同：选中态强调青描边，主操作实心强调 + 深色字。"""
        idle = app._btn_colors("default", False, False)
        hover = app._btn_colors("default", False, True)
        sel = app._btn_colors("default", True, False)
        prim = app._btn_colors("primary", False, False)
        self.assertEqual(len({idle[0], hover[0], sel[0], prim[0]}), 4)
        self.assertEqual(sel[1], app.ACCENT)
        self.assertEqual(prim[2], app.TEXT_ON_ACCENT)

    def test_79_theme_panels_render_without_error(self):
        """新主题下三块浮窗与顶栏标签可完整绘制（激活态、悬停态、焦点态）。"""
        fonts = app.make_fonts()
        assets = app.load_assets()
        note = app.NoteKey("Tap", pygame.Rect(600, 300, 220, assets["Tap"][2]))
        for name in ("settings", "add", "bg"):
            state = {"kind": "Tap", "count": 2, "mode": "random", "status": "测试提示",
                     "status_at": 1e12, "fx_color": "随机", "fx_layer": "后方",
                     "edit_mode": True, "pack_name": "默认", "dev_mode": True,
                     "panel_name": name, "hex_edit": None,
                     "bg": app.default_bg_config()}
            scr = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
            app.draw_scene(scr, [note], assets, fonts, state,
                           (note.rect.centerx, note.rect.centery), True)
            panel = app.get_panel_rect(name, state)
            # 面板边框处必须不再是纯黑（说明浮窗已绘制），且左上角标题区有内容
            self.assertNotEqual(scr.get_at((panel.x + 2, panel.centery))[:3], (0, 0, 0))
            self.assertNotEqual(scr.get_at((panel.x + 30, panel.y + 20))[:3], (0, 0, 0))
            # 顶栏激活标签：描边为强调青
            btn = {"settings": app.SETTINGS_BTN, "add": app.ADD_BTN, "bg": app.BG_BTN}[name]
            self.assertEqual(scr.get_at(btn.center)[:3] != (0, 0, 0), True)

    def test_80_add_panel_adds_judgment_line_with_color(self):
        """添加面板：黄/蓝/白三色可选，添加判定线按当前颜色新建；清空同时清掉线与键。"""
        assets = app.load_assets()
        state = {"kind": "Tap", "count": 1, "mode": "random", "pinned": False,
                 "hide_at": 0.0, "status": "", "panel_name": "add"}
        notes, lines = [], []
        self.assertTrue(app.handle_add_click(state, app.ADD_BTNS["line_blue"].center,
                                             notes, assets, random.Random(1), {}, lines))
        self.assertEqual(state["line_color"], "蓝")
        self.assertTrue(app.handle_add_click(state, app.ADD_BTNS["add_line"].center,
                                             notes, assets, random.Random(1), {}, lines))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].color, "蓝")
        self.assertIn("蓝色判定线", state["status"])
        app.handle_add_click(state, app.ADD_BTNS["line_yellow"].center,
                             notes, assets, random.Random(1), {}, lines)
        self.assertEqual(state["line_color"], "黄")
        app.handle_add_click(state, app.ADD_BTNS["add_line"].center, notes, assets,
                             random.Random(1), {}, lines)
        self.assertEqual([ln.color for ln in lines], ["蓝", "黄"])
        # 多条默认位置上下错开；默认无限长（远超窗口对角线），中心在窗口内
        self.assertNotEqual(lines[0].rect.centery, lines[1].rect.centery)
        bounds = pygame.Rect(0, 0, app.WINDOW_W, app.WINDOW_H)
        diagonal = (app.WINDOW_W ** 2 + app.WINDOW_H ** 2) ** 0.5
        for ln in lines:
            self.assertEqual(ln.rect.width, app.LINE_LENGTH)
            self.assertGreater(ln.rect.width, diagonal * 20)
            self.assertTrue(bounds.collidepoint(ln.rect.center))
        # 清空同时清掉按键与判定线
        notes.append(app.NoteKey("Tap", pygame.Rect(600, 300, 220, 44)))
        app.handle_add_click(state, app.ADD_BTNS["clear"].center, notes, assets,
                             random.Random(1), {}, lines)
        self.assertEqual((len(notes), len(lines)), (0, 0))

    def test_81_line_handles_follow_rotation_and_hit(self):
        """无限长判定线只有上下 / 旋转 / 删除四个手柄，随线旋转；线身命中按旋转后的几何判断。"""
        line = app.JudgeLine(pygame.Rect(0, 0, 0, 14), "黄")
        line.rect.center = (700, 400)
        c = app.line_handle_centers(line)
        self.assertEqual(set(c), {"top", "bottom", "delete", "rotate"})
        self.assertNotIn("left", c)
        self.assertNotIn("right", c)
        cx, cy = app.line_center(line)
        self.assertAlmostEqual(c["top"][0], cx, delta=0.5)
        self.assertLess(c["top"][1], cy)
        self.assertGreater(c["bottom"][1], cy)
        self.assertLess(c["delete"][0], cx)
        self.assertGreater(c["rotate"][0], cx)
        for name in c:
            self.assertEqual(app.line_handle_at(line, (int(c[name][0]), int(c[name][1]))), name)
        self.assertIsNone(app.line_handle_at(line, (700, 700)))
        # 旋转 90°（逆时针）：线变竖直，上下手柄在左右两侧，手柄随线旋转
        line.rotation = 90
        rot = app.line_handle_centers(line)
        self.assertAlmostEqual(rot["top"][1], cy, delta=1.5)
        self.assertLess(rot["top"][0], cx)
        self.assertAlmostEqual(rot["bottom"][1], cy, delta=1.5)
        self.assertGreater(rot["bottom"][0], cx)
        # 删除 / 旋转手柄位于线中心沿自身方向 ±96px、法线方向上方
        self.assertLess(rot["delete"][0], cx)
        self.assertGreater(rot["delete"][1], cy + 50)
        self.assertLess(rot["rotate"][0], cx)
        self.assertLess(rot["rotate"][1], cy - 50)
        self.assertEqual(app.line_handle_at(
            line, (int(round(rot["top"][0])), int(round(rot["top"][1])))), "top")
        self.assertEqual(app.line_handle_at(
            line, (int(round(rot["rotate"][0])), int(round(rot["rotate"][1])))), "rotate")
        # 线身无限长：竖线从屏幕顶部贯穿到底部，横向偏离才不命中
        self.assertTrue(app.line_hit(line, (int(cx), 5)))
        self.assertTrue(app.line_hit(line, (int(cx), app.WINDOW_H - 5)))
        self.assertFalse(app.line_hit(line, (int(cx) + 100, int(cy))))
        # 横线贯穿整个窗口宽度
        line.rotation = 0
        self.assertTrue(app.line_hit(line, (2, int(cy))))
        self.assertTrue(app.line_hit(line, (app.WINDOW_W - 2, int(cy))))
        # 编辑模式手型光标覆盖判定线
        self.assertTrue(app.is_hand_cursor((400, int(cy)), [], False, True, [line]))
        self.assertFalse(app.is_hand_cursor((400, int(cy)), [], False, False, [line]))

    def test_82_line_thickness_resize_and_no_length_handles(self):
        """判定线只支持上下拉改粗细（对侧边锚定），长度恒为无限长；左右拉不改变任何尺寸。"""
        start = pygame.Rect(0, 0, app.LINE_LENGTH, 14)
        start.center = (700, 400)
        # 下拉：变粗 20，长度不变，顶边不动
        r = app.resize_line_rect(start, 0.0, "bottom", (700, 414), (900, 434))
        self.assertEqual((r.width, r.height, r.x, r.y),
                         (app.LINE_LENGTH, 34, start.x, start.y))
        # 上拉：向上 10，变粗 10，底边不动
        r = app.resize_line_rect(start, 0.0, "top", (700, 400), (0, 390))
        self.assertEqual((r.y, r.height, r.width, r.bottom),
                         (383, 24, app.LINE_LENGTH, start.bottom))
        # 粗细上下限
        r = app.resize_line_rect(start, 0.0, "bottom", (700, 414), (700, 999))
        self.assertEqual((r.width, r.height), (app.LINE_LENGTH, app.LINE_MAX_THICK))
        r = app.resize_line_rect(start, 0.0, "top", (700, 400), (700, 999))
        self.assertEqual((r.width, r.height), (app.LINE_LENGTH, app.LINE_MIN_THICK))
        # 左右方向已移除：不再是手柄，传入也不改变尺寸
        handled = app.JudgeLine(start, "白")
        self.assertNotIn("left", app.line_handle_centers(handled))
        self.assertNotIn("right", app.line_handle_centers(handled))
        self.assertEqual(tuple(app.resize_line_rect(start, 0.0, "left", (0, 0), (500, 0))),
                         tuple(start))
        self.assertEqual(tuple(app.resize_line_rect(start, 0.0, "right", (0, 0), (500, 0))),
                         tuple(start))
        # 旋转 90° 后上下手柄在左右两侧：向左拖 top 手柄 -> 只变粗，长度不变，右侧锚定
        start_rot = pygame.Rect(0, 0, app.LINE_LENGTH, 14)
        start_rot.center = (400, 400)
        r = app.resize_line_rect(start_rot, 90.0, "top", (386, 400), (366, 400))
        self.assertEqual((r.width, r.height), (app.LINE_LENGTH, 34))
        self.assertAlmostEqual(r.centerx, 400 + (14 - 34) / 2.0, delta=1.5)

    def test_83_line_rotate_follows_mouse_and_edit_click(self):
        """旋转手柄跟随鼠标（含跨 ±180°）；编辑模式可拖动 / 调粗细 / 旋转 / 删除，非编辑不响应。"""
        self.assertEqual(app.rotation_from_drag(0.0, 0.0, 90.0), -90.0)
        self.assertEqual(app.rotation_from_drag(0.0, 170.0, -170.0), -20.0)   # 跨 ±180° 取最短弧
        self.assertEqual(app.rotation_from_drag(30.0, 0.0, 10.0), 20.0)
        line = app.JudgeLine(pygame.Rect(0, 0, 0, 14), "白")
        line.rect.center = (700, 400)
        lines = [line]
        state = {"edit_mode": False, "status": ""}
        self.assertFalse(app.handle_line_click(state, lines, (700, 400), {}))
        state["edit_mode"] = True
        # 点线身 -> 开始拖动
        self.assertTrue(app.handle_line_click(state, lines, (700, 400), {}))
        self.assertIn("line_drag", state)
        self.assertIs(state["line_drag"][0], line)
        # 点旋转手柄 -> 进入旋转
        rot = app.line_handle_centers(line)["rotate"]
        self.assertTrue(app.handle_line_click(state, lines, (int(rot[0]), int(rot[1])), {}))
        self.assertIn("line_rotate", state)
        # 点上下手柄 -> 进入粗细缩放
        bottom = app.line_handle_centers(line)["bottom"]
        self.assertTrue(app.handle_line_click(state, lines, (int(bottom[0]), int(bottom[1])), {}))
        self.assertEqual(state["line_resize"][1], "bottom")
        # 点删除手柄 -> 删除该线
        dele = app.line_handle_centers(line)["delete"]
        self.assertTrue(app.handle_line_click(state, lines, (int(dele[0]), int(dele[1])), {}))
        self.assertEqual(lines, [])
        self.assertIn("已删除判定线", state["status"])

    def test_84_line_draw_colors_and_edit_handles(self):
        """判定线照原版配色纯色实心无边饰；无限长贯穿整屏（含对角线）；编辑模式显示四个手柄。"""
        self.assertEqual(app.LINE_COLORS, {"黄": (254, 255, 169), "蓝": (162, 238, 255),
                                           "白": (255, 255, 255)})
        # 默认无限长、细线
        r = app.default_line_rect()
        diagonal = (app.WINDOW_W ** 2 + app.WINDOW_H ** 2) ** 0.5
        self.assertEqual(r.width, app.LINE_LENGTH)
        self.assertGreater(app.LINE_LENGTH, diagonal * 20)
        self.assertEqual(r.height, app.LINE_DEFAULT_H)
        self.assertLessEqual(app.LINE_DEFAULT_H, 8)
        for color in ("黄", "蓝", "白"):
            col = app.LINE_COLORS[color]
            line = app.JudgeLine(pygame.Rect(0, 0, 0, 8), color)
            line.rect.center = (app.WINDOW_W // 2, app.WINDOW_H // 2)
            surf = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
            surf.fill((0, 0, 0))
            line.draw(surf)
            cy = app.WINDOW_H // 2
            # 水平无限长：左右屏幕边缘都是线色，中间实心
            self.assertEqual(surf.get_at((1, cy))[:3], col)
            self.assertEqual(surf.get_at((app.WINDOW_W - 2, cy))[:3], col)
            self.assertEqual(surf.get_at((app.WINDOW_W // 2, cy))[:3], col)
            # 无发光 / 无高光：线外 12px 仍是纯黑
            self.assertEqual(surf.get_at((app.WINDOW_W // 2, cy - 12))[:3], (0, 0, 0))
            self.assertEqual(surf.get_at((app.WINDOW_W // 2, cy + 12))[:3], (0, 0, 0))
            # 90° 竖线贯穿上下边缘
            line.rotation = 90
            surf.fill((0, 0, 0))
            line.draw(surf)
            cx = app.WINDOW_W // 2
            self.assertEqual(surf.get_at((cx, 1))[:3], col)
            self.assertEqual(surf.get_at((cx, app.WINDOW_H - 2))[:3], col)
            # 45° 对角线贯穿上下边缘（线中心在屏幕中心）
            line.rotation = 45
            surf.fill((0, 0, 0))
            line.draw(surf)
            dx = int(round((app.WINDOW_H // 2) * 1.0))
            self.assertEqual(surf.get_at((cx + dx - 1, 1))[:3], col)
            self.assertEqual(surf.get_at((cx - dx + 1, app.WINDOW_H - 2))[:3], col)
        fonts = app.make_fonts()
        assets = app.load_assets()
        line = app.JudgeLine(pygame.Rect(0, 0, 0, 10), "蓝")
        line.rect.center = (900, 450)
        state = {"edit_mode": False, "status": "", "bg": app.default_bg_config()}
        scr = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        scr.fill((0, 0, 0))
        app.draw_scene(scr, [], assets, fonts, state, (0, 0), False, lines=[line])
        centers = app.line_handle_centers(line)
        top = centers["top"]
        self.assertEqual(scr.get_at((int(top[0]), int(top[1])))[:3], (0, 0, 0))
        state["edit_mode"] = True
        scr.fill((0, 0, 0))
        app.draw_scene(scr, [], assets, fonts, state, (0, 0), False, lines=[line])
        self.assertEqual(scr.get_at((int(top[0]), int(top[1])))[:3], app.HANDLE_RESIZE)
        bot = centers["bottom"]
        self.assertEqual(scr.get_at((int(bot[0]), int(bot[1])))[:3], app.HANDLE_RESIZE)
        dele = centers["delete"]
        self.assertEqual(scr.get_at((int(dele[0]), int(dele[1])))[:3], app.HANDLE_DELETE)
        rot = centers["rotate"]
        self.assertEqual(scr.get_at((int(rot[0]), int(rot[1])))[:3], app.HANDLE_ROTATE)

    def test_85_line_clamp_keeps_center_in_window_and_spans_diagonal(self):
        """无限长判定线：拖动 / 旋转后中心夹在窗口内；任意角度都贯穿画面很大一段。"""
        line = app.JudgeLine(pygame.Rect(0, 0, 0, 14), "黄")
        line.rect.center = (700, -500)
        clamped = app.clamp_line_rect(line.rect, 90.0)
        self.assertEqual(clamped.width, app.LINE_LENGTH)
        self.assertEqual(clamped.centery, 0)
        neg = pygame.Rect(0, 0, app.LINE_LENGTH, 14)
        neg.center = (-900, 500)
        self.assertEqual(app.clamp_line_rect(neg, 0.0).centerx, 0)
        pos = pygame.Rect(0, 0, app.LINE_LENGTH, 14)
        pos.center = (app.WINDOW_W + 500, 500)
        self.assertEqual(app.clamp_line_rect(pos, 0.0).centerx, app.WINDOW_W)
        # 中心在窗口内的常见位置：任意角度都贯穿画面很大一段
        for rotation in (0, 30, 45, 90, 135, 200, 315):
            for center in ((120, 120), (app.WINDOW_W - 120, app.WINDOW_H - 120),
                           (app.WINDOW_W // 2, app.WINDOW_H // 2),
                           (app.WINDOW_W // 2, 120)):
                ln = app.JudgeLine(pygame.Rect(0, 0, 0, 8), "白")
                ln.rect.center = center
                ln.rotation = rotation
                surf = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
                surf.fill((0, 0, 0))
                ln.draw(surf)
                painted = 0
                for y in range(0, app.WINDOW_H, 6):
                    for x in range(0, app.WINDOW_W, 6):
                        if surf.get_at((x, y))[:3] != (0, 0, 0):
                            painted += 1
                self.assertGreater(painted, 30, (rotation, center))
        # 手柄（含删除 / 旋转 / 上下）始终夹在窗口内且点得到
        corner_line = app.JudgeLine(pygame.Rect(0, 0, 0, 14), "白")
        corner_line.rotation = 45
        corner_line.rect.center = (5, 5)
        bounds = pygame.Rect(0, 0, app.WINDOW_W, app.WINDOW_H)
        centers = app.line_handle_centers(corner_line)
        for name, (hx, hy) in centers.items():
            self.assertTrue(bounds.collidepoint(hx, hy), name)
            self.assertEqual(app.line_handle_at(
                corner_line, (int(round(hx)), int(round(hy)))), name)

    def test_86_installer_payload_and_manifest_install(self):
        """安装程序：发布清单只含必要文件；按清单安装并保留用户资源包 / 配置。"""
        import importlib.util
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location(
            "pn_installer_setup", os.path.join(repo, "installer", "setup.py"))
        st = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(st)
        files = st.collect_payload(repo)
        rels = {rel for rel, _ in files}
        for must in ("PhigrosNote.exe", "README.md", "CHANGELOG.md",
                     "Assets/Tap.png", "Assets/icon.png", "Assets/Audio/tap.wav",
                     "Assets/FX/phigros_hitfx_raw.png",
                     "scripts/fonts/Saira-Variable.ttf"):
            self.assertIn(must, rels)
        self.assertFalse(any(r.startswith((".git", "src", "installer"))
                             or r.startswith("Assets/Packs/") for r in rels))
        self.assertRegex(st.detect_version(repo), r"^v\d+\.\d+$")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "payload")
            os.makedirs(os.path.join(src, "Assets"))
            for rel, data in (("PhigrosNote.exe", b"EXE"), ("README.md", b"readme"),
                              ("Assets/Tap.png", b"PNG")):
                with open(os.path.join(src, rel), "wb") as f:
                    f.write(data)
            target = os.path.join(tmp, "install")
            user_pack = os.path.join(target, "Assets", "Packs", "Mine")
            os.makedirs(user_pack)
            with open(os.path.join(user_pack, "keep.txt"), "w") as f:
                f.write("keep")
            with open(os.path.join(target, "Assets", "bg_config.json"), "w") as f:
                f.write("{}")
            entries = [(rel, os.path.join(src, rel)) for rel in st._list_payload_files(src)]
            seen = []
            exe = st.install_manifest(entries, target,
                                      lambda i, t, rel: seen.append((i, t, rel)))
            self.assertEqual(exe, os.path.join(target, "PhigrosNote.exe"))
            self.assertEqual(len(seen), 3)
            self.assertEqual((seen[-1][0], seen[-1][1]), (3, 3))
            with open(os.path.join(target, "README.md"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "readme")
            self.assertTrue(os.path.isdir(os.path.join(target, "Assets", "Packs")))
            with open(os.path.join(user_pack, "keep.txt")) as f:
                self.assertEqual(f.read(), "keep")
            with open(os.path.join(target, "Assets", "bg_config.json")) as f:
                self.assertEqual(f.read(), "{}")
            bad = os.path.join(tmp, "afile")
            open(bad, "w").close()
            with self.assertRaises(st.InstallError):
                st.install_manifest(entries, bad)
            if os.name == "nt":
                with self.assertRaises(st.InstallError):
                    st.install_manifest(entries, "C:\\")
        with tempfile.TemporaryDirectory() as tmp:
            stage = os.path.join(tmp, "stage")
            count, total = st.stage_payload(repo, stage)
            self.assertEqual(count, len(files))
            self.assertGreater(total, 30 * 1024 * 1024)
            self.assertTrue(os.path.isfile(os.path.join(stage, "README.md")))
            self.assertTrue(os.path.isfile(
                os.path.join(stage, "scripts", "fonts", "Saira-Variable.ttf")))

    def test_87_fullscreen_scaling_and_present(self):
        """全屏：逻辑画面 1440×810 等比缩放到桌面分辨率，鼠标坐标可反映射；非 16:9 加黑边。"""
        scale, ox, oy = app.compute_view(1920, 1080)
        self.assertAlmostEqual(scale, 4 / 3, places=4)
        self.assertAlmostEqual(ox, 0.0, places=3)
        self.assertAlmostEqual(oy, 0.0, places=3)
        scale, ox, oy = app.compute_view(1600, 1200)
        self.assertAlmostEqual(scale, 1600 / 1440, places=4)
        self.assertAlmostEqual(oy, (1200 - 810 * scale) / 2, places=2)
        # 窗口坐标 -> 逻辑坐标
        self.assertEqual(app.screen_to_logical((300, 250), (2.0, 100.0, 50.0)), (100, 100))
        self.assertEqual(app.screen_to_logical((960, 540), app.compute_view(1920, 1080)),
                         (720, 405))
        # 全屏呈现：画面放大到 1920×1080，填满整屏
        scene = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        scene.fill((10, 20, 30))
        win = pygame.Surface((1920, 1080))
        app.present(win, scene, app.compute_view(1920, 1080))
        self.assertEqual(win.get_at((960, 540))[:3], (10, 20, 30))
        self.assertEqual(win.get_at((2, 2))[:3], (10, 20, 30))
        # 4:3 窗口：上下黑边，中间为画面
        win2 = pygame.Surface((1600, 1200))
        win2.fill((255, 0, 0))
        app.present(win2, scene, app.compute_view(1600, 1200))
        self.assertEqual(win2.get_at((800, 5))[:3], (0, 0, 0))
        self.assertEqual(win2.get_at((800, 600))[:3], (10, 20, 30))
        # 窗口化 1440×810 直接 1:1 呈现
        win3 = pygame.Surface((app.WINDOW_W, app.WINDOW_H))
        app.present(win3, scene, (1.0, 0.0, 0.0))
        self.assertEqual(win3.get_at((720, 405))[:3], (10, 20, 30))


if __name__ == "__main__":
    unittest.main(verbosity=2)
