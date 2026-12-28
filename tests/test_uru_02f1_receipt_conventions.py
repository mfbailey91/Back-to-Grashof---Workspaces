"""Public regressions for two vetted failed decisions from the first freeze."""
import copy
import json

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.cache import Prepared
from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.verify import reopen, verify_vote

FIRST_FROZEN_CASES = json.loads(r'''{
  "lock": {
    "abc": [
      "1",
      "99/100",
      "7/20"
    ],
    "angles": {
      "offsets": [
        0,
        0,
        0,
        0,
        0
      ],
      "signs": [
        1,
        1,
        1,
        1,
        1
      ]
    },
    "id": "a9ae65a51dd2750daa8027a8419ff9b1",
    "p": [
      "-31490917166536043726481160919853493839/1248390999219286134588889195917386128225",
      "25476791984758132724839396185387076400/49935639968771445383555567836695445129",
      "77192324933917975536641561000/35239502851213578679702866209"
    ],
    "stops": [
      [
        106.0948486885,
        130.8987011872
      ],
      [
        -93.8778900534,
        -79.3979111133
      ],
      [
        17.3296026472,
        21.6627430026
      ],
      [
        -42.7794573885,
        -22.0415392562
      ],
      [
        0,
        0
      ]
    ]
  },
  "seam": {
    "abc": [
      "7/10",
      "17/10",
      "2/5"
    ],
    "angles": {
      "offsets": [
        18,
        18,
        35,
        21,
        -36
      ],
      "signs": [
        1,
        -1,
        -1,
        -1,
        -1
      ]
    },
    "id": "74c3ae532c27d57eda5a6772ae2e8b48",
    "p": [
      "192141490058141837643929724193641690922943239200897/279179395137535949135235994771752824091301257713645",
      "-83362764589509354416863274123174865116687734760000/55835879027507189827047198954350564818260251542729",
      "-5332630942979793929775775856252969440000/3953887179140631045040121739237023819129"
    ],
    "stops": [
      [
        [
          -107.638488599,
          -98.6411891005
        ],
        [
          -52.3688198195,
          -43.371520321
        ]
      ],
      [
        [
          22.1431471534,
          27.855960271
        ],
        [
          92.4246937673,
          98.1375068849
        ]
      ],
      [
        [
          -76.730666274,
          -46.788550895
        ],
        [
          -27.167142919,
          2.77497246
        ]
      ],
      [
        [
          197.4242556349,
          227.565226672
        ],
        [
          268.9299108852,
          299.0708819223
        ]
      ],
      [
        [
          -489.454890284,
          -476.9286269825
        ],
        [
          -430.6508690808,
          -418.1246057793
        ]
      ]
    ]
  }
}''')


@pytest.mark.parametrize("case", ["lock", "seam"])
def test_native_and_display_conventions_reopen_without_assistance(case):
    row = FIRST_FROZEN_CASES[case]
    request = physical_input(row)
    receipt = decide(request, policy=Policy(assisted=False, force_atlas=True), authored=row)
    final = reopen(receipt)
    assert (final["source_stage"], final["status"], final["strict_status"]) == ("F2", "YES", "OPEN")
    evidence = next(vote for vote in receipt["evidence"] if vote["source_stage"] == "F2")

    forged = copy.deepcopy(evidence)
    native = forged["proof"]["witness"]
    display = forged["witness"]
    if case == "lock":
        assert native["components"][-1] is None and display["components"][-1] == 0
        native["components"] = list(display["components"])
    else:
        assert native["turns"][3] == -1 and display["turns"][3] == 0
        native["turns"] = list(display["turns"])
    forged["id"] = digest({k:v for k,v in forged.items() if k != "id"})
    with pytest.raises(ValueError, match="changed witness|changed signed"):
        verify_vote(request, Prepared.build(request), receipt["calculation"], forged)
