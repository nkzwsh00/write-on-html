"""Drives the real page. Needs Playwright.

BROWSER picks chromium, firefox or webkit; BROWSER_CHANNEL=chrome uses an installed Chrome.
"""
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import write_on_html as app

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    raise unittest.SkipTest("Playwright is not installed")

PAGE = """<!doctype html><body><h1>Report</h1><p id="a">The quick brown fox.</p>
<p id="b">The second paragraph.</p><button onclick="document.title='pressed'">Press</button></body>"""


class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        play = sync_playwright().start()
        cls.addClassCleanup(play.stop)
        cls.browser = getattr(play, os.environ.get("BROWSER") or "chromium").launch(channel=os.environ.get("BROWSER_CHANNEL"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.file = base / "site/report.html"
        self.file.parent.mkdir()
        self.file.write_text(PAGE)
        self.env = {**os.environ, "XDG_DATA_HOME": str(base / "data")}
        for name, value in (("DATA", base / "data/write-on-html"), ("STORE", base / "data/write-on-html/comments.json")):
            patcher = patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        server = self.server = app.make_server(self.file, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/report.html"

    def visit(self, locale="en-US"):
        context = self.browser.new_context(locale=locale)
        self.addCleanup(context.close)
        page = context.new_page()
        self.errors = []
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        page.goto(self.url)
        return page

    def button(self, page, name):
        return page.get_by_role("button", name=name, exact=True)

    def cli(self, *args):
        return subprocess.run([sys.executable, app.__file__, *map(str, args)], text=True, timeout=20,
                              capture_output=True, check=True, env=self.env).stdout

    def pick(self, page, selector, text):
        page.locator(".pick").click()
        page.locator(selector).click()
        page.get_by_role("textbox").fill(text)
        self.button(page, "Add").click()

    def test_comment_fix_and_answer(self):
        page = self.visit()
        self.pick(page, "body > button", "Make it bigger")
        self.assertEqual(page.title(), "")  # picking did not press the page's own button
        self.button(page, "Send 1").click()
        expect(self.button(page, "Send 1")).to_be_hidden()
        received = self.cli("wait", self.file)
        self.assertIn("User: Make it bigger", received)
        self.assertIn("<button", received)

        self.file.write_text(PAGE.replace("Press<", "PRESS<"))
        self.button(page, "Show update").click()
        expect(page.get_by_text("PRESS")).to_be_visible()
        self.cli("reply", received.split()[1], "Which size?")
        self.button(page, "Comment 1").click()
        expect(page.get_by_text("Which size?")).to_be_visible()
        self.cli("done", received.split()[1])
        expect(self.button(page, "Comment 1")).to_have_count(0)

    def test_selected_text_is_found_again_after_edits(self):
        page = self.visit()
        page.evaluate("""() => { const r = document.createRange(), n = document.querySelector('#a').firstChild;
            r.setStart(n, 4); r.setEnd(n, 15); getSelection().addRange(r); }""")
        page.locator(".add").click()
        page.get_by_role("textbox").fill("Which fox?")
        self.button(page, "Add").click()
        self.button(page, "Send 1").click()
        self.assertIn("Selected text: quick brown", self.cli("wait", self.file))
        self.file.write_text(PAGE.replace("<h1>", "<p>A new quick brown start.</p><h1>").replace(' id="a"', ""))
        page.reload()
        expect(self.button(page, "Comment 1")).to_be_visible()
        owner = page.evaluate("[...CSS.highlights.get('write-on-html')][0].startContainer.data")
        self.assertEqual(owner, "The quick brown fox.")

    def test_reports_a_lost_place(self):
        page = self.visit()
        self.pick(page, "#b", "Remove this")
        expect(self.button(page, "Send 1")).to_be_visible()
        self.file.write_text("<!doctype html><body><h1>Report</h1></body>")
        page.reload()
        self.button(page, "List 1").click()
        expect(page.get_by_text("place not found")).to_be_visible()

    def test_bar_is_small_and_moves_out_of_the_way(self):
        page = self.visit()
        bar, pick = page.locator(".bar"), self.button(page, "Comment")
        size = bar.bounding_box()
        self.assertLessEqual(max(size["width"], size["height"]), 36)
        pick.hover()
        page.mouse.down()
        page.mouse.move(200, 150, steps=5)
        page.mouse.up()
        for _ in range(2):  # it stays there after a reload
            box = bar.bounding_box()
            self.assertEqual((box["x"], box["y"]), (12, 12))
            expect(pick).to_have_attribute("aria-pressed", "false")  # dragging is not clicking
            page.reload()
        self.pick(page, "#b", "Shorter")
        expect(self.button(page, "List 1")).to_be_visible()

    def test_same_text_twice_keeps_to_the_chosen_one(self):
        self.file.write_text("<!doctype html><body>" + "<div><p>%s</p></div>" % ("same words " * 20) * 3)
        page = self.visit()
        page.evaluate("""() => { const r = document.createRange(), n = document.querySelectorAll('p')[1].firstChild;
            r.setStart(n, 110); r.setEnd(n, 120); getSelection().addRange(r); }""")
        page.locator(".add").click()
        page.get_by_role("textbox").fill("This one")
        self.button(page, "Add").click()
        expect(self.button(page, "Comment 1")).to_be_visible()
        index = page.evaluate("""() => [...document.querySelectorAll('p')].indexOf(
            [...CSS.highlights.get('write-on-html')][0].startContainer.parentElement)""")
        self.assertEqual(index, 1)
        # The page redraws the same text: the mark comes back.
        page.evaluate("() => { const p = document.querySelectorAll('p')[1]; p.textContent = p.textContent; }")
        page.wait_for_function("![...CSS.highlights.get('write-on-html')][0].collapsed", timeout=6000)

    def test_emoji_at_the_cut_can_be_saved(self):
        self.file.write_text(f"<!doctype html><meta charset=utf-8><body><p id=b>{'x' * 159}😀 end</p>")
        page = self.visit()
        self.pick(page, "#b", "Shorter 😀")
        expect(self.button(page, "Send 1")).to_be_visible()

    def test_long_thread_stays_on_screen(self):
        self.file.write_text(PAGE.replace("<button", "<button style='position:fixed;bottom:80px'"))
        page = self.visit()
        self.pick(page, "body > button", "line\n" * 40)
        self.button(page, "Comment 1").click()
        box = self.button(page, "Delete").bounding_box()
        self.assertLess(box["y"] + box["height"], page.viewport_size["height"])

    def test_old_selection_is_not_mixed_in(self):
        page = self.visit()
        page.evaluate("getSelection().selectAllChildren(document.querySelector('#a'))")
        self.pick(page, "body > button", "Remove")
        expect(self.button(page, "Send 1")).to_be_visible()
        with app.store() as threads:
            self.assertEqual(threads[0]["anchor"]["selector"], "body > button")

    def test_slow_save_loses_nothing(self):
        page = self.visit()
        self.pick(page, "#b", "First")
        self.button(page, "Comment 1").click()
        page.route("**/__write-on-html/", lambda route: (page.wait_for_timeout(600), route.continue_()))
        text = page.get_by_role("textbox")
        text.fill("Second")
        self.button(page, "Reply").click()
        self.assertFalse(text.is_editable())
        expect(text).to_be_editable()
        expect(text).to_have_value("")

    def test_done_button_follows_the_status(self):
        page = self.visit()
        self.pick(page, "#b", "First")
        self.button(page, "Send 1").click()
        id = self.cli("wait", self.file).split()[1]
        self.button(page, "Comment 1").click()
        expect(self.button(page, "Done")).to_be_visible()
        self.cli("done", id)
        expect(self.button(page, "Done")).to_be_hidden()

    def test_tab_of_another_project_stops(self):
        page = self.visit()
        other = self.file.parent.parent / "other"
        other.mkdir()
        (other / "report.html").write_text(PAGE)
        self.server.RequestHandlerClass.root = other
        expect(page.get_by_text("This tab is out of date")).to_be_visible()

    def test_japanese(self):
        page = self.visit("ja-JP")
        self.button(page, "コメントする").click()
        page.locator("#b").click()
        expect(page.get_by_placeholder("Ctrl+Enter で追加")).to_be_visible()
        page.get_by_role("textbox").fill("短く")
        self.button(page, "追加").click()
        expect(self.button(page, "1件を送る")).to_be_visible()


if __name__ == "__main__":
    unittest.main()
