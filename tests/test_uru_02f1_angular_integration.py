"""The public solver accepts an independently checked angular partition."""
from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.verify import reopen


def test_retained_asymmetric_open_closes_through_position_contract():
    row = {'abc': ['31/20', '7/5', '1/20'], 'p': [-1.4212725283566519, 0.8217397734611097, 1.519121016472102], 'stops': [[-113, 75], [-130, 108], [37, 171], [-150, 75], [-117, 109]]}
    record = decide(physical_input(row), policy=Policy(assisted=False))
    view = reopen(record)
    assert view["method"] == "signed-angular-boxes"
    assert view["source_stage"] == "angular-bound"
    assert view["strict_status"] == "NO"
    assert view["coverage"] == "OPEN"
    angular = next(x for x in record["evidence"] if x["source_stage"] == "angular-bound")
    assert angular["proof"]["max_boxes"] == record["calculation"]["policy"]["angular_boxes"]
