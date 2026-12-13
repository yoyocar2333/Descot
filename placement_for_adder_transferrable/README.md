```text
# use the following to reproduce
placement_for_adder_transferrable/
├── preprocessor.py & scheduler.py
├── adder_n28_clifford_t.qasm
└── placements/
    ├── verify_2x2_noRotate_alter01aligned.py [最優 45t]
    ├── verify_6x5_noRotate.py               [稀疏 46t]
    ├── verify_2x1_noRotate.py               [伸縮 46t]
    └── verify_2x2_rotatable_48t             [可旋 48t]

# use the following to see the results
verify_output/
└── 2x1_noRotate/
    ├── 12figs  <----------------------------FIGURES HERE!!!!
    ├── pair_2x1_elastic_scheduler.py   <--clean src code!!
    ├── ....zip
    ├── 2x2_noRotate...
    ├── 2x2_rotatable_M2...
    └── 6x5_noRotate...
```
