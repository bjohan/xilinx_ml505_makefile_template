# Extended tests: "make" runs every xtest_*.py once, "make fuzz" runs long fuzzing,
# "make xst" synthesizes each generated VHDL file and reports errors and latches.
PYTHON = ../pyenv/bin/python3
XTESTS = $(wildcard xtest_*.py)
FUZZ ?= 200

all: $(XTESTS:.py=.ok)

# A test is rerun when it, the harness or any component changes
%.ok: %.py xtb.py $(wildcard ../component_*.py) ../interface_axi4s.py
	$(PYTHON) $<
	touch $@

fuzz:
	@for t in $(XTESTS); do \
		$(PYTHON) $$t --seeds 0 --fuzz $(FUZZ) > $$t.fuzz.log || { tail -8 $$t.fuzz.log; exit 1; }; \
		tail -1 $$t.fuzz.log; \
	done

xst:
	./xst_check.sh

clean:
	rm -f *.ok *.vcd *.fuzz.log

.PHONY: all fuzz xst clean
