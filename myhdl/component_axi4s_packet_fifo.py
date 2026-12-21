from myhdl import *

from interface_axi4s import Axi4sInterface
from component_dpbram import dpbram
from component_dpbram_fifo import dpbram_fifo
from component_axi4s_skidbuf import axi4s_skidbuf

#Fifo input data is committed on i.last. if discard is high during write, all 
#uncommitted data will be deleted. if discard is high at the same time as 
#i.last, data will be discarded. Committed frames are read into a skid buffer,
#together with their length, so o.valid does not depend on o.ready.
#dropWhenFull: for sources that cannot wait. i.ready is always high, and a frame
#that does not fit is dropped whole.
@block
def axi4s_packet_fifo(reset, clk, i, discard, o, length_out, depth, dropWhenFull=False):
    #Constants
    bits=len(i.data)
    lbits=len(length_out)
    
    #Shadow registers for reading outputs
    i_readys = Signal(True)     # the FIFO is empty after reset

    #Write address registers
    waddr = Signal(modbv(0, min = 0 , max = depth))
    waddrp1 = Signal(modbv(1, min = 0 , max = depth))
    comittedAddress = Signal(modbv(0, min=0, max=depth))
    comittedp1 = Signal(modbv(1, min=0, max=depth))

    #Read address registers
    ra = Signal(modbv(0, min = 0 , max = depth))
   

    #Registers to connect to memory, data+last
    writeWord =  Signal(intbv(0)[bits+1:])
    readWord =  Signal(intbv(0)[bits+1:])

    #Registers for unused memory ports
    dout_a_notused = Signal(intbv(0)[bits+1:])

    #Signals for combinatorial logic
    w = Signal(False) #Will be high when a write is peformed
    r = Signal(False) #Will be high when a read is performed
    empty = Signal(True)
    full = Signal(False)
    nextFull = Signal(False)
    overflow = Signal(False)    # dropWhenFull: a word of this frame did not fit
    dropFrame = Signal(False)   # dropWhenFull: the frame ends now and did not fit

    #pipeline registers representing delays in dpbram
    war = Signal(modbv(0, min = 0 , max = depth)) #Write available, address of data that is actually written and stored in dpbram
    lrar = Signal(modbv(-1, min = 0 , max = depth)) #Last read address, free to write again

    #Read side: words go from dpbram into a skid buffer, with the frame length beside them
    u = Axi4sInterface(bits+lbits)
    ub = Axi4sInterface(bits+lbits)
    readValid = Signal(False)                       # readWord holds the word read last cycle
    readSof = Signal(False)                         # ... and it was the first word of a frame
    sofReg = Signal(True)
    sof = Signal(True)                              # the next word to read starts a frame
    inSkid = Signal(intbv(0, min=0, max=3))         # words held by the skid buffer
    room = Signal(False)
    outTransfer = Signal(False)
    frameLength = Signal(modbv(0, min=0, max=depth))
    frameLengthHeld = Signal(modbv(0, min=0, max=depth))


    #signals for length fifo
    length_in = Signal(modbv(0, min=0, max=depth))
    length_inp1 = Signal(modbv(0, min=0, max=depth))
    length_in_ready = Signal(False)
    length_we = Signal(False)
    length_re = Signal(False)
    length_rd = Signal(modbv(0, min=0, max=depth))
    length_out_valid = Signal(False)
    length_empty = Signal(False)
    length_new_data = Signal(False)
    
    #instances
    dpbram_inst = dpbram(clk, w, waddr, writeWord, dout_a_notused, clk, ra, readWord, depth)
    # A frame has at least one word, so a length FIFO of the same depth never fills first
    length_fifo_inst = dpbram_fifo(reset, clk, length_in, length_we, length_in_ready, length_rd, length_re, length_out_valid, length_empty, length_new_data, depth)
    skidbuf_inst = axi4s_skidbuf(reset, clk, u, ub)

    @always_comb
    def combinatorial_logic():
        #Pack data together with last
        writeWord.next[bits:0] = i.data
        writeWord.next[bits] = i.last

        length_inp1.next = length_in+1
        comittedp1.next = comittedAddress+1

        if waddr == lrar:
            full.next = True
        else:
            full.next = False
            
        if waddrp1 == lrar:
            nextFull.next = True
        else:
            nextFull.next = False
            

        #Logic to determine if write is performed
        if i.valid and i_readys:
            w.next = True
        else:
            w.next = False

        if war == ra:
            empty.next = True
        else:
            empty.next = False

        #Shadow register assignment
        if dropWhenFull:
            i.ready.next = 1
            dropFrame.next = i.valid and i.last and (overflow or not i_readys)
        else:
            i.ready.next = i_readys
            dropFrame.next = 0

    @always_comb
    def read_logic():
        # The skid buffer (2 words) must have room for the word next cycle
        outTransfer.next = ub.valid and ub.ready
        if inSkid == 0:
            room.next = True
        elif inSkid == 1:
            room.next = ub.ready or not readValid
        else:
            room.next = ub.ready and not readValid
        # A word read last cycle tells if the next one starts a frame
        if readValid:
            sof.next = readWord[bits]
        else:
            sof.next = sofReg

    @always_comb
    def read_comb():
        # Read a committed word; the first word of a frame also reads its length
        r.next = room and not empty and (not sof or length_out_valid)
        length_re.next = room and not empty and sof and length_out_valid

    @always_comb
    def out_logic():
        if readSof:
            frameLength.next = length_rd
        else:
            frameLength.next = frameLengthHeld
        u.data.next[bits:0] = readWord[bits:0]
        u.data.next[bits+lbits:bits] = frameLength
        u.last.next = readWord[bits]
        u.valid.next = readValid
        o.data.next = ub.data[bits:0]
        length_out.next = ub.data[bits+lbits:bits]
        o.last.next = ub.last
        o.valid.next = ub.valid
        ub.ready.next = o.ready

    @always_seq(clk.posedge, reset=reset)
    def logic():
        #A frame that does not fit is dropped with dropWhenFull; otherwise the input waits
        if not reset:
            length_we.next = False
            #pipeline registers
            war.next = comittedAddress

            #Write logic
            if nextFull or full: #Ready to accept more data
                i_readys.next=False
            else:
                i_readys.next=True

            if w: #data was actually written
                waddr.next = waddr+1
                waddrp1.next = waddrp1+1
                length_in.next = waddr+1-comittedAddress
                if i.last and discard == False and not dropFrame:
                    comittedAddress.next = waddr+1
                    length_we.next = True

            if dropWhenFull and i.valid:
                if i.last:
                    overflow.next = False
                elif not i_readys:
                    overflow.next = True

            if discard or dropFrame:
                waddr.next = comittedAddress
                waddrp1.next = comittedAddress+1
                # ready again at once if the committed frames leave room
                i_readys.next = comittedAddress != lrar and comittedp1 != lrar

            #Read logic
            readValid.next = r
            readSof.next = r and sof
            sofReg.next = sof
            frameLengthHeld.next = frameLength
            if r:
                ra.next = ra+1
                lrar.next = ra
            if readValid and not outTransfer:
                inSkid.next = inSkid + 1
            elif outTransfer and not readValid:
                inSkid.next = inSkid - 1

    return logic, dpbram_inst, length_fifo_inst, skidbuf_inst, combinatorial_logic, read_logic, read_comb, out_logic

