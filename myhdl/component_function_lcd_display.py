from myhdl import *
from component_axi4s_packer import axi4s_packer
from functions.function_ids import functionId
t_State = enum('S_IDLE', 'S_BC_ID', 'S_DATA', 'S_SETUP', 'S_E_HIGH', 'S_HOLD', 'S_WAIT', 'S_REPLY', 'S_RESPOND')

# Write-only driver for an HD44780 character display in 4-bit mode (RW tied low).
# Request: a control byte, then the bytes to write. Control bit 0 is RS (0 command,
# 1 character data); bit 1 sends only the high nibble of each byte, for the reset
# sequence at initialization. Each nibble: RS and data 1 us before E, E high 1 us,
# 1 us hold. After each byte 50 us, or 2 ms after a clear or home command (below 4).
# Reply, when the last byte is done: two 32-bit words, the number of bytes written
# and the geometry (cols in bits 15:0, rows in 31:16). A control byte alone writes
# nothing and is answered with 0.
# Broadcast reply: the function id, then the id and the geometry.
@block
def function_lcd_display(reset, clk, i, o, lcd_data, lcd_e, lcd_rs, clkFreq=125e6, cols=16, rows=2):
    bw = len(i.data) #bus width
    hww = 32 #Header word width
    if bw != 8:
        raise ValueError("function_lcd_display: the bus must be 8 bits wide, got %d" % bw)
    if len(lcd_data) != 4:
        raise ValueError("function_lcd_display: lcd_data must be 4 bits wide, got %d" % len(lcd_data))
    if not (1 <= cols < 1 << 16 and 1 <= rows < 1 << 16):
        raise ValueError("function_lcd_display: cols and rows must be 1 to 65535, got %d and %d" % (cols, rows))
    def cycles(seconds):
        return max(1, int(-(-seconds*clkFreq // 1)))
    tNibble = cycles(1e-6)
    tByte = cycles(50e-6)
    tLong = cycles(2e-3)
    myFunctionId = Signal(intbv(functionId['lcd_display'])[hww:])
    geometry = Signal(intbv((rows << 16) | cols)[hww:])

    state = Signal(t_State.S_IDLE)
    timer = Signal(intbv(0, min=0, max=tLong+1))
    iReady = Signal(False)
    rs = Signal(False)
    nibbleOnly = Signal(False)
    lowNibble = Signal(False)
    byte = Signal(intbv(0)[8:])
    lastByte = Signal(False)
    count = Signal(modbv(0)[hww:])

    lcdDataR = Signal(intbv(0)[4:])  # copies of the outputs; VHDL cannot read out ports
    lcdER = Signal(False)
    lcdRsR = Signal(False)

    inWords = Signal(intbv(0)[2*hww:])
    inValid = Signal(False)
    inReady = Signal(False)
    txOne = Signal(False)

    i_packer = axi4s_packer(reset, clk, o, inWords, inValid, inReady, txOne)

    @always_comb
    def out_copy():
        i.ready.next = iReady
        lcd_data.next = lcdDataR
        lcd_e.next = lcdER
        lcd_rs.next = lcdRsR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if timer != 0:
            timer.next = timer - 1

        elif state == t_State.S_IDLE:
            iReady.next = 1
            if i.valid and iReady:
                count.next = 0
                if i.last and i.data == 0xFF:
                    iReady.next = 0
                    inWords.next[bw:0] = myFunctionId[bw:0]
                    txOne.next = 1
                    inValid.next = 1
                    state.next = t_State.S_BC_ID
                elif i.last:
                    iReady.next = 0
                    state.next = t_State.S_REPLY
                else:
                    rs.next = i.data[0]
                    nibbleOnly.next = i.data[1]
                    state.next = t_State.S_DATA

        elif state == t_State.S_BC_ID:
            if inReady:
                # id frame taken; send id and geometry
                inWords.next[hww:0] = myFunctionId
                inWords.next[2*hww:hww] = geometry
                txOne.next = 0
                state.next = t_State.S_RESPOND

        elif state == t_State.S_DATA:
            if i.valid and iReady:
                iReady.next = 0
                byte.next = i.data
                lastByte.next = i.last
                lowNibble.next = 0
                lcdRsR.next = rs
                lcdDataR.next = i.data[8:4]
                timer.next = tNibble - 1
                state.next = t_State.S_SETUP

        elif state == t_State.S_SETUP:
            lcdER.next = 1
            timer.next = tNibble - 1
            state.next = t_State.S_E_HIGH

        elif state == t_State.S_E_HIGH:
            lcdER.next = 0
            timer.next = tNibble - 1
            state.next = t_State.S_HOLD

        elif state == t_State.S_HOLD:
            if not lowNibble and not nibbleOnly:
                lowNibble.next = 1
                lcdDataR.next = byte[4:0]
                timer.next = tNibble - 1
                state.next = t_State.S_SETUP
            else:
                if not rs and not nibbleOnly and byte < 4:
                    timer.next = tLong - 1
                else:
                    timer.next = tByte - 1
                state.next = t_State.S_WAIT

        elif state == t_State.S_WAIT:
            count.next = count + 1
            if lastByte:
                state.next = t_State.S_REPLY
            else:
                iReady.next = 1
                state.next = t_State.S_DATA

        elif state == t_State.S_REPLY:
            inWords.next[hww:0] = count
            inWords.next[2*hww:hww] = geometry
            txOne.next = 0
            inValid.next = 1
            state.next = t_State.S_RESPOND

        elif state == t_State.S_RESPOND:
            if inReady:
                inValid.next = 0
                state.next = t_State.S_IDLE

    return logic, out_copy, i_packer
