"use strict";
globalThis.Uru5cModel = (() => {
  const axes = ["x", "y", "z"];
  const planes = { XY: [0, 1, 2], XZ: [0, 2, 1], YZ: [1, 2, 0] };
  const grades = { Y: "YES", N: "NO", O: "OPEN", U: "UNCOMPUTED" };
  const stages = { finite_5a: "02F.5A", finite_b4: "5B ordinary", finite_5b: "5B release", finite_disk:"5C disk only", finite_autonomous:"5C automatic exclusions", finite: "5C admitted" };
  const layers = { reach: "Verified reach", full: "Full pointing", loss: "Reach with pointing loss", open: "Pointing OPEN", rOpen: "Reach OPEN", rUnknown: "Reach uncomputed" };
  const defaultVisibility = () => ({ reach: true, full: true, loss: false, open: true, rOpen: true, rUnknown: false });
  const ordered = value => JSON.stringify(value);
  function gcd(a, b) { while (b) [a, b] = [b, a % b]; return a < 0n ? -a : a; }
  function fraction(n, d) {
    if (!d) throw new Error("Zero denominator.");
    if (d < 0n) [n, d] = [-n, -d];
    const shared = gcd(n, d);
    return [n / shared, d / shared];
  }
  function rational(value) {
    const text = String(value).trim();
    if (/^[+-]?\d{1,300}(?:\/[+-]?\d{1,300})?$/.test(text)) {
      const [a, b = "1"] = text.split("/");
      return fraction(BigInt(a), BigInt(b));
    }
    const match = /^([+-]?)(\d{0,55})\.(\d{1,55})$/.exec(text);
    if (match) {
      const [, sign, whole, part] = match;
      return fraction(BigInt(sign + (whole || "0") + part), 10n ** BigInt(part.length));
    }
    throw new Error("Enter exact coordinates as fractions or finite decimals.");
  }
  const literal = ([n, d]) => d === 1n ? String(n) : n + "/" + d;
  const normalized = input => input.map(value => literal(rational(value)));
  const number = value => { const [n, d] = rational(value); return Number(n) / Number(d); };
  const samePoint = (a, b) => a?.length === 3 && b?.length === 3 && ordered(normalized(a)) === ordered(normalized(b));
  const pointLabel = point => "(" + point.join(", ") + ")";
  const mechanism = profile => ({
    abc: normalized(profile.abc), stops: profile.stops, units: profile.units,
    signs: profile.signs ?? [1, 1, 1, 1, 1], offsets: profile.offsets ?? [0, 0, 0, 0, 0],
  });
  const sameMechanism = (a, b) => !!a && !!b && ordered(mechanism(a)) === ordered(mechanism(b));
  function pointAt(grid, i) {
    if (!Number.isInteger(i) || i < 0 || i >= grid.fields.finite.length) throw new Error("Unknown center index.");
    return axes.map(axis => {
      const ticks = grid.axes[axis], index = i % ticks.length;
      i = Math.floor(i / ticks.length);
      return literal(fraction(BigInt(ticks[index]), BigInt(grid.denominator)));
    });
  }
  function lookup(grid, point) {
    if (!grid) return null;
    let result = 0;
    for (let i = 2; i >= 0; i--) {
      const [n, d] = rational(point[i]), v = n * BigInt(grid.denominator), ticks = grid.axes[axes[i]];
      if (v % d !== 0n) return null;
      const flat = ticks.indexOf(Number(v / d));
      if (flat === -1) return null;
      result = ticks.length * result + flat;
    }
    return result;
  }
  function closest(ticks, target) {
    let l = 0, r = ticks.length - 1;
    while (l < r) {
      const mid = (l + r) >> 1;
      if (ticks[mid] >= target) r = mid;
      else l = mid + 1;
    }
    return l > 0 && Math.abs(ticks[l - 1] - target) < Math.abs(ticks[l] - target) ? l - 1 : l;
  }
  function slice(grid, plane, offset) {
    const axis = planes[plane]?.[2];
    if (!grid || axis === undefined) return null;
    const ticks = grid.axes[axes[axis]], i = closest(ticks, number(offset) * grid.denominator);
    return { axis, i, offset: literal(fraction(BigInt(ticks[i]), BigInt(grid.denominator))) };
  }
  function checkedGrid(grid, descriptor) {
    if (!grid || !descriptor || grid.id !== descriptor.id || grid.window !== descriptor.window
        || grid.profile !== descriptor.profile || grid.registration !== descriptor.registration
        || !sameMechanism(grid, descriptor) || ordered(grid.axes) !== ordered(descriptor.axes)
        || grid.denominator !== descriptor.denominator || ordered(grid.order) !== ordered(axes)) {
      throw new Error("Workspace packet does not match the active registration.");
    }
    return grid;
  }
  function selection(grid, point) {
    const index = lookup(grid, point);
    const fields = {};
    for (const key of [...Object.keys(stages), "free", "position_direct", "position_implied", "position_effective"])
      fields[key] = grid && index !== null ? grid.fields[key][index] : "U";
    const ref = index === null ? null : grid.proof_refs?.[String(index)] ?? null;
    const local = index === null ? null : grid.inspections?.[String(index)] ?? null;
    return { point, index, fields, ref, local };
  }
  function displayGrade(code) { return grades[code] ?? "UNCOMPUTED"; }
  function chartPoint(ray, point, c) {
    if (!ray) return null;
    const parts = Array.isArray(ray) ? ray.map(number) : ray.squares?.map(v => {
      const value = number(v);
      return Math.sign(value) * Math.sqrt(Math.abs(value));
    });
    if (!parts || parts.length !== 3 || !parts.every(Number.isFinite) || !Math.hypot(...parts)) return null;
    const d = parts.map(value => value / Math.hypot(...parts));
    const w = point.map((v, i) => number(v) - c * d[i]), h = Math.hypot(w[0], w[1]), r = Math.hypot(...w);
    if (!h || !r) return null;
    return [w.reduce((sum, v, i) => sum + v * d[i] / r, 0), -w[2] * (w[0] * d[0] + w[1] * d[1]) / (r * h) + h * d[2] / r];
  }
  function stable(packet) {
    if (Array.isArray(packet)) return "["+packet.map(stable).join(",")+"]";
    if (packet && typeof packet==="object") return "{"+Object.keys(packet).sort().map(k=>JSON.stringify(k)+":"+stable(packet[k])).join(",")+"}";
    return JSON.stringify(packet);
  }
  async function physicalID(profile,point) {
    const scalar=value=>({arithmetic:"exact",value:literal(rational(value))});
    const request={schema:"uru.02f.request.v1",geometry:{lengths:profile.abc.map(scalar),target:point.map(scalar)},
      frame:"base-XYZ",length_unit:"model_length",axes:"ZYYZY",tool:"+X",question:"static_position",profile:profile.profile_wire};
    const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(stable(request)+"\n"));
    return [...new Uint8Array(bytes)].map(n=>n.toString(16).padStart(2,"0")).join("");
  }
  return { axes, planes, grades, stages, layers, defaultVisibility, rational, number, literal, normalized, samePoint,
           pointLabel, mechanism, sameMechanism, pointAt, lookup, closest, slice, checkedGrid, selection,
           displayGrade, chartPoint, stable, physicalID };
})();
