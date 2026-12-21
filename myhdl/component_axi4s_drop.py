from myhdl import *

# Takes every word and discards it.
@block
def axi4s_drop(i):
    alwaysReady = Signal(True)  # not driven; a constant 1 (always_comb needs an input)

    @always_comb
    def comb():
        i.ready.next = alwaysReady
    return comb
