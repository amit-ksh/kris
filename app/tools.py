"""The tools the model may call. There is no shell. Running a command is offered only when switched on (see commands.py)."""

def _tool(name, description, /, **props):
    optional = props.pop("_optional", ())
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": [p for p in props if p not in optional]}}}

STR = {"type": "string"}
ID = {"type": "integer", "description": "Element number from the latest screen"}

def _noted(tool):
    """Action tools carry a note. It is how the model remembers why it did the last thing: without it,
    it looks at a half-finished result, takes it for a mistake and undoes it."""
    parameters = tool["function"]["parameters"]
    if tool["function"]["name"] in ("open_app", "click", "type_text", "press_keys", "scroll"):
        parameters["properties"] = {"progress": {"type": "string", "description": "A few words: what is done so far and what "
                                    "this action adds, e.g. 'entered 1 of 12, now 2'"}, **parameters["properties"]}
        parameters["required"] = ["progress", *parameters["required"]]
    return tool

TOOLS = [
    _tool("get_screen", "Read the elements of the window you are working in."),
    _tool("look_at_screen", "Ask a question about a screenshot, only when get_screen is not enough.", question=STR),
    _tool("open_app", "Open or switch to an installed application.", name=STR),
    _tool("click", "Click an element.", element_id=ID,
          how={"type": "string", "enum": ["double", "right"], "description": "Only to open an item (double) or show its menu (right). Leave out for a normal click."},
          _optional=("how",)),
    _tool("type_text", "Replace the text of a textbox.", element_id=ID, text=STR),
    _tool("press_keys", "Press a key or shortcut such as enter or ctrl+s.", keys=STR),
    _tool("scroll", "Scroll the window.", direction={"type": "string", "enum": ["up", "down"]}),
    _tool("list_files", "List a folder. Folders: downloads, documents, desktop, pictures, videos, music, then optional /subfolder.", folder=STR),
    _tool("move_files", "Move or rename files. New folders are created. Put all moves in one call.",
          moves={"type": "array", "items": {"type": "object", "properties": {"from": STR, "to": {"type": "string", "description": "Full new path including the file name"}}, "required": ["from", "to"]}}),
    _tool("delete_files", "Move files to the Recycle Bin.", paths={"type": "array", "items": STR}),
    _tool("read_selection", "Read the text the user had selected when they called you. Use it only if the task refers to it."),
    _tool("read_document", "Read a PDF, photo of a page, Word or text file in the user's folders, such as documents/bill.pdf.", path=STR),
    _tool("ask_user", "Ask the user one short question when the task is unclear.", question=STR),
    _tool("finish", "End the task with a short summary for the user.", summary=STR),
]
TOOLS = [_noted(tool) for tool in TOOLS]
# offered only when the task is about them, so ordinary tasks see the same short list as before
DRAWING = _tool("draw", "Draw a picture with the mouse on the canvas of the drawing app or whiteboard that is open, such as Paint or "
                "Excalidraw. Open it first.", what={"type": "string", "description": "What to draw, described in a few words"})
WEBSITE = _tool("open_website", "Open a web address in the browser. The user approves each one.", url=STR)
PLAY = _tool("play_video", "Play a video or song on YouTube: searches and opens the first result.", query=STR)
CONTROL = _tool("control", "Volume, playback, window and screenshot keys.",
                action={"type": "string", "enum": ["volume_up", "volume_down", "mute", "play_pause", "next", "previous",
                                                   "minimize", "maximize", "show_desktop", "screenshot"]})
OPEN_FILE = _tool("open_file", "Open a document, photo, song or video from the user's folders with its usual app. The user approves it.", path=STR)
COMMAND = _tool("run_command", "Run one developer command such as git, python, pip or npm in the user's command folder. There is no "
                "shell: no pipes, redirects, chaining or built-in shell commands. For files, use the file tools.", command=STR)
