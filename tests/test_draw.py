"""Drawing and websites: odd model answers are dropped, shapes stay in the canvas, and the risky cases ask or are refused."""
import json
import threading
import tempfile
import pathlib
import unittest

from app import draw, safety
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


class Artist:
    def __init__(self, *calls):
        self.calls, self.offered = list(calls), []

    def chat(self, messages, tools):
        self.offered.append([t["function"]["name"] for t in tools])
        return self.calls.pop(0) if self.calls else call("finish", summary="Done.")

    def sketch(self, messages, tools):
        return call("shapes", shapes=[{"kind": "rect", "points": [[0, 0], [100, 100]]}])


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


class Shapes(unittest.TestCase):
    def test_odd_answers_are_dropped_and_points_kept_on_the_sheet(self):
        drawn = draw.strokes([{"kind": "line", "points": [[-50, 0], [500, 50]]}, {"kind": "line", "points": [[1, 1]]},
                              {"kind": "line"}, "nonsense", {"kind": "line", "points": [["a", 1], [2, 3]]},
                              {"kind": "ellipse", "points": [[10, 10], [30, 50]]}])
        self.assertEqual(len(drawn), 2)
        self.assertEqual(drawn[0], [(0.0, 0.0), (100.0, 50.0)])
        xs, ys = [p[0] for p in drawn[1]], [p[1] for p in drawn[1]]
        self.assertEqual((round(min(xs)), round(max(xs)), round(min(ys)), round(max(ys))), (10, 30, 10, 50))
        self.assertLessEqual(sum(map(len, draw.strokes([{"kind": "ellipse", "points": [[0, 0], [9, 9]]}] * 500))), draw.MOST_POINTS)

    def test_the_sheet_fits_inside_the_canvas_without_stretching(self):
        fitted = draw.fit([[(0, 0), (100, 100)]], (100, 200, 400, 300))
        self.assertEqual(fitted, [[(150, 200), (450, 500)]])

    def test_an_empty_drawing_is_an_error(self):
        class Nothing:
            def sketch(self, messages, tools):
                return {"content": "I cannot draw"}
        self.assertRaises(ProviderError, draw.design, Nothing(), "a cat")

    def test_where_drawing_is_allowed(self):
        self.assertEqual(safety.check("draw", {}, None, "Untitled - Paint")[0], "allow")
        self.assertEqual(safety.check("draw", {}, None, "Excalidraw - Microsoft Edge")[0], "allow")
        self.assertEqual(safety.check("draw", {}, None, "My Board - Editor")[0], "ask")
        for window in ("Pictures [files]", "Command Prompt", "HDFC NetBanking"):
            self.assertEqual(safety.check("draw", {}, None, window)[0], "refuse", window)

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

    def test_a_declined_website_is_not_opened(self):
        platform = Canvas()
        run("open example.com", Artist(call("open_website", url="https://example.com")), platform, answer=False)
        self.assertEqual(platform.opened, [])


if __name__ == "__main__":
    unittest.main()
