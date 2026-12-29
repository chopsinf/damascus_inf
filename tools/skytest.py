"""The time of day: everybody in a place gets the same clock, in seconds, and it does not change while the place lasts. skytest.py"""
import sys, os, time, struct; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')); import host
def place(at):
    m = object.__new__(host.Match); real, host.schema.decode = host.schema.decode, lambda *a: (bytes(0x900), set(), 0); clock, time.time = time.time, lambda: at
    try: m.__init__(bytes(0x400), lambda *a: None)
    finally: host.schema.decode, time.time = real, clock
    return m
sky = lambda m: struct.unpack_from('<Q', m.state(), 0x520)[0]
a = place(1798480000.9); first = sky(a); time.sleep(1.1); assert first == sky(a) == 1798480000, (first, sky(a)); assert sky(place(1798483600.2)) == 1798483600; print('sky test: pass')
