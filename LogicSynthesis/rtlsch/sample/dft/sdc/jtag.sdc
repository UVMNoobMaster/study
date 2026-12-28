# jtag.sdc : clock and pins of the JTAG, 10 MHz (every mode of the test, because
# the settings of the test come through it)
create_clock -name clk_tck -period 100.0 [get_ports tck]
# the tester changes tms and tdi 5 ns after the falling edge, and reads tdo 20 ns
# before the rising one. The period is so long that the delay of the clock tree
# hardly counts, so a virtual clock is not needed here
set_input_delay  -clock clk_tck -clock_fall 5.0 [get_ports {tms tdi}]
set_output_delay -clock clk_tck 20.0 [get_ports {tdo tdo_en}]
set_false_path -from [get_ports trst_n]
