#!/usr/bin/env python3
"""Mouse and keyboard control for KDE Wayland through the RemoteDesktop portal.

serve                      start (KDE asks you to approve); stops after 15 idle minutes
shot FILE [X Y W H]        screenshot, optionally zoomed to a region
move X Y | cursor
click X Y [left|right|middle] [ctrl+shift] | double X Y | triple X Y
down X Y | up X Y          hold or release the left button
drag X1 Y1 X2 Y2
scroll X Y STEPS [h]       positive is down, or right with h
type TEXT | key ctrl+l | hold shift SECONDS
clip get | clip set TEXT
apps | open APP_ID | windows | focus CLASS
request APP... | grants    ask the user to allow apps; list what is allowed
ui APP | press APP ID | settext APP ID TEXT     background control, no pointer or focus
window [X Y]               show the active window, or the one at a point
wait SECONDS | stop

X and Y are pixels in a full-screen screenshot.
"""
import json, os, socket, struct, subprocess, sys, tempfile, time
import gi
from gi.repository import Gio, GLib

SOCK = os.path.join(os.environ["XDG_RUNTIME_DIR"], "desktop-control.sock")
NAME = "local.DesktopControl"
# Never send input to these: the Claude app, terminals, password and auth prompts, command launchers.
BLOCKED = ("claude", "konsole", "yakuake", "terminal", "kitty", "alacritty", "ghostty", "wezterm",
           "ptyxis", "foot", "bitwarden", "keepass", "1password", "kwalletd", "ksecretd",
           "polkit", "pinentry", "askpass", "krunner", "xdg-desktop-portal", "kdialog")
# Browsers can be seen but not driven here: browser tools are safer and more precise.
BROWSERS = ("chrome", "chromium", "firefox", "brave", "vivaldi", "opera", "microsoft-edge", "librewolf", "zen")
KEYS = {"enter": 0xff0d, "tab": 0xff09, "esc": 0xff1b, "backspace": 0xff08, "delete": 0xffff,
        "space": 0x20, "left": 0xff51, "up": 0xff52, "right": 0xff53, "down": 0xff54,
        "pageup": 0xff55, "pagedown": 0xff56, "home": 0xff50, "end": 0xff57,
        "insert": 0xff63, "menu": 0xff67, "print": 0xff61, "capslock": 0xffe5,
        **{f"f{n}": 0xffbd + n for n in range(1, 13)},
        "ctrl": 0xffe3, "shift": 0xffe1, "alt": 0xffe9, "meta": 0xffeb}
# US layout: character -> (evdev keycode, needs shift)
US = {" ": (57, False), "\n": (28, False), "\t": (15, False)}
for first, plain, shifted in ((2, "1234567890-=", "!@#$%^&*()_+"), (16, "qwertyuiop[]", "QWERTYUIOP{}"),
                              (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'), (43, "\\zxcvbnm,./", "|ZXCVBNM<>?")):
    for i, (a, b) in enumerate(zip(plain, shifted)):
        US[a], US[b] = (first + i, False), (first + i, True)
BUTTONS = {"left": 272, "right": 273, "middle": 274}


def set_clipboard(data):
    # wl-copy stays running to serve the clipboard, so it must not hold our pipes.
    subprocess.run(["wl-copy"], input=data.encode() if isinstance(data, str) else data, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def us_layout():
    path = os.path.expanduser("~/.config/kxkbrc")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                if line.startswith("LayoutList="):
                    return line.strip().split("=", 1)[1].split(",")[0] == "us"
    out = subprocess.run(["localectl", "status"], capture_output=True, text=True).stdout
    return any(line.split(":", 1)[1].strip().split(",")[0] == "us"
               for line in out.splitlines() if "X11 Layout" in line)


class Desktop:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.report = None
        self.grants = set()
        node = Gio.DBusNodeInfo.new_for_xml(
            f"<node><interface name='{NAME}'><method name='Report'>"
            "<arg type='s' direction='in'/></method></interface></node>")

        def on_call(conn, sender, path, iface, method, params, inv):
            self.report = json.loads(params.unpack()[0])
            inv.return_value(None)

        self.bus.register_object("/", node.interfaces[0], on_call, None, None)
        self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                  "RequestName", GLib.Variant("(su)", (NAME, 4)))

    def call(self, dest, path, iface, method, args=None):
        r = self.bus.call_sync(dest, path, iface, method, args, None, 0, -1, None)
        return r.unpack() if r else ()

    def portal(self, iface, method, signature, *args):
        """Portal request: the result arrives later as a Response signal."""
        token = f"t{time.monotonic_ns()}"
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        request = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
        result = []
        sub = self.bus.signal_subscribe(
            None, "org.freedesktop.portal.Request", "Response", request, None, 0,
            lambda *a: result.append(a[5].unpack()))
        args = list(args)
        args[-1] = {**args[-1], "handle_token": GLib.Variant("s", token)}
        self.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                  f"org.freedesktop.portal.{iface}", method, GLib.Variant(signature, tuple(args)))
        while not result:
            GLib.MainContext.default().iteration(True)
        self.bus.signal_unsubscribe(sub)
        code, data = result[0]
        if code:
            sys.exit("Permission was not granted.")
        return data

    def start(self):
        s = self.portal("RemoteDesktop", "CreateSession", "(a{sv})",
                        {"session_handle_token": GLib.Variant("s", "ctl")})["session_handle"]
        self.session = s
        self.portal("RemoteDesktop", "SelectDevices", "(oa{sv})", s,
                    {"types": GLib.Variant("u", 3)})  # keyboard and pointer
        self.portal("ScreenCast", "SelectSources", "(oa{sv})", s,
                    {"types": GLib.Variant("u", 1), "multiple": GLib.Variant("b", True)})  # monitor, needed for absolute pointer moves
        data = self.portal("RemoteDesktop", "Start", "(osa{sv})", s, "", {})
        self.streams = [(n, p.get("position", (0, 0)), p["size"]) for n, p in data["streams"]]
        self.origin = tuple(min(pos[i] for _, pos, _ in self.streams) for i in (0, 1))
        self.width = max(pos[0] + size[0] for _, pos, size in self.streams) - self.origin[0]
        self.bus.signal_subscribe(None, "org.freedesktop.portal.Session", "Closed", s, None, 0,
                                  lambda *a: os._exit(0))  # you pressed "stop sharing"

    def accessibility(self, enabled=None):
        """Read or set the session switch that makes apps publish their buttons and fields."""
        target = ("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties")
        if enabled is None:
            return self.call(*target, "Get", GLib.Variant("(ss)", ("org.a11y.Status", "IsEnabled")))[0]
        self.call(*target, "Set", GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", enabled))))

    def notify(self, method, signature, *args):
        self.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                  "org.freedesktop.portal.RemoteDesktop", method,
                  GLib.Variant(f"(oa{{sv}}{signature})", (self.session, {}, *args)))

    def window(self, point=None):
        """Ask KWin for the active window, or the topmost window at a point."""
        find = "workspace.activeWindow"
        if point:
            x, y = point
            find = ("workspace.stackingOrder.slice().reverse().find(function(w){var g=w.frameGeometry;"
                    "return !w.minimized && !w.hidden && (w.onAllDesktops || "
                    "w.desktops.indexOf(workspace.currentDesktop)>=0) && "
                    f"{x}>=g.x && {x}<g.x+g.width && {y}>=g.y && {y}<g.y+g.height;}})")
        return self.kwin(f"var w={find};",
                         "w?{cls:String(w.resourceClass),title:String(w.caption),pid:w.pid}:{cls:'',title:'',pid:0}")

    def kwin(self, setup, expression):
        """Run a short script inside KWin and return the value it reports."""
        js = f"{setup}callDBus('{NAME}','/','{NAME}','Report',JSON.stringify({expression}));"
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(js)
        plugin = f"ctl{time.monotonic_ns()}"
        self.report = None
        kwin = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
        num = self.call(*kwin, "loadScript", GLib.Variant("(ss)", (f.name, plugin)))[0]
        try:
            self.call("org.kde.KWin", f"/Scripting/Script{num}", "org.kde.kwin.Script", "run")
            end = time.monotonic() + 3
            while self.report is None and time.monotonic() < end:
                GLib.MainContext.default().iteration(False)
                time.sleep(0.01)
        finally:
            self.call(*kwin, "unloadScript", GLib.Variant("(s)", (plugin,)))
            os.unlink(f.name)
        if self.report is None:
            raise RuntimeError("KWin did not answer, so nothing was sent")
        return self.report

    def guard(self, point=None):
        self.allow(self.window(point)["cls"])

    def allow(self, name, view_only_ok=False):
        """Refuse blocked apps and browsers; ask the user once about any other app."""
        low = name.lower()
        if not low or any(b in low for b in BLOCKED):
            raise RuntimeError(f"refused: target window is '{name or 'unknown'}'")
        if not view_only_ok and any(b in low for b in BROWSERS):
            raise RuntimeError(f"refused: '{name}' is a browser (view only). Use browser tools for it")
        if low in self.grants:
            return
        answer = subprocess.run(["kdialog", "--title", "Desktop control", "--warningyesno",
                                 f"Allow Claude to control this app until the controller stops?\n\n{name}"],
                                timeout=120, capture_output=True)
        if answer.returncode != 0:
            raise RuntimeError(f"the user did not allow '{name}'")
        self.grants.add(low)
        time.sleep(0.5)  # let focus return to the window underneath

    def find_window(self, app):
        found = self.kwin(f"var t={json.dumps(app.lower())};var w=workspace.stackingOrder.slice().reverse()"
                          ".find(function(w){return w.normalWindow && String(w.resourceClass).toLowerCase().indexOf(t)>=0});",
                          "w?{cls:String(w.resourceClass),pid:w.pid}:null")
        if not found:
            raise RuntimeError(f"no open window for '{app}'")
        return found

    def elements(self, app):
        """Accessibility elements of one app, keyed by their position in the tree."""
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        window = self.find_window(app)
        self.allow(window["cls"])
        desktop = Atspi.get_desktop(0)
        roots = [a for a in (desktop.get_child_at_index(i) for i in range(desktop.get_child_count()))
                 if a and a.get_process_id() == window["pid"]]
        if not roots:
            raise RuntimeError("this app exposes no accessibility tree (restart it, or use clicks)")
        found = {}

        def walk(node, path, depth):
            if len(found) >= 400 or depth > 30 or not node:
                return
            states = node.get_state_set()
            actions = node.get_action_iface()
            editable = states.contains(Atspi.StateType.EDITABLE)
            if states.contains(Atspi.StateType.SHOWING) and (editable or (actions and actions.get_n_actions())):
                found[path] = node
            for i in range(node.get_child_count()):
                walk(node.get_child_at_index(i), f"{path}.{i}", depth + 1)

        walk(roots[0], "0", 0)
        return found

    def background(self, cmd, args):
        found = self.elements(args[0])
        if cmd == "ui":
            return [{"id": i, "role": n.get_role_name(), "name": n.get_name() or n.get_description()}
                    for i, n in found.items()]
        node = found.get(args[1])
        if not node:
            return "error: no element with that id; run ui again"
        if cmd == "press":
            return "ok" if node.get_action_iface().do_action(0) else "error: the app rejected the action"
        editable = node.get_editable_text_iface()
        if not editable or not editable.set_text_contents(" ".join(args[2:])):
            return "error: that element's text cannot be set"
        return "ok"

    def capture(self, path):
        subprocess.run(["spectacle", "-b", "-n", "-f", "-o", path], check=True)

    def scale(self):
        with tempfile.TemporaryDirectory() as d:
            png = os.path.join(d, "s.png")
            self.capture(png)
            with open(png, "rb") as f:
                width = struct.unpack(">I", f.read(24)[16:20])[0]
        return width / self.width

    def move(self, x, y, k=None):
        k = k or self.scale()
        gx, gy = x / k + self.origin[0], y / k + self.origin[1]
        for node, (px, py), (w, h) in self.streams:
            if px <= gx < px + w and py <= gy < py + h:
                self.notify("NotifyPointerMotionAbsolute", "udd", node, gx - px, gy - py)
                time.sleep(0.1)
                return (gx, gy)
        raise RuntimeError("that point is not on a screen")

    def button(self, name, down):
        self.notify("NotifyPointerButton", "iu", BUTTONS[name], int(down))
        time.sleep(0.05)

    def press(self, sym, down):
        self.notify("NotifyKeyboardKeysym", "iu", sym, int(down))
        time.sleep(0.008)

    def keycode(self, code, down):
        self.notify("NotifyKeyboardKeycode", "iu", code, int(down))
        time.sleep(0.008)

    def type_text(self, text):
        """Type as key presses. Text the US layout cannot produce is pasted instead."""
        self.guard()
        if not (us_layout() and all(c in US for c in text)):
            return self.paste(text)
        for i, c in enumerate(text):
            if i % 20 == 0:
                self.guard()  # focus can change while typing
            code, shift = US[c]
            if shift:
                self.keycode(42, True)
            try:
                self.keycode(code, True)
                self.keycode(code, False)
            finally:
                if shift:
                    self.keycode(42, False)

    def paste(self, text):
        old = subprocess.run(["wl-paste", "-n"], capture_output=True)
        set_clipboard(text)
        try:
            time.sleep(0.2)
            self.guard()
            self.chord("ctrl+v")
            time.sleep(0.4)  # the app reads the clipboard after the keys arrive
        finally:
            if old.returncode == 0:
                set_clipboard(old.stdout)
            else:
                subprocess.run(["wl-copy", "--clear"], check=False)

    def chord(self, combo, seconds=0):
        syms = [KEYS.get(p.lower()) or ord(p.lower()) for p in combo.split("+")]
        try:
            for s in syms:
                self.press(s, True)
            time.sleep(seconds)
        finally:
            for s in reversed(syms):
                self.press(s, False)

    def run(self, cmd, args):
        if cmd == "window":
            return self.window(tuple(map(float, args)) if args else None)
        if cmd in ("ui", "press", "settext"):
            return self.background(cmd, args)
        if cmd == "request":
            out = {}
            for name in args:
                try:
                    self.allow(name)
                    out[name] = "allowed"
                except RuntimeError as e:
                    out[name] = str(e)
            return out
        if cmd == "grants":
            return sorted(self.grants)
        if cmd == "windows":
            return self.kwin("", "workspace.stackingOrder.filter(function(w){return w.normalWindow})"
                                 ".map(function(w){return {cls:String(w.resourceClass),title:String(w.caption)}})")
        if cmd == "focus":
            self.allow(self.find_window(args[0])["cls"], view_only_ok=True)
            found = self.kwin(f"var t={json.dumps(args[0].lower())};var w=workspace.stackingOrder.slice().reverse()"
                              ".find(function(w){return String(w.resourceClass).toLowerCase().indexOf(t)>=0});"
                              "if(w){w.minimized=false;workspace.activeWindow=w;}", "!!w")
            return "ok" if found else "error: no such window"
        if cmd == "cursor":
            k = self.scale()
            x, y = self.kwin("", "[workspace.cursorPos.x,workspace.cursorPos.y]")
            return [round((x - self.origin[0]) * k), round((y - self.origin[1]) * k)]
        if cmd == "shot":
            path = os.path.abspath(args[0])
            self.capture(path)
            if len(args) == 5:
                x, y, w, h = map(int, args[1:])
                subprocess.run(["magick", path, "-crop", f"{w}x{h}+{x}+{y}", "+repage", path], check=True)
            return path
        if cmd == "wait":
            time.sleep(min(float(args[0]), 30))
        elif cmd == "clip":
            if args[0] == "get":
                self.allow("clipboard contents")
                return subprocess.run(["wl-paste", "-n"], capture_output=True, text=True).stdout
            set_clipboard(" ".join(args[1:]))
        elif cmd == "apps":
            return sorted(f"{a.get_id()}  {a.get_display_name()}" for a in Gio.AppInfo.get_all() if a.should_show())
        elif cmd == "open":
            app = next((a for a in Gio.AppInfo.get_all() if a.get_id() in (args[0], args[0] + ".desktop")), None)
            if not app:
                return "error: no such app, see apps"
            self.allow(app.get_id().removesuffix(".desktop"), view_only_ok=True)
            app.launch([], None)
        elif cmd == "move":
            self.move(float(args[0]), float(args[1]))
        elif cmd in ("click", "double", "triple", "down", "up", "scroll"):
            point = self.move(float(args[0]), float(args[1]))
            if cmd != "up":  # releasing must always work
                self.guard(point)
            if cmd == "scroll":
                axis = 1 if args[3:] == ["h"] else 0
                self.notify("NotifyPointerAxisDiscrete", "ui", axis, int(args[2]))
            elif cmd in ("down", "up"):
                self.button("left", cmd == "down")
            else:
                name = args[2] if len(args) > 2 else "left"
                mods = [KEYS[m] for m in args[3].lower().split("+")] if len(args) > 3 else []
                try:
                    for m in mods:
                        self.press(m, True)
                    for _ in range({"click": 1, "double": 2, "triple": 3}[cmd]):
                        self.button(name, True)
                        self.button(name, False)
                finally:
                    for m in reversed(mods):
                        self.press(m, False)
        elif cmd == "drag":
            x1, y1, x2, y2 = map(float, args)
            k = self.scale()
            self.guard(self.move(x2, y2, k))  # check the drop target before pressing
            self.guard(self.move(x1, y1, k))
            self.button("left", True)
            try:
                for i in range(1, 11):
                    end = self.move(x1 + (x2 - x1) * i / 10, y1 + (y2 - y1) * i / 10, k)
                self.guard(end)
            except Exception:
                self.press(KEYS["esc"], True)  # cancel the drag rather than drop it
                self.press(KEYS["esc"], False)
                raise
            finally:
                self.button("left", False)
        elif cmd == "type":
            self.type_text(" ".join(args))
        elif cmd in ("key", "hold"):
            self.guard()
            self.chord(args[0], min(float(args[1]), 10) if cmd == "hold" else 0)
        else:
            raise RuntimeError(f"unknown command {cmd}")
        return "ok"


def serve():
    desktop = Desktop()
    desktop.start()
    had_accessibility = desktop.accessibility()
    desktop.accessibility(True)  # before apps launch, or they publish nothing
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    server = socket.socket(socket.AF_UNIX)
    os.umask(0o077)
    server.bind(SOCK)
    server.listen()
    server.settimeout(900)
    print("ready", flush=True)
    try:
        while True:
            conn, _ = server.accept()
            with conn:
                cmd, *args = json.loads(conn.makefile().readline())
                if cmd == "stop":
                    conn.sendall(b'"stopped"')
                    return
                try:
                    reply = desktop.run(cmd, args)
                except Exception as e:
                    reply = f"error: {e}"
                conn.sendall(json.dumps(reply).encode())
    except TimeoutError:
        print("idle, stopping")
    finally:
        os.unlink(SOCK)
        desktop.accessibility(had_accessibility)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "serve":
        serve()
    else:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(SOCK)
            s.sendall((json.dumps(sys.argv[1:]) + "\n").encode())
            print(s.makefile().read())
