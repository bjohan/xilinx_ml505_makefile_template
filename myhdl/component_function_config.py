from myhdl import *
from functions.function_ids import functionId

t_State = enum('S_IDLE', 'S_COUNT', 'S_WORD', 'S_WRITTEN', 'S_HEADER', 'S_READ', 'S_OUT', 'S_TO_WRITE',
               'S_CYCLE', 'S_SAMPLE', 'S_BROADCAST')

# The FPGA's configuration port (ICAPE2 on 7 series, ICAP_VIRTEX5 on Virtex-5), the chip's
# serial number (DNA_PORT) and a value from the bitstream (USR_ACCESS). A request: a read
# count (16 bits, lowest byte first), then 32-bit words to write, lowest byte first; a
# last word that is not whole is dropped. The words are written with cs_n low and
# rdwr_n low, then read count words are read with rdwr_n high and sent back. rdwr_n only
# changes in a port clock with cs_n high. Reply: a 0 byte when the words are written,
# then the words read, lowest byte first. The port's clock, icap_clk, runs all the time
# at a quarter of ours (100 MHz at most), as the port needs clocks to restart the FPGA;
# cs_n is low for one port clock per word. The bits of each word go as given.
# After reset the 57-bit DNA is shifted in with dna_clk.
# Broadcast reply: the function id, then the id, usr_access and the DNA, 32 bits each.
@block
def function_config(reset, clk, i, o, icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o,
                    dna_clk, dna_read, dna_shift, dna_dout, usr_access):
    if len(i.data) != 8:
        raise ValueError("function_config: the bus must be 8 bits wide, got %d" % len(i.data))
    myFunctionId = Signal(intbv(functionId['config'])[32:])
    state = Signal(t_State.S_IDLE)
    returnTo = Signal(t_State.S_IDLE)               # where S_SAMPLE goes when the port cycle ends
    phase = Signal(modbv(0)[2:])                    # quarter of a port clock: rises after 0, falls after 2
    dnaMode = Signal(True)                          # cycles go to the DNA port; set until the DNA is in
    dnaCount = Signal(intbv(0, min=0, max=59))
    dna = Signal(modbv(0)[57:])
    info = Signal(intbv(0)[128:])                   # broadcast reply, lowest byte first
    readCount = Signal(intbv(0)[16:])
    word = Signal(modbv(0)[32:])
    nBytes = Signal(intbv(0, min=0, max=17))
    sampled = Signal(intbv(0)[32:])
    oValid = Signal(False)                          # copies of the outputs; VHDL cannot read out ports
    oData = Signal(intbv(0)[8:])
    oLast = Signal(False)
    iReady = Signal(False)
    oFree = Signal(False)
    clkR = Signal(False)
    csR = Signal(True)
    rdwrR = Signal(False)
    iR = Signal(intbv(0)[32:])
    csP = Signal(True)                              # inputs of the next port cycle
    rdwrP = Signal(False)
    iP = Signal(intbv(0)[32:])
    dnaClkR = Signal(False)
    dnaReadR = Signal(False)
    dnaShiftR = Signal(False)

    @always_comb
    def comb():
        oFree.next = o.ready or not oValid
        iReady.next = (state == t_State.S_IDLE and not dnaMode) or state == t_State.S_COUNT or state == t_State.S_WORD

    @always_comb
    def out_copy():
        i.ready.next = iReady
        o.valid.next = oValid
        o.data.next = oData
        o.last.next = oLast
        icap_clk.next = clkR
        icap_cs_n.next = csR
        icap_rdwr_n.next = rdwrR
        icap_i.next = iR
        dna_clk.next = dnaClkR
        dna_read.next = dnaReadR
        dna_shift.next = dnaShiftR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if oValid and o.ready:
            oValid.next = 0
        phase.next = phase + 1
        if phase == 0:
            clkR.next = 1
        elif phase == 2:
            clkR.next = 0
            dnaClkR.next = 0

        if state == t_State.S_IDLE:
            if dnaMode:
                # DNA: one READ cycle, then 57 SHIFT cycles; each samples dout before its edge
                if dnaCount == 58:
                    dnaMode.next = 0
                    dnaReadR.next = 0
                    dnaShiftR.next = 0
                else:
                    dnaReadR.next = dnaCount == 0
                    dnaShiftR.next = dnaCount != 0
                    dnaCount.next = dnaCount + 1
                    returnTo.next = t_State.S_IDLE
                    state.next = t_State.S_CYCLE
            elif i.valid:
                if i.last:
                    if i.data == 0xFF:
                        info.next = concat(intbv(0)[7:], dna, usr_access, myFunctionId)
                        nBytes.next = 0
                        state.next = t_State.S_BROADCAST
                else:
                    readCount.next[8:0] = i.data
                    state.next = t_State.S_COUNT

        elif state == t_State.S_COUNT:
            if i.valid:
                readCount.next[16:8] = i.data
                nBytes.next = 0
                if i.last:
                    state.next = t_State.S_WRITTEN
                else:
                    state.next = t_State.S_WORD

        elif state == t_State.S_WORD:
            if i.valid:
                word.next = concat(i.data, word[32:8])
                if nBytes == 3:
                    nBytes.next = 0
                    iP.next = concat(i.data, word[32:8])
                    csP.next = 0
                    rdwrP.next = 0
                    if i.last:
                        returnTo.next = t_State.S_WRITTEN
                    else:
                        returnTo.next = t_State.S_WORD
                    state.next = t_State.S_CYCLE
                else:
                    nBytes.next = nBytes + 1
                    if i.last:
                        state.next = t_State.S_WRITTEN

        elif state == t_State.S_WRITTEN:
            # one cycle with cs_n high, then the reply starts
            csP.next = 1
            returnTo.next = t_State.S_HEADER
            state.next = t_State.S_CYCLE

        elif state == t_State.S_HEADER:
            if oFree:
                oValid.next = 1
                oData.next = 0
                oLast.next = readCount == 0
                if readCount == 0:
                    state.next = t_State.S_IDLE
                else:
                    rdwrP.next = 1                  # cs_n is high
                    returnTo.next = t_State.S_READ
                    state.next = t_State.S_CYCLE

        elif state == t_State.S_READ:
            # each cycle with cs_n low gives one word
            csP.next = 0
            returnTo.next = t_State.S_OUT
            nBytes.next = 0
            state.next = t_State.S_CYCLE

        elif state == t_State.S_OUT:
            if oFree:
                oValid.next = 1
                oData.next = sampled[8:0]
                sampled.next = sampled >> 8
                oLast.next = nBytes == 3 and readCount == 1
                nBytes.next = nBytes + 1
                if nBytes == 3:
                    readCount.next = readCount - 1
                    if readCount == 1:
                        csP.next = 1
                        returnTo.next = t_State.S_TO_WRITE
                        state.next = t_State.S_CYCLE
                    else:
                        state.next = t_State.S_READ

        elif state == t_State.S_TO_WRITE:
            rdwrP.next = 0                          # cs_n is high
            returnTo.next = t_State.S_IDLE
            state.next = t_State.S_CYCLE

        elif state == t_State.S_CYCLE:
            # the inputs go out after phase 3, so they are steady when the clock rises
            if phase == 3:
                csR.next = csP
                rdwrR.next = rdwrP
                iR.next = iP
                state.next = t_State.S_SAMPLE

        elif state == t_State.S_SAMPLE:
            # the clock rises after phase 0; its output is sampled after phase 3, when
            # cs_n goes high again
            if phase == 0 and dnaMode:
                dnaClkR.next = 1
                dna.next = concat(dna[56:0], dna_dout)
            elif phase == 3:
                sampled.next = icap_o
                csR.next = 1
                state.next = returnTo

        elif state == t_State.S_BROADCAST:
            # [id], then [id, usr_access, DNA]
            if oFree:
                oValid.next = 1
                if nBytes == 0:
                    oData.next = myFunctionId[8:0]
                    oLast.next = 1
                else:
                    oData.next = info[8:0]
                    info.next = info >> 8
                    oLast.next = nBytes == 16
                if nBytes == 16:
                    state.next = t_State.S_IDLE
                else:
                    nBytes.next = nBytes + 1

    return comb, out_copy, logic
