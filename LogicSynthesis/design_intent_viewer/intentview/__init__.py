"""Design Intent Viewer: view design-intent files with the RTL and OSS waveforms (VCD / FST).

Two viewers share the RTL reader, the waveform readers, the schematic, the timeline and the
statement-status display:

  intentview.upf   UPF Power Viewer (command upfview): power intent, IEEE 1801 UPF
  intentview.sdc   SDC Viewer (command sdcview): timing constraints, SDC

The command intentview starts either of them (intentview upf ... / intentview sdc ...).
"""

__version__ = '1.3.0'
