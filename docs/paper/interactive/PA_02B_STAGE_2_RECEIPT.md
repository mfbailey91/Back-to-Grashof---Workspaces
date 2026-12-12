# PA-02B Stage 2 receipt

Open the [standalone demonstration](planar_parameter_space.html) directly in a
browser. The two screenshots show the same arm at
[restricted](screenshots/partial.png) and [full-heading](screenshots/complete.png)
targets. The [retained views](../../methods/parameter_atlas/02B_STAGE2_RETAINED_VIEWS.md)
document the controls and branch behavior.

**Revision.** Working tree on `codex/parameter-space-handoff` at `3dc392e`
with the local PA-02A and Stage 1 implementations. The
[fixture manifest](fixtures/stage2_controls.json) records SHA-256 identities of
the inputs used to generate the HTML and reference cases.

**Commands** from the repository root:

```bash
PYTHONPATH=src python -B docs/paper/interactive/build_stage2.py
node docs/paper/interactive/check_stage2.cjs
node docs/paper/interactive/check_stage2_browser.cjs \
  docs/paper/interactive/planar_parameter_space.html docs/paper/interactive/screenshots
PYTHONPATH=src MPLBACKEND=Agg python -B -m pytest -p no:cacheprovider \
  tests/test_parameter_atlas_planar.py tests/test_planar3r.py tests/test_fourbar.py tests/test_atlas.py
python3 scripts/check_markdown_links.py
```

Set `PA02B_PLAYWRIGHT_MODULE` to a local Playwright module path and
`PA02B_CHROME_PATH` to a local Chrome executable when needed.

**Results.** All 62 focused Python tests passed. The browser adapter matched 54
Python oracle states and 486 heading probes, with 1,325 feasible arc poses checked.
A repeat build reproduced the HTML and fixture bytes. Headless Chrome
158.0.8127.108 loaded the HTML offline and verified the length, radius, heading,
arc, preset, playback, and pause controls, plus synchronized poses, boundary
states, and a 390 px layout. Desktop and mobile screenshots were inspected.
The updated slice was checked for fixed-heading invariance, motion along a fixed
line under radius changes, and the equal-link arm through the chart origin.

**Limits.** The demonstration uses ideal, unrestricted planar joints with
length sliders from 0.10 to 4.00 m. Browser checks covered Chrome. The kickoff
referenced a separate package and fixture that were unavailable in this checkout,
so the local fixture is generated from the installed PA-02A and planar pose code.
