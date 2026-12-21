from myhdl import *
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_merge import axi4s_merge
from interface_axi4s import Axi4sInterface

# Frames from through pass unchanged; frames from merge get address prepended.
# Whole frames are merged onto o; when both inputs have a frame, they take turns.
@block
def axi4s_address_merge(reset, clk,
        through, merge, address, o):

    addressSignal = Signal(intbv(address)[len(o.data):])
    prepended = Axi4sInterface(len(through.data))
    prepender_inst = axi4s_prepender(reset, clk, merge, prepended, addressSignal)
    merge_inst = axi4s_merge(reset, clk, through, prepended, o)

    return prepender_inst, merge_inst
