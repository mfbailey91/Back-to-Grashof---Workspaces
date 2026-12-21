"""Public address and numerical policy for the corrected Narrow solver."""
from types import MappingProxyType

METHOD = "uru.02f5f1.fixed-tip.v1"
POLICY = MappingProxyType({
    "edge_budget": 96,
    "edge_depth": 26,
    "bound": "checked signed open intervals",
})
PROOF_FIELDS = frozenset(("domain", "shoulder_case", "edges", "topology", "failure_bands", "stop"))


def policy_value(policy=None):
    value = dict(POLICY if policy is None else policy)
    defaults = dict(POLICY)
    if (value.keys() != defaults.keys() or value["bound"] != defaults["bound"]
            or type(value["edge_budget"]) is not int or not 4 <= value["edge_budget"] <= 4096
            or type(value["edge_depth"]) is not int or not 1 <= value["edge_depth"] <= 26):
        raise ValueError("unsupported corrected fixed-tip numerical policy")
    return value
