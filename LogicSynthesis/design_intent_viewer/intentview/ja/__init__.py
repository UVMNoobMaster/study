"""Japanese explanations shown when the mouse is over a statement or a part of a block diagram.

  commands     what each UPF / SDC / Tcl command does and what its options mean
  reasons      Japanese status labels and the translation of the status reasons
  statements   tooltip of one statement (GUI and HTML report use the same HTML fragment)
  schematic    tooltips of the block diagram parts (modules, ports, wires, cells, tags, badges)
"""

from .reasons import STATUS_JA, reason_ja, status_ja  # noqa: F401
from .statements import statement_tip  # noqa: F401
