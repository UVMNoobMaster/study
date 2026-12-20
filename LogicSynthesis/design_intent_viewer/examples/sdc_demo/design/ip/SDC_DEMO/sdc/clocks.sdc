#==============================================================================
# SDC_DEMO : clocks
#   read order : clocks.sdc -> io.sdc -> exceptions.sdc
#   SDC_MODE   : func (default) | scan   (sdcview --sdc-var SDC_MODE=scan)
#==============================================================================
if {![info exists SDC_MODE]} {
  set SDC_MODE func
}
set SYS_PERIOD 5.0

# primary clocks
create_clock -name CLK_SYS -period $SYS_PERIOD [get_ports clk_sys]
create_clock -name CLK_EXT -period 30.0 -waveform {0 15} [get_ports clk_ext]

# divided clock (CLKDIV #(.DIV(2)) toggles on every clk_sys rising edge)
create_generated_clock -name CLK_DIV2 -source [get_ports clk_sys] -divide_by 2 \
  [get_pins u_clkdiv/clk_out]

# virtual clock of the device that reads slow_out
create_clock -name VCLK_SLOW -period 10.0

set_clock_uncertainty -setup 0.20 [get_clocks {CLK_SYS CLK_DIV2}]
set_clock_uncertainty -hold 0.05 [get_clocks {CLK_SYS CLK_DIV2}]
set_clock_uncertainty 0.30 [get_clocks CLK_EXT]
set_clock_latency -source 0.5 [get_clocks CLK_SYS]
set_clock_transition 0.10 [all_clocks]

# CLK_EXT is asynchronous to the system clocks (crossed by u_sync2)
set_clock_groups -asynchronous -name ASYNC_EXT \
  -group [get_clocks CLK_EXT] \
  -group [get_clocks {CLK_SYS CLK_DIV2}]
