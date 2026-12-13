# use the following to reproduce \n
placement_for_adder_transferrable/ \n
├── preprocessor.py & scheduler.py \n
├── adder_n28_clifford_t.qasm \n
└── placements/ \n
    ├── verify_2x2_noRotate_alter01aligned.py [最優 45t]\n
    ├── verify_6x5_noRotate.py   [稀疏 46t]\n
    ├── verify_2x1_noRotate.py   [伸縮 46t]\n
    └── verify_2x2_rotatable_48t [可旋 48t]\n
# use the following to see the results\n
verify_output/\n
├── 2x1_noRotate/\n
    ├── 12figs  <----------------------------FIGURES HERE!!!!
    ├── pair_2x1_elastic_scheduler.py   <--clean src code!!
    ├── ....zip
├── 2x2_noRotate...
├── 2x2_rotatable_M2...
└── 6x5_noRotate...
