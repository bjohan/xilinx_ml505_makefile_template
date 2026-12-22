import sys
from functions.udp import UdpFunctionInterface
from functions.lcd_display import LcdDisplay

USAGE = """Writes text on the board's character display over UDP, one argument per row; the
display is cleared first. A leading "clear" is allowed, and alone it only clears.
  lcd_tool.py host [clear] [line ...]
  example: lcd_tool.py 192.168.1.10 "Hello!" "Just booted."
"""

if len(sys.argv) < 3:
    sys.exit(USAGE)
host, lines = sys.argv[1], sys.argv[2:]
if lines[0] == "clear":
    lines = lines[1:]
iface = UdpFunctionInterface(host, timeout=2)
try:
    lcds = [f for f in iface.frameMapper.functionMap.values() if isinstance(f, LcdDisplay)]
    if not lcds:
        sys.exit("%s has no character display" % host)
    lcd = lcds[0]
    if len(lines) > lcd.rows:
        sys.exit("the display has %d rows, got %d lines" % (lcd.rows, len(lines)))
    for line in lines:
        if len(line) > lcd.cols:
            sys.exit("the display has %d columns, \"%s\" has %d characters" % (lcd.cols, line, len(line)))
    lcd.init()
    for row, line in enumerate(lines):
        lcd.text(line, row)
finally:
    iface.stop()
