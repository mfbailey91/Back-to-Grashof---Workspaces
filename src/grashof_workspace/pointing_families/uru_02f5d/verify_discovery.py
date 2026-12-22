"""Separate a directed exclusion from replay of its deterministic discovery."""
from ..uru_02f.request import encoded
from ..uru_02f3.directions import verify_heading
from ..uru_02f5c import missing, verify_disk


def verify_exclusion(q, ray, directed_receipt):
    """One independently valid direction settles exclusion, without discovery credit."""
    return (isinstance(directed_receipt,dict) and directed_receipt.get("strict_status")=="NO"
            and verify_heading(q,ray,directed_receipt))


def verify_discovery(q, disk, packet, *, exhaustive_general=False):
    """Replay the original ordered proposal stream through the same immutable policy.

    Requiring the regenerated packet to match checks the source and exact disk
    location, the first successful ray, the ordered proposals leading to that
    choice, the policy, and the total attempts. Valid directed exclusion alone
    cannot claim that this policy discovered the direction.
    """
    try:
        return (verify_disk.verify(q,disk) and missing.verify(q,disk,packet)
                and encoded(packet)==encoded(missing.search(q,disk,exhaustive_general=exhaustive_general)))
    except (TypeError,KeyError,ValueError,ArithmeticError):
        return False
