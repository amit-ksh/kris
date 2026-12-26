"""Drawing and websites: odd model answers are dropped, shapes stay in the canvas, and the risky cases ask or are refused."""
import json
import threading
import tempfile
import pathlib
import unittest

from app import draw, local, safety, svg
from app.agent import Agent
from app.config import Settings
from app.platforms.base import Platform, Snapshot
from app.platforms.files import Files
from app.providers import ProviderError


def call(name, **args):
    return {"content": "", "tool_calls": [{"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


class Canvas(Platform):
    def __init__(self, title="Untitled - Paint"):
        self.title, self.drawn, self.opened = title, [], []

    def window_title(self):
        return self.title

    def snapshot(self):
        return Snapshot(self.title, [])

    def canvas(self):
        return (100, 200, 400, 300)

    def draw(self, strokes, stopped=None):
        self.drawn += strokes

    def open_url(self, url):
        self.opened.append(url)


SVG = '<svg viewBox="0 0 400 400"><rect x="0" y="0" width="400" height="400"/><circle cx="200" cy="200" r="90"/>' \
      '<path d="M0 0 L400 400 C 300 100 100 100 0 400 Z"/></svg>'


class Artist:
    def __init__(self, *calls):
        self.calls, self.offered = list(calls), []

    def chat(self, messages, tools):
        self.offered.append([t["function"]["name"] for t in tools])
        return self.calls.pop(0) if self.calls else call("finish", summary="Done.")

    def sketch(self, messages, attempt=0):
        return SVG


def run(task, model, platform, answer=True):
    asked = []
    settings = Settings(pathlib.Path(tempfile.mkdtemp()) / "s.json")
    agent = Agent(model, platform, Files({"documents": pathlib.Path(tempfile.mkdtemp())}), settings, None)

    def emit(event):
        if event["type"] == "approval":
            asked.append(event["title"])
            threading.Timer(0.02, agent.reply, (event["id"], answer)).start()

    agent.emit = emit
    agent.run(task)
    return asked


class Art(unittest.TestCase):
    def test_every_kind_of_line_is_read(self):
        lines = svg.strokes('<path d="M10 10 h 20 v 20 H 10 Z M50,50 q 10 -10 20 0 t 20 0 s 5 5 10 0 a 5 5 0 0 1 10 0"/>'
                            '<line x1="1" y1="2" x2="3" y2="4"/><polygon points="0,0 4,0 4,4"/><ellipse cx="5" cy="5" rx="2" ry="1"/>')
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], [(10, 10), (30, 10), (30, 30), (10, 30), (10, 10)])
        self.assertAlmostEqual(lines[1][-1][0], 110, delta=0.01)
        self.assertEqual(lines[3][-1], lines[3][0])

    def test_broken_or_hostile_text_draws_what_it_can_and_never_raises(self):
        for text in ("", "I cannot draw", '<path d="M 1"/>', '<path d="L L L"/>', '<circle r="-3"/>', '<rect width="0" height="4"/>',
                     '<path d="M0 0 C 1 2"/>', '<!DOCTYPE x [<!ENTITY a "b">]><path d="M0 0 A 0 0 0 0 0 0 0"/>'):
            svg.strokes(text)
        self.assertEqual(draw.strokes("<path d='M0 0 L 1e999 5 L 5 5'/>")[0], [(0.0, 0.0), (5.0, 5.0)])

    def test_the_picture_is_scaled_onto_the_sheet_and_limited(self):
        drawn = draw.strokes(SVG)
        points = [p for stroke in drawn for p in stroke]
        self.assertTrue(all(0 <= x <= 100 and 0 <= y <= 100 for x, y in points))
        self.assertEqual(drawn[0], [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)])
        many = '<circle cx="5" cy="5" r="4"/>' * 1000
        self.assertLessEqual(sum(map(len, draw.strokes(many))), draw.MOST_POINTS)

    def test_the_sheet_fits_inside_the_canvas_without_stretching(self):
        self.assertEqual(draw.fit([[(0, 0), (100, 100)]], (100, 200, 400, 300)), [[(150, 200), (450, 500)]])

    def test_a_model_that_cannot_draw_is_tried_twice_then_reported(self):
        tried = []

        class Nothing:
            def sketch(self, messages, attempt=0):
                tried.append(attempt)
                return "I cannot draw"

        self.assertRaises(ProviderError, draw.design, Nothing(), "a cat")
        self.assertEqual(tried, [0, 1])

    def test_pictures_are_saved_and_never_overwritten(self):
        folder = pathlib.Path(tempfile.mkdtemp())
        first = draw.save(draw.strokes(SVG), "Lord Ganesha: seated!", folder)
        second = draw.save(draw.strokes(SVG), "Lord Ganesha: seated!", folder)
        self.assertNotEqual(first, second)
        self.assertEqual(first.parent, folder / "Kris")
        self.assertTrue(first.name.startswith("lord-ganesha-seated-") and first.stat().st_size > 1000)
        self.assertIn("<polyline", first.with_suffix(".svg").read_text(encoding="utf-8"))

    def test_plain_drawing_requests_are_recognised(self):
        for task, expected in (("draw Lord Ganesha in paint", ("Lord Ganesha", "paint")),
                               ("open paint and draw the Mona Lisa", ("the Mona Lisa", "paint")),
                               ("draw a peacock on excalidraw", ("a peacock", "excalidraw")),
                               ("paint mein ek ghar banao", ("ek ghar", "paint")),
                               ("Please draw a flower.", ("a flower", "paint")),
                               ("Open https://excalidraw.com and draw a peacock feather there", ("a peacock feather", "excalidraw"))):
            self.assertEqual(local.drawing(task), expected, task)
        for task in ("draw a conclusion from my notes", "open paint", "draw a cat and then email it to Asha", "make a folder"):
            self.assertIsNone(local.drawing(task), task)

    def test_the_fixed_sequence_opens_draws_and_says_where_it_saved(self):
        platform = Canvas("Notes - Notepad")
        platform.open_app = lambda name: setattr(platform, "title", "Untitled - Paint")
        artist = local.drawing_steps("draw a boat in paint", platform.window_title(), Artist())
        asked = run("draw a boat in paint", artist, platform)
        self.assertEqual(asked, [])
        self.assertTrue(platform.drawn)
        self.assertEqual(artist.steps, [])

    def test_where_drawing_is_allowed(self):
        self.assertEqual(safety.check("draw", {}, None, "Untitled - Paint")[0], "allow")
        self.assertEqual(safety.check("draw", {}, None, "Excalidraw - Microsoft Edge")[0], "allow")
        self.assertEqual(safety.check("draw", {}, None, "My Board - Editor")[0], "ask")
        for window in ("Pictures [files]", "Command Prompt", "HDFC NetBanking"):
            self.assertEqual(safety.check("draw", {}, None, window)[0], "refuse", window)
        self.assertEqual(safety.check("draw", {}, None, "family.png - Paint")[0], "ask")

    def test_only_plain_web_addresses_and_always_with_your_yes(self):
        self.assertEqual(safety.check("open_website", {"url": "https://excalidraw.com"})[0], "ask")
        for url in ("http://x.com", "file:///C:/x", "javascript:alert(1)", "https://user:pw@x.com", "https://a.com/x y",
                    "ms-settings:display", r"C:\Windows\notepad.exe", "https://" + "a" * 400 + ".com", ""):
            self.assertEqual(safety.check("open_website", {"url": url})[0], "refuse", url)


class InTheLoop(unittest.TestCase):
    def test_the_drawing_tools_are_offered_only_when_the_task_is_about_them(self):
        model = Artist()
        run("open calculator", model, Canvas())
        self.assertNotIn("draw", model.offered[0])
        self.assertNotIn("open_website", model.offered[0])
        model = Artist()
        run("open excalidraw and draw a house", model, Canvas())
        self.assertLessEqual({"draw", "open_website"}, set(model.offered[0]))

    def test_it_draws_inside_the_canvas_and_asks_before_a_website(self):
        platform = Canvas()
        model = Artist(call("open_website", url="https://excalidraw.com"), call("draw", what="a box"))
        asked = run("draw a box on excalidraw.com", model, platform)
        self.assertEqual(platform.opened, ["https://excalidraw.com"])
        self.assertIn("excalidraw.com", asked[0])
        points = [p for stroke in platform.drawn for p in stroke]
        self.assertTrue(points and all(100 <= x <= 500 and 200 <= y <= 500 for x, y in points))

    def test_one_action_repeated_over_and_over_ends_the_task(self):
        model = Artist(*[call("press_keys", keys="tab", progress=str(i)) for i in range(20)])
        platform = Canvas("Editor")
        platform.press_keys = lambda keys: platform.drawn.append(keys)
        run("press tab", model, platform)
        self.assertEqual(len(platform.drawn), 5)

    def test_a_declined_website_is_not_opened(self):
        platform = Canvas()
        run("open example.com", Artist(call("open_website", url="https://example.com")), platform, answer=False)
        self.assertEqual(platform.opened, [])


if __name__ == "__main__":
    unittest.main()
