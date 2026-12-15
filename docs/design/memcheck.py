# memcheck.py - prints how much RAM each part of the Voyager firmware's start-up takes.
import gc
gc.collect()
_last = [gc.mem_free()]
print("heap total:", gc.mem_free() + gc.mem_alloc(), " free at start:", _last[0])
def m(label):
    gc.collect()
    f = gc.mem_free()
    print("%-26s took %6d   free %6d" % (label, _last[0] - f, f))
    _last[0] = f
import time, storage, microcontroller, math, random, json, os
import board, busio, rotaryio, digitalio, keypad, usb_midi, usb_hid, usb_cdc
m("built-in modules")
import adafruit_midi
m("adafruit_midi")
from adafruit_midi.note_on import NoteOn
from adafruit_midi.note_off import NoteOff
from adafruit_midi.control_change import ControlChange
from adafruit_midi.pitch_bend import PitchBend
m("midi message types")
from adafruit_hid.keyboard import Keyboard
m("hid keyboard")
from adafruit_hid.keycode import Keycode
m("hid keycode table")
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode
m("hid consumer control")
import adafruit_ssd1306
m("ssd1306 + framebuf")
import neopixel
m("neopixel")
import seq_engine
m("seq_engine code")
s = seq_engine.SeqEngine(lambda *a: None)
m("seq_engine buffers")
try:
    import perform
    m("perform code (arp)")
except ImportError:
    pass
keep = []
for f in sorted(os.listdir("/custom_layers")):
    try:
        with open("/custom_layers/" + f) as fh:
            keep.append(json.load(fh))
        m("layer " + f + " (raw)")
    except MemoryError:
        print("out of memory at", f)
        break
print("done. free:", gc.mem_free())
