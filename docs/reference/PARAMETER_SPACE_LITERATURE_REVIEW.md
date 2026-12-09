# Parameter-space classification: literature notes

**Status:** Paper preparation; source annotations and research framing.
**Updated:** 2026-12-08.

## Why these references belong in the introduction

Mechanism classification in a nondimensional parameter space is established
prior work. Our proposed contribution is the task-specific map from a manipulator
query to a mechanism descriptor, the behavior predicate needed for that task,
and the evidence required to recover workspace capability from those predicates.
The planar case supplies an exact control and a clear visual introduction.

### Barker (1985): parameter-space classification is an established starting point

Clark R. Barker, **A Complete Classification of Planar Four-bar Linkages**,
*Mechanism and Machine Theory* **20**(6), 535–554, 1985.
[DOI](https://doi.org/10.1016/0094-114X(85)90071-0);
[author's university record and abstract](https://scholarsmine.mst.edu/min_nuceng_facwork/1722/).

Barker organizes planar four-bars using three nondimensional link ratios.
Assembly and change-point planes partition that space into behavior classes.
This directly precedes our parameter-space framing. Cite it as the introduction
to the idea, rather than presenting parameter-space classification itself as
new. The annotation here is based on the university abstract and bibliographic
record; a detailed comparison of classification conventions needs the full paper.

### Hayes, Rotzoll, and Husty (2019): geometry of a design parameter space

M. J. D. Hayes, Mirja Rotzoll, and Manfred L. Husty,
**Design Parameter Space of Planar Four-bar Linkages**, in *Advances in Mechanism
and Machine Science*, Mechanisms and Machine Science **73**, 229–238, 2019.
[DOI](https://doi.org/10.1007/978-3-030-20131-9_23);
[author-hosted paper](https://carleton.ca/johnhayes/wp-content/uploads/sites/237/Planar_4R_Design_Parameter_Space_Web.pdf).

The paper relates factors of an algebraic input-output equation to an octahedral
design parameter construction. Its ground-length normalization differs from our
sum-normalized, role-preserving coordinates. Cite this geometric precedent,
and explicitly define our coordinates before comparing any regions or figures.
Do not identify the two octahedra merely because their drawings look similar.

### He, Hayakawa, and Ohsaki (2024 version): spherical configuration spaces

Zeyuan He, Kentaro Hayakawa, and Makoto Ohsaki,
**Real and complexified configuration spaces for spherical 4-bar linkages**,
arXiv:2308.03765, version 2, 4 December 2024; first submitted in 2023.
[Versioned preprint](https://arxiv.org/abs/2308.03765v2);
[HTML](https://arxiv.org/html/2308.03765v2);
[DOI](https://doi.org/10.48550/arXiv.2308.03765).

The note collects symbolic parametrizations of real and complexified spherical
four-bar configuration spaces and provides visualization code. It is useful for
the distinction between angular geometry, assembly components, and observable
motion. This is spherical 4R background, not a solution of general spatial UURU
geometry. Complex solutions alone do not establish real, physically accessible
components or their task coverage.

## Suggested paper bridge

Classical linkage classifications motivate describing mechanism behavior as
regions in a geometric parameter space. We use an exact planar manipulator
example to connect such a region to a workspace: each task position determines a
virtual four-bar, and full terminal-angle coverage selects a role-aware subset
of the normalized four-bar space. We then investigate how much of this
construction survives for source-generated spatial mechanisms and pointing
tasks.

The inverse-image statement is a mathematical formulation of that construction.
With a complete behavior-preserving descriptor it can be definitional. A useful
spatial result needs more: a sufficient descriptor, a characterization or
validated approximation of its behavior region, and a proven connection between
the mechanism family and the parent task image. Those obligations are the
research work, not consequences of writing an inverse image.

## Notes for the review and bibliography

- Use the existing planar result as a control, not as a claim to have discovered
  Grashof classification or normalized linkage parameter spaces.
- Compare observables explicitly: rotation of some link, rotation of a designated
  link relative to ground, full task orientation, and motion on a selected
  component are different predicates.
- Record whether a source treats real configurations, complexified solutions,
  ideal unrestricted joints, singular assemblies, or physically constrained
  motion. These distinctions determine which claim can be transferred.
- Starting with five-axis pointing changes the output target to the sphere; it
  does not turn spatial axis geometry into four scalable lengths.
- Bibliographic entries are in [parameter_space.bib](parameter_space.bib).
  Derivations and notation are in the
  [parameter-space formulation](../theory/PARAMETER_SPACE_WORKSPACE_FORMULATION.md).
