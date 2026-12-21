import sys
import time
from functions.udp import UdpFunctionInterface

# Measures the rate from the board to this PC: the stream function sends numbered frames
# over UDP for some seconds. Usage: stream_test.py address [seconds] [length] [gap]
# length: data bytes per frame (4 to 1470); gap: idle clocks after each frame.
STREAM = b'\x0d'
CLOCK = 125e6

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.10"
seconds, length, gap = [float(a) if n == 0 else int(a) for n, a in enumerate(sys.argv[2:5])] + \
                       [5.0, 1470, 0][len(sys.argv[2:5]):]
iface = UdpFunctionInterface(host)
try:
    stream = iface.frameMapper.functionMap[STREAM]
    first, _ = stream.start(length, gap)
    t0 = time.time()
    time.sleep(seconds)
    stream.stop()
    t1 = time.time()
    time.sleep(0.2)             # the last frames arrive
    sent, clocks = stream.status()
    with stream.lock:
        received, wrong, data = stream.frames, stream.wrong, stream.bytes
    sent = (sent - first) & 0xFFFFFFFF
    print("Frames of %d bytes, gap %d clocks, for %.1f s" % (length, gap, t1 - t0))
    print("Sent by the board: %d frames in %.3f s, %.1f MB/s" % (sent, clocks / CLOCK, sent * length / (clocks / CLOCK) / 1e6))
    print("Received: %d frames, %.1f MB/s" % (received, data / (t1 - t0) / 1e6))
    print("Lost: %d (%.2f%%), wrong data: %d" % (sent - received, 100.0 * (sent - received) / max(sent, 1), wrong))
finally:
    iface.stop()
