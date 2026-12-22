#Set ISE_ATH to where your ISE is installed
ISE_PATH = /home/bjohan/opt/xilinx/14.7/ISE_DS
ISE_SETUP = $(ISE_PATH)/settings64.sh
define run_xilinx_environment
	@echo running \"$1\" in xilinx environmet
	bash -c 'source $(ISE_SETUP) ; $(1)'
endef

# Runs $2 in the xilinx environment in directory $1
define run_xilinx_in
	@echo running \"$2\" in xilinx environment in $1
	bash -c 'source $(ISE_SETUP) ; cd $1 ; $2'
endef

# Each board builds in build/<board>/: make ml505, make ac701, or make -j all
BOARDS = ml505 ac701
all: $(BOARDS)

MYHDL_NAMES = $(basename $(patsubst myhdl/generate_vhdl_%, myhdl/%, $(wildcard myhdl/generate_vhdl_*.py)))
MYHDL_GEN = $(addsuffix .vhd, $(MYHDL_NAMES)) myhdl/pck_myhdl_011.vhd
COREGEN_NAMES = $(basename  $(wildcard coregen_files/*.cgp))
COREGEN_GEN = $(addsuffix .vhd, $(COREGEN_NAMES))

# ML505: Virtex-5 XC5VLX50T
ml505: build/ml505/design.bit build/ml505/design.twr
build/ml505/design.prj: clk.vhd clk_125_enet.vhd template_project_top.vhd $(MYHDL_GEN) $(COREGEN_GEN)
build/ml505/design.ngd build/ml505/plan_ahead.tcl: ml505_board.ucf
build/ml505/%: PART = xc5vlx50t
build/ml505/%: SPEED = 1
build/ml505/%: PACKAGE = ff1136
build/ml505/%: TOP = template_project_top
build/ml505/%: XST_FAMILY_OPTS = $(ML505_XST_OPTS)
build/ml505/%: MAP_FAMILY_OPTS = -cm area
build/ml505/%: BITGEN_OPTS = $(ML505_BITGEN_OPTS)

# XST options that only exist for Virtex-5
define ML505_XST_OPTS
-verilog2001 YES
-mux_style Auto
-decoder_extract YES
-priority_extract Yes
-shift_extract YES
-xor_collapse YES
-mux_extract Yes
-slice_packing YES
endef

define ML505_BITGEN_OPTS
-w
-g DebugBitstream:No
-g Binary:no
-g CRC:Enable
-g ConfigRate:2
-g CclkPin:PullUp
-g M0Pin:PullUp
-g M1Pin:PullUp
-g M2Pin:PullUp
-g ProgPin:PullUp
-g DonePin:PullUp
-g InitPin:Pullup
-g CsPin:Pullup
-g DinPin:Pullup
-g BusyPin:Pullup
-g RdWrPin:Pullup
-g HswapenPin:PullUp
-g TckPin:PullUp
-g TdiPin:PullUp
-g TdoPin:PullUp
-g TmsPin:PullUp
-g UnusedPin:PullDown
-g UserID:0xFFFFFFFF
-g ConfigFallback:Enable
-g SelectMAPAbort:Enable
-g BPI_page_size:1
-g OverTempPowerDown:Disable
-g USR_ACCESS:Timestamp
-g JTAG_SysMon:Enable
-g DCIUpdateMode:AsRequired
-g StartUpClk:CClk
-g DONE_cycle:4
-g GTS_cycle:5
-g GWE_cycle:6
-g LCK_cycle:NoWait
-g Match_cycle:Auto
-g Security:None
-g DonePipe:No
-g DriveDone:No
-g Encrypt:No
endef

# AC701: Artix-7 XC7A200T
ac701: build/ac701/design.bit build/ac701/design.twr
build/ac701/design.prj: $(wildcard ac701/*.vhd) $(MYHDL_GEN)
build/ac701/design.ngd build/ac701/plan_ahead.tcl: ac701/ac701_board.ucf
build/ac701/%: PART = xc7a200t
build/ac701/%: SPEED = 2
build/ac701/%: PACKAGE = fbg676
build/ac701/%: TOP = ac701_top
build/ac701/%: XST_FAMILY_OPTS =
build/ac701/%: MAP_FAMILY_OPTS =
build/ac701/%: BITGEN_OPTS = $(AC701_BITGEN_OPTS)

# Boots from the SPI flash 4 bits wide at 45 MHz: the 90 MHz oscillator on EMCCLK
# (UG952) divided by 2; 90 MHz is too fast. Compressed, about 3.8 MB instead of 9.7 MB.
# USR_ACCESS holds the build time.
define AC701_BITGEN_OPTS
-w
-g UnusedPin:PullDown
-g USR_ACCESS:Timestamp
-g SPI_buswidth:4
-g ExtMasterCclk_en:div-2
-g Compress
endef

define XST_SCRIPT
set -tmpdir xst/projnav.tmp
set -xsthdpdir xst
run
-ifn design.prj
-ifmt mixed
-ofn design
-ofmt NGC
-p $(PART)-$(SPEED)-$(PACKAGE)
-top $(TOP)
-opt_mode Speed
-opt_level 1
-power NO
-iuc NO
-keep_hierarchy No
-netlist_hierarchy As_Optimized
-rtlview Yes
-glob_opt AllClockNets
-read_cores YES
-write_timing_constraints NO
-cross_clock_analysis NO
-hierarchy_separator /
-bus_delimiter <>
-case Maintain
-slice_utilization_ratio 100
-bram_utilization_ratio 100
-dsp_utilization_ratio 100
-lc Off
-reduce_control_sets Off
-fsm_extract YES -fsm_encoding Auto
-safe_implementation No
-fsm_style LUT
-ram_extract Yes
-ram_style Auto
-rom_extract Yes
-shreg_extract YES
-rom_style Auto
-auto_bram_packing NO
-resource_sharing YES
-async_to_sync NO
-use_dsp48 Auto
-iobuf YES
-max_fanout 100000
-bufg 32
-register_duplication YES
-register_balancing No
-optimize_primitives NO
-use_clock_enable Auto
-use_sync_set Auto
-use_sync_reset Auto
-iob Auto
-equivalent_register_removal YES
-slice_utilization_ratio_maxmargin 5
$(XST_FAMILY_OPTS)
endef
export XST_SCRIPT
export BITGEN_OPTS

# Any block can contain any other, so all are regenerated when one changes
MYHDL_SOURCES = $(wildcard myhdl/component_*.py) myhdl/interface_axi4s.py myhdl/functions/function_ids.py
myhdl/%.vhd: myhdl/generate_vhdl_%.py $(MYHDL_SOURCES)
	$(MAKE) -C myhdl $(@F)

coregen_files/%.vhd: coregen_files/%.cgp coregen_files/%.xco
	$(MAKE) -C coregen_files $(@F)

$(addprefix build/, $(BOARDS)):
	mkdir -p $@

# The tools run in build/<board>/, so the sources are two levels up
build/%/design.prj: | build/%
	@for i in $(filter %.v,$^); do echo "verilog work \"../../$$i\""; done > $@
	@for i in $(filter %.vhd,$^); do echo "vhdl work \"../../$$i\""; done >> $@

build/%/design.xst: Makefile build/%/design.prj
	@echo "$$XST_SCRIPT" > $@

#synthesize
build/%/design.syr build/%/design.ngc: build/%/design.xst
	mkdir -p $(@D)/xst/projnav.tmp
	$(call run_xilinx_in,$(@D),xst -intstyle ise -ifn design.xst -ofn design.syr)

#translate
build/%/design.ngd: build/%/design.ngc
	$(call run_xilinx_in,$(@D),ngdbuild -sd ../../coregen_files -intstyle ise -dd _ngo -nt timestamp -uc ../../$(filter %.ucf,$^) -p $(PART)-$(PACKAGE)-$(SPEED) design.ngc design.ngd)

#map
build/%/design_map.ncd build/%/design.pcf: build/%/design.ngd
	$(call run_xilinx_in,$(@D),map -p $(PART)-$(PACKAGE)-$(SPEED) -w -logic_opt off -ol high -t 1 -register_duplication off -global_opt off -mt off $(MAP_FAMILY_OPTS) -ir off -power off -o design_map.ncd design.ngd design.pcf)

#place and route
build/%/design.ncd: build/%/design_map.ncd build/%/design.pcf
	$(call run_xilinx_in,$(@D),par -w -intstyle ise -ol high -mt off design_map.ncd design.ncd design.pcf)

build/%/design.ut: Makefile | build/%
	@echo "$$BITGEN_OPTS" > $@

#timing report
build/%/design.twx build/%/design.twr: build/%/design.ncd
	$(call run_xilinx_in,$(@D),trce -intstyle ise -v 3 -s $(SPEED) -n 3 -fastpaths -xml design.twx design.ncd -o design.twr design.pcf)

#programming file
build/%/design.bit: build/%/design.ut build/%/design.ncd
	$(call run_xilinx_in,$(@D),bitgen -intstyle ise -f design.ut design.ncd)

build/%/plan_ahead.tcl: build/%/design.syr build/%/design.twx build/%/design.ncd
	@echo "start_gui" > $@
	@echo "create_project tmp_proj /tmp/tmp_proj -part $(PART) -force" >> $@
	@echo "set_property design_mode GateLvl [current_fileset]" >> $@
	@echo "add_files -norecurse design.ngc" >> $@
	@echo "import_files -force -norecurse" >> $@
	@echo "import_files -fileset constrs_1 -force -norecurse ../../$(filter %.ucf,$^)" >> $@
	@echo "import_as_run -run impl_1 -twx design.twx design.ncd" >> $@

plan_ahead_%: build/%/plan_ahead.tcl
	$(call run_xilinx_in,build/$*,planAhead -source plan_ahead.tcl)

xilinx_bash :
	$(call run_xilinx_environment, bash)

# Coregen GUI project for the ML505 cores
define COREGEN_OPTS
SET addpads = false
SET asysymbol = true
SET busformat = BusFormatAngleBracketNotRipped
SET createndf = false
SET designentry = VHDL
SET device = xc5vlx50t
SET devicefamily = virtex5
SET flowvendor = Other
SET formalverification = false
SET foundationsym = false
SET implementationfiletype = Ngc
SET package = ff1136
SET removerpms = false
SET simulationfiles = Behavioral
SET speedgrade = -1
SET verilogsim = false
SET vhdlsim = true
SET workingdirectory = ./tmp/
endef
export COREGEN_OPTS

ml505_coregen.cgp:
	echo "$$COREGEN_OPTS" > $@

coregen : ml505_coregen.cgp
	$(call run_xilinx_environment, coregen -p ml505_coregen.cgp)

program_ml505: build/ml505/design.bit
	djtgcfg prog -d JtagHs1 -i 4 -f $<

program_ac701: build/ac701/design.bit
	djtgcfg prog -d JtagSmt1 -i 0 -f $<

clean_%:
	rm -rf build/$*

clean:
	rm -rf build
	$(MAKE) -C myhdl clean
	$(MAKE) -C coregen_files clean

# Keep the intermediate files of the pattern rules
.SECONDARY:

.PHONY: all $(BOARDS) xilinx_bash coregen program_ml505 program_ac701 clean
