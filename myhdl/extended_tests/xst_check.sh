#!/bin/bash
# Synthesizes each generated VHDL file on its own with Xilinx XST and reports parse
# errors and latches, which the simulations cannot find. Usage: xst_check.sh [file.vhd ...]
# (default: every ../*.vhd). Needs ISE 14.7; set XILINX_SETTINGS if it is elsewhere.
SETTINGS=${XILINX_SETTINGS:-/opt/Xilinx/14.7/ISE_DS/settings64.sh}
PART=xc5vlx50t-1-ff1136
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/.." && pwd)
[ -f "$SETTINGS" ] || { echo "xst_check: $SETTINGS not found, set XILINX_SETTINGS"; exit 2; }
files=("$@"); [ ${#files[@]} -eq 0 ] && files=("$src"/*.vhd)
set --   # settings64.sh would take our arguments as its install path
source "$SETTINGS" > /dev/null
command -v xst > /dev/null || { echo "xst_check: xst not found after sourcing $SETTINGS"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
bad=0
for f in "${files[@]}"; do
    f=$(cd "$(dirname "$f")" && pwd)/$(basename "$f")
    name=$(basename "$f" .vhd)
    [ "$name" = pck_myhdl_011 ] && continue
    d="$work/$name"; mkdir -p "$d/xst/projnav.tmp"
    printf 'vhdl work "%s"\nvhdl work "%s"\n' "$src/pck_myhdl_011.vhd" "$f" > "$d/p.prj"
    printf 'set -tmpdir "xst/projnav.tmp"\nset -xsthdpdir "xst"\nrun\n-ifn p.prj\n-ifmt mixed\n-ofn %s\n-ofmt NGC\n-p %s\n-top %s\n-iobuf NO\n' \
        "$name" "$PART" "$name" > "$d/x.xst"
    (cd "$d" && xst -ifn x.xst -ofn x.srp > /dev/null 2>&1)
    if [ ! -f "$d/x.srp" ]; then bad=1; echo "FAIL: $name: XST wrote no report"; continue; fi
    errors=$(grep -c "^ERROR" "$d/x.srp")
    latches=$(grep -o "Found [0-9]*-bit latch for signal <[^>]*>" "$d/x.srp" | sed 's/.*<\(.*\)>/\1/' | sort -u | tr '\n' ' ')
    if [ "$errors" -gt 0 ]; then
        bad=1; echo "FAIL: $name: $errors errors"; grep "^ERROR" "$d/x.srp" | head -3 | sed 's/^/   /'
    elif [ -n "$latches" ]; then
        bad=1; echo "FAIL: $name: latches on $latches"
    else
        echo "ok   $name"
    fi
done
exit $bad
