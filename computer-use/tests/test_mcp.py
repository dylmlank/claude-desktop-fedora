#!/usr/bin/env python3
"""End to end through the MCP server: opening, background control and refusals. Uses KCalc."""
import json, os, subprocess, sys, time

server = subprocess.Popen([sys.executable, "-I", os.path.join(os.path.dirname(__file__), "..", "mcp_server.py")],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
count = 0


def call(name, **args):
    global count
    count += 1
    server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": count, "method": "tools/call",
                                   "params": {"name": name, "arguments": args}}) + "\n")
    server.stdin.flush()
    result = json.loads(server.stdout.readline())["result"]
    first = result["content"][0]
    return bool(result.get("isError")), first.get("text", first["type"])


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"  {str(detail)[:600]}"))


err, out = call("screenshot")
check("screenshot returns an image", not err and out == "image", out)
err, out = call("open_application", app="org.kde.kcalc")
check("open app after approval", not err, out)
time.sleep(3)
call("focus_window", app="kcalc")
err, out = call("app_ui", app="kcalc")
check("read app in background", not err, out)
items = {} if err else {e["name"]: e["id"] for e in json.loads(out)}
print("     elements:", list(items)[:30])
call("focus_window", app="chrome")
for name in ("All clear", "Seven", "Multiply", "Six", "Equals"):
    if name in items:
        err, out = call("app_click", app="kcalc", id=items[name])
        check(f"background press {name}", not err, out)
shot = call("screenshot")
err, out = call("list_granted_applications")
check("grants listed", "org.kde.kcalc" in out, out)
windows = json.loads(call("list_windows")[1])
for want, label in (("claude", "Claude app refused"), ("chrome", "browser is view only")):
    if any(want in w["cls"].lower() for w in windows):
        err, out = call("app_ui", app=want)
        check(label, err and "refused" in out, out)
err, out = call("computer_batch", actions=[{"action": "wait", "duration": 1}, {"action": "cursor_position"}])
check("batch", not err, out)
