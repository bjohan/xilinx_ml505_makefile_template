from myhdl import *

# For simulations: frames from and to a UDP socket, one frame per datagram. Replies go to
# whoever sent the last datagram.
@block
def udp_rx(reset, clk, o, sock, peer):
    @instance
    def logic():
        yield reset.negedge
        while True:
            try:
                frame, peer['address'] = sock.recvfrom(2048)
            except BlockingIOError:
                yield clk.posedge
                continue
            for n, w in enumerate(frame):
                o.data.next, o.last.next, o.valid.next = w, n == len(frame) - 1, 1
                yield clk.posedge
                while not o.ready:
                    yield clk.posedge
            o.valid.next = 0
    return logic

@block
def udp_tx(reset, clk, i, sock, peer):
    @instance
    def logic():
        frame = b''
        yield reset.negedge
        i.ready.next = 1
        while True:
            yield clk.posedge
            if i.valid and i.ready:
                frame += bytes([int(i.data)])
                if i.last:
                    sock.sendto(frame, peer['address'])
                    frame = b''
    return logic
