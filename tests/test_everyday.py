"""Everyday requests: understood without a model, and the risky ones still checked."""
import json
import pathlib
import sys
import tempfile
import threading
import unittest

from app import everyday, local, safety, sing
from app.agent import Agent
from app.config import Settings
from app.platforms.base import Platform, Snapshot
from app.platforms.files import Files


class Computer(Platform):
    def __init__(self):
        self.did = []

    def window_title(self):
        return "Desktop"

    def snapshot(self):
        return Snapshot("Desktop", [])

    def play(self, url, stopped=None):
        self.did.append(("play", url))
        return "A video"

    def control(self, action):
        self.did.append(("control", action))

    def open_url(self, url):
        self.did.append(("url", url))

    def open_file(self, path):
        self.did.append(("file", path.name))


def run(task, provider, computer, files=None, answer=True):
    asked = []
    agent = Agent(provider, computer, files or Files({"documents": pathlib.Path(tempfile.mkdtemp())}),
                  Settings(pathlib.Path(tempfile.mkdtemp()) / "s.json"), None)

    def emit(event):
        if event["type"] == "approval":
            asked.append(event["title"])
            threading.Timer(0.02, agent.reply, (event["id"], answer)).start()

    agent.emit = emit
    status, summary, _ = agent.run(task)
    return asked, summary


class Words(unittest.TestCase):
    def test_what_is_asked_for_is_understood(self):
        for task, tool, args in (
                ("play Raghupati Raghav on youtube", "play_video", {"query": "Raghupati Raghav"}),
                ("open youtube and play lofi beats", "play_video", {"query": "lofi beats"}),
                ("youtube pe Arijit ke gaane chalao", "play_video", {"query": "Arijit ke gaane"}),
                ("Kris, play some relaxing music", "play_video", {"query": "relaxing music"}),
                ("google weather in Pune", "open_website", {"url": "https://www.google.com/search?q=weather+in+Pune"}),
                ("search cute cats on youtube", "open_website", {"url": "https://www.youtube.com/results?search_query=cute+cats"}),
                ("open gmail", "open_website", {"url": "https://mail.google.com"}),
                ("youtube kholo", "open_website", {"url": "https://www.youtube.com"}),
                ("volume up", "control", {"action": "volume_up"}), ("awaaz kam karo", "control", {"action": "volume_down"}),
                ("pause the video", "control", {"action": "play_pause"}), ("next song", "control", {"action": "next"}),
                ("minimise this window", "control", {"action": "minimize"}), ("show desktop", "control", {"action": "show_desktop"}),
                ("take a screenshot", "control", {"action": "screenshot"})):
            found = everyday.request(task)
            self.assertEqual(found and found[:2], (tool, args), task)

    def test_other_tasks_are_left_alone(self):
        for task in ("open calculator", "play chess with me", "write a song in notepad", "google it and then email Asha",
                     "open the report on youtube strategy.pdf", "pause and think about my form", "next, open notepad"):
            self.assertIsNone(everyday.request(task), task)

    def test_replies_are_in_the_first_person_and_in_your_language(self):
        for task, said in (("volume up", "I turned the volume up."), ("awaaz kam karo", "Maine awaaz kam kar di."),
                           ("आवाज़ बढ़ाओ", "मैंने आवाज़ बढ़ा दी।"), ("youtube pe bhajan chalao", "Maine YouTube par bhajan chala diya."),
                           ("open gmail", "I opened Gmail.")):
            self.assertEqual(everyday.request(task)[3], said, task)
        self.assertEqual(local.drawing_steps("paint mein ek ghar banao", "Desktop", None).reply, "Maine ek ghar bana diya.")

    def test_no_reply_speaks_of_me_by_name(self):
        for tool, args, element, window in (("open_app", {"name": "cmd"}, None, ""), ("type_text", {"text": "x"}, None, "a [terminal]"),
                                            ("draw", {}, None, "x [files]"), ("open_website", {"url": "http://x"}, None, ""),
                                            ("open_file", {"path": "a.exe"}, None, ""), ("run_command", {}, None, "")):
            reason = safety.check(tool, args, element, window)[1]
            self.assertNotIn("Kris", reason, tool)
        for lines in everyday.DONE.values():
            self.assertFalse(any("Kris" in line for line in lines))

    def test_a_youtube_song_is_played_not_sung(self):
        self.assertFalse(sing.wants_song("youtube pe gaana sunao"))
        self.assertTrue(sing.wants_song("ek gaana sunao"))

    def test_the_first_real_video_is_picked_past_the_advertisements(self):
        if sys.platform != "win32":
            self.skipTest("Windows page reading")
        from app.platforms.windows import first_video
        links = [(n, n) for n in ("YouTube Home", "Next-gen agents for any task.", "Peacock dance 25 seconds",
                                  "Go to channel Nature", "Nature", "Another 2 minutes", "Go to channel B")]
        self.assertEqual(first_video(links)[0], "Peacock dance 25 seconds")
        self.assertEqual(first_video([("Home", 1), ("मोर का नाच 2 मिनट", 2)])[0], "मोर का नाच 2 मिनट")
        self.assertIsNone(first_video([("Home", 1), ("Sign in", 2)]))


class Acting(unittest.TestCase):
    def test_your_own_words_need_no_second_yes_but_the_models_do(self):
        computer = Computer()
        asked, summary = run("play lofi on youtube", local.everyday_steps("play lofi on youtube", None), computer)
        self.assertEqual((asked, computer.did), ([], [("play", "https://www.youtube.com/results?search_query=lofi")]))
        self.assertIn("I am playing lofi", summary)

        class Model:
            def __init__(self):
                self.calls = [{"content": "", "tool_calls": [{"id": "1", "type": "function", "function": {
                    "name": "play_video", "arguments": json.dumps({"query": "something else"})}}]}]

            def chat(self, messages, tools):
                return self.calls.pop(0) if self.calls else {"content": "Done."}

        computer = Computer()
        asked, _ = run("play a video about my screen", Model(), computer, answer=False)
        self.assertEqual(computer.did, [])
        self.assertIn("something else", asked[0])

    def test_media_keys_run_at_once(self):
        computer = Computer()
        run("volume up", local.everyday_steps("volume up", None), computer)
        self.assertEqual(computer.did, [("control", "volume_up")])

    def test_opening_a_file_asks_and_never_runs_a_program(self):
        for name in ("setup.exe", "x.bat", "a.ps1", "b.lnk", "c.js", "d.exe.", "e.EXE "):
            self.assertEqual(safety.check("open_file", {"path": f"downloads/{name}"})[0], "refuse", name)
        self.assertEqual(safety.check("open_file", {"path": "documents/bill.pdf"})[0], "ask")


if __name__ == "__main__":
    unittest.main()
