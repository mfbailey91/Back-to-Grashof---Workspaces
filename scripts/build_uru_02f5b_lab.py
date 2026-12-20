#!/usr/bin/env python3
"""Build the 02F.5B viewer from the verified projection and exact replay packs."""
from functools import partial

from build_uru_02f5a_lab import main
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise


if __name__ == "__main__":
    main(release="02f5b", engine_type=partial(Pointwise, coupled=True))
