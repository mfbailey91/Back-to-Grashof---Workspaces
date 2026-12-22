# Work 01A case table

All statuses below are closed-set decisions. An interval endpoint or singleton is feasible. “Reference” means an exact authored-decimal, integer/rational or explicitly cardinal calculation. “Numerical” is the independently stored finite evaluation. A physical witness is accepted only after the direction decision is **YES** and production FK passes. The test sources are `check_uru_hardening.cjs`, `test_pointing_uru_hardening.py` and `check_uru_hardening_browser.cjs`.

## Nearby targets and contacts

| Case | Expected sphere / section | Observed sphere / section | Direction check | Fraction or phases | Evidence |
| --- | --- | --- | --- | --- | --- |
| C1: `(1,.25,1)`, `p=(0,.75,0)`, `λ=0` | PARTIAL / FULL | PARTIAL / FULL | `+x` YES | sphere `[1/3,1/3]`; section `[0,2π]`, both ends closed | exact containment; source witness and [capture](browser/hardening/work01a-c1.png) |
| C2: `p=(1e-14,.75,0)` | PARTIAL / PARTIAL | PARTIAL / PARTIAL | `+x` YES; `-x` NO | closed interval `[asin(5e-15), π-asin(5e-15)]` = `[5e-15,3.1415926535897882]` | rational sign oracle, source witness, global exclusion, [included capture](browser/hardening/work01a-c2-plus.png), [excluded capture](browser/hardening/work01a-c2-minus.png) |
| C3: `p=(0,.75000000000001,0)` | PARTIAL / NONE | PARTIAL / NONE | every selected phase NO | `[0,0]`; empty intervals and singletons | strict positive outer-shell expression for all phases; [capture](browser/hardening/work01a-c3.png) |
| Outer contact, `(1,.5,.5)`, `ρ=nextafter(2,-∞)` | PARTIAL / PARTIAL thin cap | PARTIAL / PARTIAL | `+x` YES | positive measure | explicit binary64 `0x3fffffffffffffff`; Fraction oracle |
| Outer contact at `ρ=2` | PARTIAL / PARTIAL singleton | PARTIAL / PARTIAL singleton | `+x` YES | singleton `β=π/2`, zero measure | exact equality and closed membership |
| Outer contact, `ρ=nextafter(2,+∞)` | NONE / NONE | NONE / NONE | `+x` NO | empty intervals and singletons | explicit binary64 `0x4000000000000001`; global outer exclusion |
| Inner contact, `(1,.5,.25)`, `ρ=nextafter(.25,-∞)` | NONE / NONE | NONE / NONE | `-x` NO | empty intervals and singletons | explicit binary64 `0x3fcfffffffffffff`; global inner exclusion |
| Inner contact at `ρ=.25` | PARTIAL / PARTIAL singleton | PARTIAL / PARTIAL singleton | `-x` YES | singleton `β=3π/2`, zero measure | exact equality and closed membership |
| Inner contact, `ρ=nextafter(.25,+∞)` | PARTIAL / PARTIAL thin cap | PARTIAL / PARTIAL | `-x` YES | positive measure | explicit binary64 `0x3fd0000000000001`; Fraction oracle |
| False-full control: `a=b=.5`, `c=2^-23`, `p=(0,1,0)`, `λ=0` | PARTIAL / NONE | PARTIAL / NONE | all selected phases excluded | `[0,0]`; support lower `1/70368744177664` | exact squared-radius exclusion |

## Opening, transformations and limits

| Case | Expected | Observed | Physical or exclusion evidence |
| --- | --- | --- | --- |
| Opening `(1,.8,.3)`, `p=(.3,0,0)`, whole sphere | PARTIAL, exact `8/9` | PARTIAL, fraction bounds `[8/9,8/9]` | `+x` globally excluded by inner shell; `+y` has two elbow-sign source lifts |
| Opening, `λ=0` | PARTIAL, measure `2π-2acos(7/9)` | PARTIAL, `4.923837669363099 rad` (`282.11511746203723°`) | closed intervals `[0,acos(7/9)]` and `[π-acos(7/9),2π]`; request retained separately from feasible reference |
| Opening, `λ=π/2` | FULL selected circle; sphere unchanged | FULL selected circle; sphere PARTIAL | `+y` source pose passes; [capture](browser/hardening/work01a-opening-plane-90.png) |
| T2 saved plane | PARTIAL sphere / FULL section | PARTIAL / FULL | original 585-sample positive returned ray retained; no component inference |
| T5 saved plane | PARTIAL sphere / FULL section | PARTIAL / FULL | original 579-sample positive returned ray retained; no component inference |
| C2 at scales `.01`, `1`, `100` | same PARTIAL section | same PARTIAL section and endpoints | exact authored decimals rescaled before classification |
| C2 under four cardinal world-z rotations | same PARTIAL section | same PARTIAL section | rotated `+` request YES and antipode NO in each cardinal basis |
| Seam control | singleton at `β=0=2π` | both phase endpoints admitted; adjacent subnormal phase rejected | closed seam singleton retained |
| Same plane under `λ+π` | phase-reversed same set | status and measure equal; membership maps `β ↦ 2π-β` | exact cardinal basis, not rounded trig |
| `c=0`, `ρ=M` | constant-radius FULL | FULL with constant contact | free terminal-direction limit |
| positive `c→0`, `ρ=M` | PARTIAL, sphere fraction tends to `1/2` | PARTIAL; tested `1e-14` fraction `1/2` | distinct positive-perturbation branch |
| near-outside positive `c` | NONE | NONE | strict outer exclusion |
| subnormal `c=Number.MIN_VALUE` | supported PARTIAL or bounded unresolved | PARTIAL with fraction interval containing `1/2`; no NaN | binary64 provenance retained |
| generic `λ=60°`, `c=3e-14`, requested `β=270°` | sphere PARTIAL; selected circle not FULL; request NO | sphere PARTIAL; circle PARTIAL with `[0,1]` fraction enclosure; request NO | rounded trig uncertainty exposed; [capture](browser/hardening/work01a-fallback.png) |

## Smallest unresolved case

For `(a,b,c)=(1,.5,.5)`, `p=(2,0,0)`, and a **derived** plane angle enclosed by `[-1e-16,1e-16]`, the outer-contact singleton can move across the rounded plane projection bound. The reference decision is therefore **UNKNOWN** between NONE and PARTIAL, while the nominal numerical status is PARTIAL and its fraction enclosure is `[0,1]`. The Lab shows amber, exports no verified unresolved witness, and preserves the original request in [the capture](browser/hardening/work01a-derived-plane.png).

Resolution requires either an exact authored/cardinal angle token or a tighter independently justified directed-rounding enclosure for the plane projection. A local trace, sampled phase grid or nominal trigonometric value is not sufficient.
