"""Comprehensive v2 unit tests: config v1->v2 migration, immutable service names,
4 API protocols, model discovery, thinking effort fallback, parallel selection,
multi-hotkey parsing, and OCR line/region merging."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from src.core.config import (
    AppConfig,
    ServiceProfile,
    normalize_endpoint_url,
    normalize_models_list_url,
)
from src.core.extractor import (
    clean_extracted_text,
    merge_ocr_lines_in_region,
    select_ocr_text_at_cursor,
)
from src.core.hotkeys import normalize_hotkey_string, parse_hotkey
from src.core.translator import ThinkTagFilter, TranslationEngine


class V2ConfigTests(unittest.TestCase):
    def test_v1_to_v2_migration_preserves_key_and_sets_low_thinking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.json"
            p.write_text(
                json.dumps(
                    {
                        "api_base_url": "https://api.deepseek.com",
                        "api_key": "sk-keep-me",
                        "model": "deepseek-flash",
                        "hotkey": "Alt+Q",
                        "capture_mode": "ocr",
                    }
                ),
                encoding="utf-8",
            )
            cfg = AppConfig.load(p)
            self.assertEqual(cfg.schema_version, 2)
            self.assertEqual(len(cfg.services), 1)
            svc = cfg.get_active_service()
            self.assertEqual(svc.api_key, "sk-keep-me")
            self.assertEqual(svc.model, "deepseek-flash")
            self.assertEqual(svc.thinking_effort, "low")
            self.assertEqual(cfg.hotkeys.hover_toggle, "Alt+Q")
            self.assertEqual(cfg.hotkeys.screenshot_translate, "Alt+S")

    def test_empty_default_immutable_name_and_exclusive_enabled_switch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.json"
            # Fresh config must have NO pre-created "默认服务"
            cfg = AppConfig()
            cfg.ensure_valid()
            self.assertEqual(cfg.services, [])
            self.assertIsNone(cfg.get_active_service())
            self.assertIsNone(cfg.get_enabled_service())
            self.assertEqual(cfg.get_translation_services(), [])

            s1 = ServiceProfile(
                name="DeepSeek 日常",
                api_protocol="openai_chat",
                api_base_url="https://api.deepseek.com",
                api_key="sk-1",
                model="deepseek-flash",
                enabled=True,
            )
            s2 = ServiceProfile(
                name="Claude 精翻",
                api_protocol="anthropic",
                api_base_url="https://api.anthropic.com",
                api_key="sk-2",
                model="claude-3-5-haiku-latest",
                thinking_effort="medium",
                enabled=True,
            )
            cfg.upsert_service(s1, set_active=True)
            cfg.upsert_service(s2, set_active=True)
            # Saving s2 as active automatically turns off s1 (strictly single-enabled!)
            self.assertEqual([s.name for s in cfg.get_translation_services()], ["Claude 精翻"])
            self.assertFalse(next(s for s in cfg.services if s.id == s1.id).enabled)
            self.assertTrue(next(s for s in cfg.services if s.id == s2.id).enabled)
            cfg.save(p)

            loaded = AppConfig.load(p)
            self.assertEqual([s.name for s in loaded.get_translation_services()], ["Claude 精翻"])

            # Enabling s1 via right toggle must automatically turn off s2!
            loaded.set_service_enabled(s1.id, True)
            self.assertEqual([s.name for s in loaded.get_translation_services()], ["DeepSeek 日常"])
            self.assertTrue(next(s for s in loaded.services if s.id == s1.id).enabled)
            self.assertFalse(next(s for s in loaded.services if s.id == s2.id).enabled)

            # Disabling the active switch leaves 0 enabled cleanly
            loaded.set_service_enabled(s1.id, False)
            self.assertEqual(loaded.get_translation_services(), [])

            # Re-enabling s2 turns on only s2
            loaded.set_service_enabled(s2.id, True)
            self.assertEqual([s.name for s in loaded.get_translation_services()], ["Claude 精翻"])

            # Attempting to rename an already-saved service must keep original name
            attempted = ServiceProfile(
                id=s2.id,
                name="非法改名",
                api_protocol="anthropic",
                api_base_url="https://api.anthropic.com",
                api_key="sk-updated",
                model="claude-sonnet-4",
                thinking_effort="high",
            )
            loaded.upsert_service(attempted, set_active=True)
            self.assertEqual(loaded.get_active_service().name, "Claude 精翻")
            self.assertEqual(loaded.get_active_service().model, "claude-sonnet-4")
            self.assertTrue(loaded.has_service_name("Claude 精翻"))

            # Verify translation_mode persists and validates
            self.assertEqual(loaded.translation_mode, "both")
            loaded.translation_mode = "pot"
            loaded.save(p)
            reloaded_mode = AppConfig.load(p)
            self.assertEqual(reloaded_mode.translation_mode, "pot")

            # Deleting all services including the last one returns cleanly to 0 services
            self.assertTrue(loaded.delete_service(s2.id))
            self.assertEqual([s.name for s in loaded.get_translation_services()], ["DeepSeek 日常"])
            self.assertTrue(loaded.delete_service(s1.id))
            self.assertEqual(loaded.services, [])
            self.assertIsNone(loaded.get_active_service())

    def test_all_protocol_urls(self) -> None:
        self.assertEqual(
            normalize_endpoint_url("openai_chat", "https://api.deepseek.com"),
            "https://api.deepseek.com/v1/chat/completions",
        )
        self.assertEqual(
            normalize_endpoint_url("openai_responses", "https://api.openai.com"),
            "https://api.openai.com/v1/responses",
        )
        self.assertEqual(
            normalize_endpoint_url("anthropic", "https://api.anthropic.com"),
            "https://api.anthropic.com/v1/messages",
        )
        self.assertEqual(
            normalize_endpoint_url("gemini", "https://generativelanguage.googleapis.com", "gemini-2.5-flash"),
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse",
        )
        self.assertEqual(
            normalize_models_list_url("openai_chat", "https://api.deepseek.com/v1/chat/completions"),
            "https://api.deepseek.com/v1/models",
        )
        self.assertEqual(
            normalize_models_list_url("gemini", "https://generativelanguage.googleapis.com"),
            "https://generativelanguage.googleapis.com/v1beta/models",
        )


class V2HotkeyAndOCRTests(unittest.TestCase):
    def test_hotkeys(self) -> None:
        self.assertEqual(parse_hotkey("Alt+S"), (0x0001, ord("S")))
        self.assertEqual(normalize_hotkey_string("ctrl+shift+d"), "Ctrl+Shift+D")
        with self.assertRaises(ValueError):
            parse_hotkey("D")

    def test_ocr_hover_and_region_merge(self) -> None:
        boxes = [
            ([[10, 10], [80, 10], [80, 30], [10, 30]], "Hello", 0.99),
            ([[90, 11], [160, 11], [160, 31], [90, 31]], "Pot!", 0.98),
            ([[10, 60], [140, 60], [140, 82], [10, 82]], "Second line", 0.97),
        ]
        self.assertEqual(select_ocr_text_at_cursor(boxes, 40, 20), "Hello Pot!")
        self.assertEqual(merge_ocr_lines_in_region(boxes), "Hello Pot!\nSecond line")
        self.assertEqual(clean_extracted_text("  12345  "), "")


class V2TranslatorTests(unittest.TestCase):
    def test_think_tag_filter(self) -> None:
        f = ThinkTagFilter()
        res = "".join(f.feed(c) for c in ["<th", "ink>abc</th", "ink>\n结果"]) + f.flush()
        self.assertEqual(res, "结果")

    def test_four_protocols_streaming_and_fetch_models_and_400_fallback(self) -> None:
        seen_bodies: list[dict] = []

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if "v1beta/models" in self.path:
                    self.wfile.write(json.dumps({"models": [{"name": "models/gemini-2.5-flash"}]}).encode())
                else:
                    self.wfile.write(json.dumps({"data": [{"id": "deepseek-flash"}, {"id": "gpt-4o-mini"}]}).encode())

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode())
                seen_bodies.append(body)

                if body.get("model") == "strict-model" and "reasoning_effort" in body:
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"error": {"message": "unsupported"}}')
                    return

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if self.path.endswith("/chat/completions"):
                    self.wfile.write(b'data: {"choices":[{"delta":{"content":"Chat OK"}}]}\n\ndata: [DONE]\n\n')
                elif self.path.endswith("/responses"):
                    self.wfile.write(b'data: {"type":"response.output_text.delta","delta":"Responses OK"}\n\n')
                elif self.path.endswith("/messages"):
                    self.wfile.write(b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Claude OK"}}\n\n')
                else:
                    self.wfile.write(b'data: {"candidates":[{"content":{"parts":[{"text":"Gemini OK"}]}}]}\n\n')

            def log_message(self, format, *args) -> None:  # noqa: A002
                return

        srv = HTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            eng = TranslationEngine()
            base = f"http://127.0.0.1:{port}"

            # 4 protocols
            for proto, model, expected in (
                ("openai_chat", "m1", "Chat OK"),
                ("openai_responses", "m2", "Responses OK"),
                ("anthropic", "m3", "Claude OK"),
                ("gemini", "gemini-2.5-flash", "Gemini OK"),
            ):
                svc = ServiceProfile(
                    name=proto, api_protocol=proto, api_base_url=base, model=model, thinking_effort="low"
                )
                txt, cached = eng.translate_stream("Hi", svc)
                self.assertEqual(txt, expected)
                self.assertFalse(cached)

            # Cache hit
            svc_c = ServiceProfile(name="openai_chat", api_protocol="openai_chat", api_base_url=base, model="m1", thinking_effort="low")
            txt2, cached2 = eng.translate_stream("Hi", svc_c)
            self.assertEqual(txt2, "Chat OK")
            self.assertTrue(cached2)

            # 400 fallback
            strict = ServiceProfile(name="s", api_protocol="openai_chat", api_base_url=base, model="strict-model", thinking_effort="low")
            txt3, _ = eng.translate_stream("Fallback", strict)
            self.assertEqual(txt3, "Chat OK")

            # Fetch models
            ok1, m_oa, _ = eng.fetch_models(svc_c)
            self.assertTrue(ok1)
            self.assertEqual(m_oa, ["deepseek-flash", "gpt-4o-mini"])
            ok2, m_gm, _ = eng.fetch_models(
                ServiceProfile(name="g", api_protocol="gemini", api_base_url=base, model="gemini-2.5-flash")
            )
            self.assertTrue(ok2)
            self.assertEqual(m_gm, ["gemini-2.5-flash"])

            eng.close()
        finally:
            srv.shutdown()
            srv.server_close()


class V3SwissUITests(unittest.TestCase):
    def test_spring_channel_and_swiss_widgets(self) -> None:
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        from src.ui.motion import SpringChannel, expo_out
        from src.ui.settings_window import SettingsWindow
        from src.ui.theme import get_theme
        from src.ui.translate_window import TranslateWindow
        from src.ui.widgets import (
            SwissDropdown,
            SwissEffortSelector,
            SwissSegmentedControl,
            SwissToggle,
        )

        # Spring physics settles cleanly
        ch = SpringChannel(value=0.0, target=1.0, stiffness=360.0, damping=34.0)
        for _ in range(120):
            if not ch.step(0.016):
                break
        self.assertAlmostEqual(ch.value, 1.0, places=2)
        self.assertAlmostEqual(expo_out(1.0), 1.0, places=5)

        app = QApplication.instance() or QApplication([])
        t_light = get_theme("light")
        t_dark = get_theme("dark")

        # Bespoke SwissDropdown (read-only + editable)
        dd = SwissDropdown(t_light, editable=False)
        dd.addItem("OpenAI", "openai_chat")
        dd.addItem("Claude", "anthropic")
        self.assertEqual(dd.currentData(), "openai_chat")
        self.assertEqual(dd.findData("anthropic"), 1)
        dd.setCurrentIndex(1)
        self.assertEqual(dd.currentText(), "Claude")
        dd.apply_theme(t_dark)

        edd = SwissDropdown(t_light, editable=True)
        edd.addItem("deepseek-chat", "deepseek-chat")
        edd.setCurrentText("custom-model-x")
        self.assertEqual(edd.currentText(), "custom-model-x")

        # LeiBox-inspired Effort Selector & Segmented Control & Toggle
        eff = SwissEffortSelector(t_light)
        self.assertEqual(eff.value(), "low")
        eff.set_value("high", animate=False)
        self.assertEqual(eff.value(), "high")

        seg = SwissSegmentedControl([("hover", "悬停"), ("pot", "Pot"), ("both", "双模式")], t_light)
        seg.set_value("pot", animate=False)
        self.assertEqual(seg.value(), "pot")

        sw = SwissToggle(t_light, checked=True)
        self.assertTrue(sw.isChecked())
        sw.setChecked(False)
        self.assertFalse(sw.isChecked())

        # SettingsWindow & TranslateWindow smoke test across empty 0-service state & populated state + repeated theme switches
        from PySide6.QtCore import QPoint

        empty_cfg = AppConfig()
        empty_cfg.ensure_valid()
        self.assertTrue(empty_cfg.auto_select_translate)
        self.assertEqual(empty_cfg.services, [])
        win = SettingsWindow(empty_cfg)
        app.processEvents()
        # With 0 saved services, name field must be unlocked so user can create their first API!
        self.assertFalse(win._service_name_edit.isReadOnly())

        # After saving a service, name field locks & theme switching stays stable
        populated_cfg = empty_cfg.clone()
        populated_cfg.upsert_service(
            ServiceProfile(
                name="我的首个 API",
                api_protocol="openai_chat",
                api_base_url="https://api.deepseek.com/v1",
                api_key="sk-test",
                model="deepseek-chat",
                enabled=True,
            ),
            set_active=True,
        )
        win.sync_from_config(populated_cfg)
        app.processEvents()
        win.apply_theme(t_dark)
        app.processEvents()
        win.sync_from_config(populated_cfg)
        app.processEvents()
        win.apply_theme(t_light)
        app.processEvents()
        win.apply_theme(t_dark)
        app.processEvents()
        self.assertEqual(win._mode_segment._theme.name, "dark")
        self.assertTrue(win._service_name_edit.isReadOnly())

        popup = TranslateWindow(populated_cfg)
        popup.apply_theme(t_dark, 15)
        popup.sync_controls(empty_cfg)  # Empty config must not crash popup
        popup.sync_controls(populated_cfg)
        popup.show_selection_popup(QPoint(200, 200), "聚合使用指标和趋势图表。", populated_cfg.get_translation_services())
        self.assertTrue(popup.is_auto_select)
        self.assertFalse(popup.is_compact_hover)
        self.assertIsInstance(popup.is_cursor_in_safe_zone(QPoint(205, 225)), bool)

        popup.close()
        win.close()
        dd.close()
        edd.close()
        eff.close()
        seg.close()
        sw.close()
        app.processEvents()


class PackagingPathTests(unittest.TestCase):
    def test_portable_vs_installed_config_path_and_resource_resolution(self) -> None:
        from unittest.mock import patch
        from src.core import config as cfg_mod

        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "GlanceApp"
            res_dir = app_dir / "_internal"
            (res_dir / "assets").mkdir(parents=True)
            ico = res_dir / "assets" / "glance.ico"
            ico.write_bytes(b"ICO")
            fake_exe = app_dir / "Glance.exe"
            fake_exe.write_bytes(b"EXE")

            fake_appdata = Path(tmp) / "AppData" / "Roaming"

            with (
                patch.object(cfg_mod.sys, "frozen", True, create=True),
                patch.object(cfg_mod.sys, "executable", str(fake_exe)),
                patch.object(cfg_mod.sys, "_MEIPASS", str(res_dir), create=True),
                patch.dict("os.environ", {"APPDATA": str(fake_appdata)}),
            ):
                # Installed mode (no portable.flag) -> %APPDATA%\Glance\config.json
                self.assertFalse(cfg_mod.is_portable_mode())
                self.assertEqual(
                    cfg_mod.get_default_config_path(),
                    fake_appdata / "Glance" / "config.json",
                )
                self.assertEqual(cfg_mod.get_resource_path("assets", "glance.ico"), ico)

                # Portable mode (portable.flag beside Glance.exe) -> <app_dir>\config.json
                (app_dir / "portable.flag").write_text("portable\n", encoding="utf-8")
                self.assertTrue(cfg_mod.is_portable_mode())
                self.assertEqual(
                    cfg_mod.get_default_config_path(),
                    app_dir / "config.json",
                )

    def test_winrt_native_offline_ocr_on_qimage(self) -> None:
        import os
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QImage, QPainter
        from PySide6.QtWidgets import QApplication
        from src.core.extractor import TextExtractor, clean_winrt_ocr_line

        self.assertEqual(clean_winrt_ocr_line("瑞 士 极 简 翻 译"), "瑞士极简翻译")
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return  # Qt offscreen plugin lacks Windows DirectWrite fonts (renders tofu boxes)

        _app = QApplication.instance() or QApplication([])
        img = QImage(420, 96, QImage.Format.Format_ARGB32)
        img.fill(QColor("#FFFFFF"))
        p = QPainter(img)
        p.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        p.setPen(QColor("#111111"))
        p.drawText(QRectF(16, 16, 388, 64), Qt.AlignmentFlag.AlignCenter, "Hello Glance OCR")
        p.end()

        extractor = TextExtractor()
        text = extractor.extract_image_ocr(img)
        self.assertTrue("Hello" in text or "Glance" in text or "OCR" in text, f"Unexpected OCR: {text!r}")


class PotDesktopProvidersTests(unittest.TestCase):
    def test_all_18_pot_desktop_protocols_registered_and_persisted(self) -> None:
        from src.core.config import API_PROTOCOLS, PROTOCOL_SPECS, get_protocol_spec

        codes = {c for c, _ in API_PROTOCOLS}
        required_from_pot = {
            "openai_chat",
            "chatglm",
            "gemini",
            "ollama",
            "alibaba",
            "baidu",
            "baidu_field",
            "caiyun",
            "tencent",
            "transmart",
            "volcengine",
            "niutrans",
            "google",
            "bing",
            "bing_dict",
            "deepl",
            "youdao",
            "cambridge_dict",
            "yandex",
            "lingva",
            "openai_responses",
            "anthropic",
        }
        self.assertTrue(required_from_pot.issubset(codes))
        for code in required_from_pot:
            self.assertIn(code, PROTOCOL_SPECS)

        # DeepL dynamic spec variants
        self.assertFalse(get_protocol_spec("deepl", "free").show_key)
        self.assertTrue(get_protocol_spec("deepl", "api").key_required)
        self.assertTrue(get_protocol_spec("deepl", "deeplx").url_required)

        # Round-trip save/load preserves api_id and service_option
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "cfg.json"
            cfg = AppConfig()
            cfg.upsert_service(
                ServiceProfile(
                    name="百度领域",
                    api_protocol="baidu_field",
                    api_id="20260001",
                    api_key="sec-xyz",
                    service_option="finance",
                )
            )
            cfg.save(cfg_path)
            loaded = AppConfig.load(cfg_path)
            svc = loaded.get_active_service()
            self.assertIsNotNone(svc)
            self.assertEqual(svc.api_id, "20260001")
            self.assertEqual(svc.api_key, "sec-xyz")
            self.assertEqual(svc.service_option, "finance")
            self.assertIn("finance", svc.short_meta())

    def test_signing_and_html_parsers(self) -> None:
        from src.core.pot_providers import (
            build_zhipu_auth_header,
            parse_bing_dict_html,
            parse_cambridge_dict_html,
            sign_aliyun_pop,
            sign_tencent_tc3,
            sign_volcengine_v4,
            youdao_truncate,
        )

        # Zhipu HS256 JWT has 3 base64url segments
        jwt_tok = build_zhipu_auth_header("myid.mysecret")
        self.assertEqual(len(jwt_tok.split(".")), 3)
        self.assertEqual(build_zhipu_auth_header("plainkey"), "Bearer plainkey")

        # Aliyun POP signature is base64
        canon, sig = sign_aliyun_pop({"AccessKeyId": "ak", "SourceText": "a!b*c"}, "secret")
        self.assertIn("%21", canon)
        self.assertIn("%2A", canon)
        self.assertTrue(len(sig) > 10)

        # Tencent TC3 & Volcengine V4 auth headers
        tc3 = sign_tencent_tc3("sid", "skey", "tmt.tencentcloudapi.com", '{"a":1}', 1700000000)
        self.assertTrue(tc3.startswith("TC3-HMAC-SHA256 Credential=sid/"))
        volc, bhash = sign_volcengine_v4(
            "ak", "sk", "open.volcengineapi.com", "Action=TranslateText&Version=2020-06-01",
            '{"TargetLanguage":"zh","TextList":["hi"]}', "20261222T080000Z",
        )
        self.assertTrue(volc.startswith("HMAC-SHA256 Credential=ak/20261222/cn-north-1/translate/request"))
        self.assertEqual(len(bhash), 64)

        # Youdao truncate
        self.assertEqual(youdao_truncate("hello"), "hello")
        long_q = "abcdefghijklmnopqrstuvwxyz"
        self.assertEqual(youdao_truncate(long_q), "abcdefghij26qrstuvwxyz")

        # Bing Dict HTML parser
        bing_html = (
            '<div class="qdef"><div class="hd_prUS b_primtxt">美&#160;[heˈləʊ]</div>'
            '<ul><li><span class="pos">int.</span><span class="def b_regtxt">'
            '<a>你好</a><span>；</span><a>喂</a></span></li></ul>'
            '<div class="hd_if">复数：hellos</div></div><div class="se_div"></div>'
        )
        b_out = parse_bing_dict_html(bing_html)
        self.assertIn("[heˈləʊ]", b_out)
        self.assertIn("你好；喂", b_out)
        self.assertIn("hellos", b_out)

        # Cambridge Dict HTML parser
        cam_html = (
            '<div class="pr entry-body__el">'
            '<span class="dpron-i"><span class="region">uk</span><span class="pron">/həˈləʊ/</span></span>'
            '<div class="posgram">exclamation</div>'
            '<div class="sense-body dsense_b"><div class="def-block ddef_block">'
            '<div class="def-body ddef_b"><span class="trans dtrans dtrans-se break-cj">你好；喂</span></div>'
            '</div></div></div>'
        )
        c_out = parse_cambridge_dict_html(cam_html)
        self.assertIn("UK /həˈləʊ/", c_out)
        self.assertIn("exclamation", c_out)
        self.assertIn("你好", c_out)

    def test_all_pot_providers_end_to_end_via_mock_http(self) -> None:
        class PotMockHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                if self.path.startswith("/ollama/api/tags"):
                    body = json.dumps({"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.2:3b"}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/alibaba"):
                    body = json.dumps({"Code": "200", "Data": {"Translated": "阿里译文"}})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/baidu_field"):
                    if "domain=finance" not in self.path:
                        self.send_response(400)
                        self.end_headers()
                        return
                    body = json.dumps({"trans_result": [{"dst": "百度金融译文"}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/baidu"):
                    body = json.dumps({"trans_result": [{"dst": "百度译文"}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/youdao"):
                    body = json.dumps({"translation": ["有道译文"]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/google/translate_a/single"):
                    body = json.dumps([[["谷歌译文", "hello", None, None, 10]], None, "en"])
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/bing/translate/auth"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.end_headers()
                    self.wfile.write(b"fake-edge-jwt")
                elif self.path.startswith("/bingdict"):
                    body = json.dumps({
                        "value": [{
                            "meaningGroups": [
                                {"partsOfSpeech": [{"name": "美", "description": "发音"}],
                                 "meanings": [{"richDefinitions": [{"fragments": [{"text": "[heˈloʊ]"}]}]}]},
                                {"partsOfSpeech": [{"name": "int.", "description": "快速释义"}],
                                 "meanings": [{"richDefinitions": [{"fragments": [{"text": "你好"}]}]}]},
                            ]
                        }]
                    })
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/cambridge/search/direct"):
                    html = (
                        '<div class="pr entry-body__el"><span class="dpron-i">'
                        '<span class="region">us</span><span class="pron">/həˈloʊ/</span></span>'
                        '<div class="posgram">n.</div><div class="sense-body dsense_b">'
                        '<div class="def-block ddef_block"><div class="def-body ddef_b">'
                        '<span class="trans dtrans dtrans-se break-cj">问候</span></div></div></div></div>'
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(html.encode())
                elif self.path.startswith("/lingva/api/v1/"):
                    body = json.dumps({"translation": "Lingva译文"})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                _raw = self.rfile.read(length)
                if self.path.startswith("/chatglm/chat/completions"):
                    auth = self.headers.get("Authorization", "")
                    if len(auth.split(".")) != 3:
                        self.send_response(401)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write('data: {"choices":[{"delta":{"content":"智谱译文"}}]}\n\n'.encode("utf-8"))
                    self.wfile.write(b"data: [DONE]\n\n")
                elif self.path.startswith("/ollama/api/chat"):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson")
                    self.end_headers()
                    self.wfile.write('{"message":{"content":"本地"},"done":false}\n'.encode("utf-8"))
                    self.wfile.write('{"message":{"content":"模型"},"done":true}\n'.encode("utf-8"))
                elif self.path.startswith("/caiyun"):
                    body = json.dumps({"target": ["彩云译文"]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/tencent"):
                    body = json.dumps({"Response": {"TargetText": "腾讯译文", "Source": "en"}})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/transmart"):
                    body = json.dumps({"auto_translation": ["交互译文"]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/volcengine"):
                    body = json.dumps({"TranslationList": [{"Translation": "火山译文"}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/niutrans"):
                    body = json.dumps({"tgt_text": "小牛译文"})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/bing/translate"):
                    body = json.dumps([{"translations": [{"text": "必应译文"}]}])
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/deepl_free"):
                    body = json.dumps({"result": {"texts": [{"text": "DeepL免费译文"}]}})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/deepl_api"):
                    body = json.dumps({"translations": [{"text": "DeepL官方译文"}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/deeplx"):
                    body = json.dumps({"data": "DeepLX译文"})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                elif self.path.startswith("/yandex"):
                    body = json.dumps({"code": 200, "text": ["Yandex译文"]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body.encode())
                else:
                    self.send_response(404)
                    self.end_headers()

        server = HTTPServer(("127.0.0.1", 0), PotMockHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        engine = TranslationEngine()
        base = f"http://127.0.0.1:{port}"
        try:
            cases = [
                (ServiceProfile(name="zhipu", api_protocol="chatglm", api_base_url=f"{base}/chatglm", api_key="id1.sec1", model="glm-4-flash"), "hello", "智谱译文"),
                (ServiceProfile(name="ollama", api_protocol="ollama", api_base_url=f"{base}/ollama", model="qwen2.5:7b"), "hello", "本地模型"),
                (ServiceProfile(name="ali", api_protocol="alibaba", api_base_url=f"{base}/alibaba", api_id="ak", api_key="sk"), "hello", "阿里译文"),
                (ServiceProfile(name="bd", api_protocol="baidu", api_base_url=f"{base}/baidu", api_id="app", api_key="sec"), "hello", "百度译文"),
                (ServiceProfile(name="bdf", api_protocol="baidu_field", api_base_url=f"{base}/baidu_field", api_id="app", api_key="sec", service_option="finance"), "hello", "百度金融译文"),
                (ServiceProfile(name="cy", api_protocol="caiyun", api_base_url=f"{base}/caiyun", api_key="tok"), "hello", "彩云译文"),
                (ServiceProfile(name="tc", api_protocol="tencent", api_base_url=f"{base}/tencent", api_id="sid", api_key="skey"), "hello", "腾讯译文"),
                (ServiceProfile(name="tm", api_protocol="transmart", api_base_url=f"{base}/transmart"), "hello", "交互译文"),
                (ServiceProfile(name="vc", api_protocol="volcengine", api_base_url=f"{base}/volcengine", api_id="ak", api_key="sk"), "hello", "火山译文"),
                (ServiceProfile(name="nt", api_protocol="niutrans", api_base_url=f"{base}/niutrans", api_key="key"), "hello", "小牛译文"),
                (ServiceProfile(name="yd", api_protocol="youdao", api_base_url=f"{base}/youdao", api_id="app", api_key="sec"), "hello", "有道译文"),
                (ServiceProfile(name="gg", api_protocol="google", api_base_url=f"{base}/google"), "hello", "谷歌译文"),
                (ServiceProfile(name="bg", api_protocol="bing", api_base_url=f"{base}/bing"), "hello", "必应译文"),
                (ServiceProfile(name="bdct", api_protocol="bing_dict", api_base_url=f"{base}/bingdict"), "hello", "你好"),
                (ServiceProfile(name="dlf", api_protocol="deepl", api_base_url=f"{base}/deepl_free", service_option="free"), "hello", "DeepL免费译文"),
                (ServiceProfile(name="dla", api_protocol="deepl", api_base_url=f"{base}/deepl_api", api_key="k:fx", service_option="api"), "hello", "DeepL官方译文"),
                (ServiceProfile(name="dlx", api_protocol="deepl", api_base_url=f"{base}/deeplx", service_option="deeplx"), "hello", "DeepLX译文"),
                (ServiceProfile(name="cam", api_protocol="cambridge_dict", api_base_url=f"{base}/cambridge"), "hello", "问候"),
                (ServiceProfile(name="yx", api_protocol="yandex", api_base_url=f"{base}/yandex"), "hello", "Yandex译文"),
                (ServiceProfile(name="lv", api_protocol="lingva", api_base_url=f"{base}/lingva"), "hello", "Lingva译文"),
            ]
            for svc, sample, expected in cases:
                out, cached = engine.translate_stream(sample, svc, use_cache=False)
                self.assertIn(expected, out, f"Failed for {svc.api_protocol}: got {out!r}")
                self.assertFalse(cached)

            # Ollama /api/tags fetch_models
            ok, models, _ = engine.fetch_models(
                ServiceProfile(name="ollama", api_protocol="ollama", api_base_url=f"{base}/ollama")
            )
            self.assertTrue(ok)
            self.assertEqual(models, ["llama3.2:3b", "qwen2.5:7b"])
        finally:
            engine.close()
            server.shutdown()
            server.server_close()

    def test_settings_window_dynamic_fields_for_pot_protocols(self) -> None:
        from PySide6.QtWidgets import QApplication
        from src.ui.settings_window import SettingsWindow

        app = QApplication.instance() or QApplication([])
        win = SettingsWindow(AppConfig())
        try:
            # Nav item 02 is renamed to 接口服务, subdivided into API 服务 (api) & 接口翻译 (interface)
            self.assertEqual(win._NAV_ITEMS[1], ("02", "接口服务"))
            self.assertEqual(win._service_group, "api")
            # API 服务 tab only lists LLM protocols (6)
            api_protos = {win._protocol_combo.itemData(i) for i in range(win._protocol_combo.count())}
            self.assertIn("openai_chat", api_protos)
            self.assertIn("chatglm", api_protos)
            self.assertIn("ollama", api_protos)
            self.assertNotIn("bing", api_protos)
            self.assertNotIn("baidu", api_protos)

            # Switch sub-tab to 接口翻译 (interface)
            win._on_service_group_changed("interface")
            app.processEvents()
            self.assertEqual(win._service_group, "interface")
            iface_protos = {win._protocol_combo.itemData(i) for i in range(win._protocol_combo.count())}
            self.assertIn("bing", iface_protos)
            self.assertIn("google", iface_protos)
            self.assertIn("baidu_field", iface_protos)
            self.assertIn("cambridge_dict", iface_protos)
            self.assertNotIn("openai_chat", iface_protos)
            self.assertNotIn("ollama", iface_protos)

            # Bing free service: hides url/id/key/model/thinking, allows collecting with name only
            idx = win._protocol_combo.findData("bing")
            self.assertGreaterEqual(idx, 0)
            win._protocol_combo.setCurrentIndex(idx)
            app.processEvents()
            self.assertFalse(win._base_url_box.isVisibleTo(win))
            self.assertFalse(win._api_id_box.isVisibleTo(win))
            self.assertFalse(win._api_key_box.isVisibleTo(win))
            self.assertFalse(win._model_box.isVisibleTo(win))
            self.assertFalse(win._thinking_box.isVisibleTo(win))
            win._service_name_edit.setText("必应免费")
            collected = win._collect_service_form(as_new=True)
            self.assertIsNotNone(collected)
            self.assertEqual(collected.api_protocol, "bing")

            # Baidu Field: shows option + id + key, hides url/model/thinking
            idx = win._protocol_combo.findData("baidu_field")
            win._protocol_combo.setCurrentIndex(idx)
            app.processEvents()
            self.assertTrue(win._option_box.isVisibleTo(win))
            self.assertTrue(win._api_id_box.isVisibleTo(win))
            self.assertTrue(win._api_key_box.isVisibleTo(win))
            self.assertFalse(win._model_box.isVisibleTo(win))

            # DeepL mode toggle: free -> api -> deeplx
            idx = win._protocol_combo.findData("deepl")
            win._protocol_combo.setCurrentIndex(idx)
            app.processEvents()
            self.assertFalse(win._api_key_box.isVisibleTo(win))
            self.assertFalse(win._base_url_box.isVisibleTo(win))
            win._option_combo.setCurrentIndex(win._option_combo.findData("api"))
            app.processEvents()
            self.assertTrue(win._api_key_box.isVisibleTo(win))
            win._option_combo.setCurrentIndex(win._option_combo.findData("deeplx"))
            app.processEvents()
            self.assertTrue(win._base_url_box.isVisibleTo(win))
            self.assertFalse(win._api_key_box.isVisibleTo(win))

            # Mixed config with 1 AI API + 1 Interface service filters each sub-tab cleanly
            mixed_cfg = AppConfig()
            mixed_cfg.upsert_service(
                ServiceProfile(
                    name="DeepSeek-AI",
                    api_protocol="openai_chat",
                    api_base_url="https://api.deepseek.com/v1",
                    api_key="sk-1",
                    model="deepseek-chat",
                )
            )
            mixed_cfg.upsert_service(
                ServiceProfile(name="必应直连", api_protocol="bing")
            )
            win.sync_from_config(mixed_cfg)
            app.processEvents()
            # Active is 必应直连 -> auto-lands on 接口翻译 tab with 1 item
            self.assertEqual(win._service_group, "interface")
            self.assertEqual(win._drawer_service_combo.count(), 1)
            self.assertEqual(win._overview_service_combo.count(), 2)
            # Switching to API 服务 tab shows DeepSeek-AI only and keeps its locked name
            win._on_service_group_changed("api")
            app.processEvents()
            self.assertEqual(win._drawer_service_combo.count(), 1)
            self.assertEqual(win._service_name_edit.text(), "DeepSeek-AI")
            self.assertTrue(win._service_name_edit.isReadOnly())
        finally:
            win.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
