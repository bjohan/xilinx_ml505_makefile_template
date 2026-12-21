import socket
import threading
from functions.interface import MappingFrameBuffer

class UdpLink:
    """Function frames over UDP: one frame per datagram, so no escaping."""
    def __init__(self, host, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # A debug capture arrives faster than Python reads it; the kernel keeps the rest
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8 << 20)
        self.sock.connect((host, port))
        self.sock.settimeout(0.1)

    def writeFrame(self, frame):
        self.sock.send(bytes(frame))

    def readFrame(self):
        """A frame, or None if none came within 0.1 s."""
        try:
            return self.sock.recv(2048)
        except (socket.timeout, ConnectionRefusedError):
            return None

class UdpFunctionInterface:
    """The functions of the board at host, over UDP. The same as FunctionInterface,
    which uses a serial link."""
    def __init__(self, host, port=4660, timeout=2):
        self.link = UdpLink(host, port)
        self.frameMapper = MappingFrameBuffer(self.link)
        self.stopEvent = threading.Event()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        self.frameMapper.startInitSequence()
        if not self.frameMapper.waitInitComplete(timeout):
            self.stop()
            raise TimeoutError("No answer from %s:%d within %g s. Is the board programmed, and does "
                               "'ip route get %s' name the port it is connected to?" % (host, port, timeout, host))

    def read(self):
        while not self.stopEvent.is_set():
            frame = self.link.readFrame()
            if frame:
                self.frameMapper.processFrame(frame)

    def stop(self):
        self.stopEvent.set()
        self.reader.join()
