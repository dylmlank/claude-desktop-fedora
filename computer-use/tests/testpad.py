#!/usr/bin/env python3
"""Fullscreen window that records the input it receives, one JSON object per line."""
import json, sys
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

GLib.set_prgname("ctl-testpad")
log = open(sys.argv[1], "w", buffering=1)


def record(kind, **data):
    log.write(json.dumps({"kind": kind, **data}) + "\n")


def mods(state):
    return [n for n, m in (("lock", Gdk.ModifierType.LOCK_MASK), ("ctrl", Gdk.ModifierType.CONTROL_MASK), ("shift", Gdk.ModifierType.SHIFT_MASK),
                           ("alt", Gdk.ModifierType.MOD1_MASK)) if state & m]


win = Gtk.Window(title="ctl test pad")
win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
               Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
box.set_valign(Gtk.Align.START)
box.set_halign(Gtk.Align.START)
entry = Gtk.Entry(width_chars=40)
button = Gtk.Button(label="Test button")
button.connect("clicked", lambda *_: record("clicked"))
entry.connect("changed", lambda e: record("text", value=e.get_text()))
box.add(entry)
box.add(button)
win.add(box)
names = {Gdk.EventType.BUTTON_PRESS: "press", Gdk.EventType._2BUTTON_PRESS: "double",
         Gdk.EventType._3BUTTON_PRESS: "triple", Gdk.EventType.BUTTON_RELEASE: "release"}


def on_button(_, e):
    record(names[e.type], time=e.time, src=e.window.get_window_type().value_nick, button=e.button, x=e.x, y=e.y, mods=mods(e.state))


win.connect("button-press-event", on_button)
win.connect("button-release-event", on_button)
win.connect("motion-notify-event", lambda _, e: record("motion", x=e.x, y=e.y, state=int(e.state)))
win.connect("scroll-event", lambda _, e: record("scroll", dx=e.delta_x, dy=e.delta_y, dir=int(e.direction)))
for signal, kind in (("key-press-event", "keydown"), ("key-release-event", "keyup")):
    win.connect(signal, lambda _, e, kind=kind: record(kind, key=Gdk.keyval_name(e.keyval), mods=mods(e.state)) or False)
win.connect("destroy", Gtk.main_quit)
win.fullscreen()
win.show_all()
entry.grab_focus()
GLib.timeout_add_seconds(240, Gtk.main_quit)  # never leave a fullscreen window stuck
Gtk.main()
