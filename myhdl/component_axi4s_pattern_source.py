from myhdl import *

t_State = enum('S_IDLE', 'S_FRAME', 'S_GAP')

# Sends frames of length bytes while run is high. A frame starts with its 32-bit
# number, lowest byte first, then bytes counting 0, 1, 2 ... gap + 2 idle cycles
# follow each frame. A frame in progress is finished when run goes low. length and
# gap are read when a frame starts; length below 4 counts as 4. sent counts the
# frames sent, and is the number of the next frame.
@block
def axi4s_pattern_source(reset, clk, o, run, length, gap, sent):
    state = Signal(t_State.S_IDLE)
    n = Signal(intbv(0, min=0, max=2**len(length)))     # index of the next word
    lengthR = Signal(intbv(4, min=0, max=2**len(length)))
    gapR = Signal(intbv(0)[len(gap):])
    count = Signal(intbv(0)[len(gap):])
    frameNo = Signal(modbv(0)[32:])
    counted = Signal(modbv(0)[8:])                      # data byte n - 4
    word = Signal(intbv(0)[8:])                         # word n of the frame
    oValid = Signal(False)                              # copies of the outputs; VHDL cannot read out ports
    oData = Signal(intbv(0)[8:])
    oLast = Signal(False)
    advance = Signal(False)                             # the output register can take a word

    @always_comb
    def comb():
        counted.next = n - 4
        if n == 0:
            word.next = frameNo[8:0]
        elif n == 1:
            word.next = frameNo[16:8]
        elif n == 2:
            word.next = frameNo[24:16]
        elif n == 3:
            word.next = frameNo[32:24]
        else:
            word.next = counted
        advance.next = o.ready or not oValid

    @always_comb
    def out_copy():
        o.valid.next = oValid
        o.data.next = oData
        o.last.next = oLast
        sent.next = frameNo

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if state == t_State.S_IDLE:
            if run:
                if length < 4:
                    lengthR.next = 4
                else:
                    lengthR.next = length
                gapR.next = gap
                n.next = 0
                state.next = t_State.S_FRAME

        elif state == t_State.S_FRAME:
            if advance:
                if n == lengthR:
                    oValid.next = 0
                    oLast.next = 0
                    frameNo.next = frameNo + 1
                    if gapR == 0:
                        state.next = t_State.S_IDLE
                    else:
                        count.next = gapR
                        state.next = t_State.S_GAP
                else:
                    oValid.next = 1
                    oData.next = word
                    oLast.next = n == lengthR - 1
                    n.next = n + 1

        elif state == t_State.S_GAP:
            if count == 1:
                state.next = t_State.S_IDLE
            else:
                count.next = count - 1

    return comb, out_copy, logic
