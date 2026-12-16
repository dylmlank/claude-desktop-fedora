#!/usr/bin/env python3
"""Drive ctl.py against testpad.py and check what arrived. The controller must be running."""
import json, os, subprocess, sys, tempfile, time

here = os.path.dirname(os.path.abspath(__file__))
ctl_path = os.path.join(here, "..", "ctl.py")
log = os.path.join(tempfile.mkdtemp(), "events.jsonl")
results = []


def ctl(*args):
    out = subprocess.run([sys.executable, "-I", ctl_path, *map(str, args)], capture_output=True, text=True, timeout=180)
    try:
        return json.loads(out.stdout)
    except ValueError:
        return f"error: {out.stderr.strip()[-300:]}"


def events(action):
    """Run one action and return (reply, events it caused)."""
    with open(log) as f:
        f.seek(0, 2)
        reply = ctl(*action)
        time.sleep(0.6)
        seen = []
        for e in map(json.loads, f):
            # GTK delivers a button event to the window twice (same timestamp): keep one
            if not (seen and "time" in e and seen[-1] == e):
                seen.append(e)
        return reply, seen


def check(name, action, test):
    reply, seen = events(action)
    try:
        ok = not str(reply).startswith("error") and bool(test(seen, reply))
    except Exception as e:
        ok, reply = False, f"{reply} ({e!r})"
    brief = [e for e in seen if e["kind"] != "motion"][:6]
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  reply={reply!r} saw={brief}"))


def of(seen, kind):
    return [e for e in seen if e["kind"] == kind]


scale = 1.0


def near(e, x, y):
    return abs(e["x"] * scale - x) <= 3 and abs(e["y"] * scale - y) <= 3


pad = subprocess.Popen([sys.executable, "-I", os.path.join(here, "testpad.py"), log])
try:
    time.sleep(2)
    ctl("focus", "ctl-testpad")
    time.sleep(0.5)
    png = os.path.join(os.path.dirname(log), "full.png")
    ctl("shot", png)
    scale = int(subprocess.run(["magick", "identify", "-format", "%w", png], capture_output=True, text=True).stdout)
    events(("move", 10, 10))
    _, seen = events(("move", scale - 10, 600))
    scale = (scale - 10) / of(seen, "motion")[-1]["x"]
    check("move", ("move", 900, 600), lambda s, r: near(of(s, "motion")[-1], 900, 600))
    check("cursor position", ("cursor",), lambda s, r: abs(r[0] - 900) <= 2 and abs(r[1] - 600) <= 2)
    check("left click", ("click", 800, 500), lambda s, r: [e["button"] for e in of(s, "press")] == [1]
          and near(of(s, "press")[0], 800, 500) and of(s, "release"))
    time.sleep(0.8)
    check("right click", ("click", 820, 520, "right"), lambda s, r: [e["button"] for e in of(s, "press")] == [3])
    check("middle click", ("click", 840, 540, "middle"), lambda s, r: [e["button"] for e in of(s, "press")] == [2])
    time.sleep(0.8)
    check("double click", ("double", 700, 500), lambda s, r: of(s, "double"))
    time.sleep(0.8)
    check("triple click", ("triple", 600, 500), lambda s, r: of(s, "triple"))
    time.sleep(0.8)
    check("ctrl+shift click", ("click", 750, 550, "left", "ctrl+shift"),
          lambda s, r: of(s, "press")[0]["mods"] == ["ctrl", "shift"])
    check("button down", ("down", 500, 700), lambda s, r: of(s, "press") and not of(s, "release"))
    check("button up", ("up", 600, 700), lambda s, r: of(s, "release"))
    check("drag", ("drag", 400, 800, 1000, 900), lambda s, r: near(of(s, "press")[0], 400, 800)
          and near(of(s, "release")[-1], 1000, 900) and any(e["state"] & 256 for e in of(s, "motion")))
    check("scroll down", ("scroll", 900, 600, 3), lambda s, r: sum(e["dy"] for e in of(s, "scroll")) > 0)
    check("scroll up", ("scroll", 900, 600, -3), lambda s, r: sum(e["dy"] for e in of(s, "scroll")) < 0)
    check("scroll right", ("scroll", 900, 600, 3, "h"), lambda s, r: sum(e["dx"] for e in of(s, "scroll")) > 0)
    check("scroll left", ("scroll", 900, 600, -3, "h"), lambda s, r: sum(e["dx"] for e in of(s, "scroll")) < 0)
    ctl("click", 100, 17)  # the text field
    text = "Hello World! 123 ~`[]\\;',./"
    check("type text", ("type", text), lambda s, r: of(s, "text")[-1]["value"] == text)
    check("select all", ("key", "ctrl+a"), lambda s, r: any(e["mods"] == ["ctrl"] for e in of(s, "keydown")))
    check("clipboard set", ("clip", "set", "pasted text"), lambda s, r: ctl("clip", "get") == "pasted text")
    check("paste", ("key", "ctrl+v"), lambda s, r: of(s, "text")[-1]["value"] == "pasted text")
    for name, sample in (("capitals", "ABC aBc"), ("symbols", "a`b~c !@#$%^&*()_+{}|:\"<>?"), ("unicode", "é€ 中文 🙂")):
        ctl("key", "ctrl+a")
        check(f"type {name}", ("type", sample), lambda s, r, t=sample: of(s, "text")[-1]["value"] == t)
    ctl("key", "ctrl+a")
    ctl("type", "pasted text")
    ctl("key", "ctrl+a")
    check("copy", ("key", "ctrl+c"), lambda s, r: ctl("clip", "get") == "pasted text")
    for name, gdk in (("enter", "Return"), ("esc", "Escape"), ("tab", "Tab"), ("delete", "Delete"),
                      ("home", "Home"), ("pagedown", "Page_Down"), ("f5", "F5"), ("up", "Up")):
        check(f"key {name}", ("key", name), lambda s, r, gdk=gdk: gdk in [e["key"] for e in of(s, "keydown")])
    check("alt+shift+left", ("key", "alt+shift+left"),
          lambda s, r: any(e["key"] == "Left" and set(e["mods"]) == {"alt", "shift"} for e in of(s, "keydown")))
    check("hold key", ("hold", "shift", 1), lambda s, r: of(s, "keydown") and of(s, "keyup"))
    check("wait", ("wait", 1), lambda s, r: r == "ok")
    check("app list", ("apps",), lambda s, r: any(a.startswith("org.kde.kcalc") for a in r))
    check("window list", ("windows",), lambda s, r: any("ctl-testpad" in w["cls"] for w in r))
    shot = os.path.join(os.path.dirname(log), "zoom.png")
    check("zoomed screenshot", ("shot", shot, 100, 100, 320, 200), lambda s, r: subprocess.run(
        ["magick", "identify", "-format", "%wx%h", shot], capture_output=True, text=True).stdout == "320x200")
finally:
    pad.terminate()
print(f"{sum(results)}/{len(results)} passed")
