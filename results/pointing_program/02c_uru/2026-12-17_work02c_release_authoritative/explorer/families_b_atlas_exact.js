/* Exact-decimal point predicates and analytical ray events for Family B (RUU). */
"use strict";

(() => {
  const absBig = value => value < 0n ? -value : value;
  function gcd(left, right) {
    left = absBig(left); right = absBig(right);
    while (right) [left, right] = [right, left % right];
    return left || 1n;
  }
  function rational(numerator, denominator = 1n) {
    if (!denominator) throw new RangeError("zero rational denominator");
    if (denominator < 0n) { numerator = -numerator; denominator = -denominator; }
    if (!numerator) return {n:0n, d:1n};
    const divisor = gcd(numerator, denominator);
    return {n:numerator / divisor, d:denominator / divisor};
  }
  const add = (left, right) => rational(
    left.n * right.d + right.n * left.d,
    left.d * right.d,
  );
  const subtract = (left, right) => rational(
    left.n * right.d - right.n * left.d,
    left.d * right.d,
  );
  const multiply = (left, right) => rational(left.n * right.n, left.d * right.d);
  const square = value => multiply(value, value);
  const negate = value => rational(-value.n, value.d);
  const absolute = value => value.n < 0n ? negate(value) : value;
  const compare = (left, right) => {
    const difference = left.n * right.d - right.n * left.d;
    return difference < 0n ? -1 : difference > 0n ? 1 : 0;
  };
  const text = value => value.d === 1n ? String(value.n) : `${value.n}/${value.d}`;
  const ZERO = rational(0n);

  function integerSquareRoot(value) {
    if (value < 0n) throw new RangeError("square root requires a nonnegative integer");
    if (value < 2n) return value;
    let previous = value;
    let next = (previous + 1n) / 2n;
    while (next < previous) {
      previous = next;
      next = (next + value / next) / 2n;
    }
    return previous;
  }

  function rationalSquareRoot(value) {
    if (value.n < 0n) throw new RangeError("square root requires a nonnegative rational");
    const numerator = integerSquareRoot(value.n);
    const denominator = integerSquareRoot(value.d);
    return numerator * numerator === value.n && denominator * denominator === value.d ?
      rational(numerator, denominator) : null;
  }

  function margin(rationalPart, coefficient, radicand) {
    const root = rationalSquareRoot(radicand);
    return root === null ?
      {kind:"quadratic-surd", rational:rationalPart, coefficient, radicand} :
      add(rationalPart, multiply(coefficient, root));
  }

  function exactSign(value) {
    if (value.kind !== "quadratic-surd") return compare(value, ZERO);
    const rationalSign = compare(value.rational, ZERO);
    const coefficientSign = compare(value.coefficient, ZERO);
    if (!coefficientSign || !value.radicand.n) return rationalSign;
    if (!rationalSign) return coefficientSign;
    if (rationalSign === coefficientSign) return rationalSign;
    const difference = subtract(
      square(value.rational),
      multiply(square(value.coefficient), value.radicand),
    );
    const comparison = compare(difference, ZERO);
    return rationalSign > 0 ? comparison : -comparison;
  }

  function exactNumber(value) {
    if (value.kind !== "quadratic-surd") return Number(value.n) / Number(value.d);
    return exactNumber(value.rational) + exactNumber(value.coefficient) *
      Math.sqrt(exactNumber(value.radicand));
  }

  function exactJson(value) {
    if (value.kind !== "quadratic-surd") return text(value);
    return {
      kind:value.kind,
      rational:text(value.rational),
      coefficient:text(value.coefficient),
      radicand:text(value.radicand),
      sign:exactSign(value),
      approximate:exactNumber(value),
    };
  }

  function decimalRational(value) {
    const token = String(value);
    const match = token.trim().match(
      /^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:e([+-]?\d+))?$/i,
    );
    if (!match) throw new RangeError("expected a finite decimal token");
    const sign = match[1] === "-" ? -1n : 1n;
    const whole = match[2] || "0";
    const fraction = match[3] ?? match[4] ?? "";
    const exponent = Number(match[5] || 0) - fraction.length;
    if (!Number.isSafeInteger(exponent) || Math.abs(exponent) > 4096) {
      throw new RangeError("decimal exponent is out of range");
    }
    let numerator = sign * BigInt(whole + fraction), denominator = 1n;
    if (exponent >= 0) numerator *= 10n ** BigInt(exponent);
    else denominator = 10n ** BigInt(-exponent);
    return rational(numerator, denominator);
  }

  function finiteNumber(value, label) {
    const result = Number(value);
    if (!Number.isFinite(result)) throw new RangeError(`${label} must be finite`);
    return result;
  }

  function geometry(lengths, target) {
    if (!Array.isArray(lengths) || lengths.length !== 3 ||
        !Array.isArray(target) || target.length !== 3) {
      throw new RangeError("expected three lengths and a Cartesian target");
    }
    const numericLengths = lengths.map((value, index) => finiteNumber(value, `length ${index}`));
    const point = target.map((value, index) => finiteNumber(value, `target ${index}`));
    const [a, b, c] = numericLengths;
    if (!(a > 0 && b > 0 && c >= 0)) throw new RangeError("expected a,b > 0 and c >= 0");
    const radial = Math.hypot(point[0], point[1]);
    const exactPoint = target.map(decimalRational);
    return {
      lengths:numericLengths,
      exactLengths:lengths.map(decimalRational),
      point,
      exactPoint,
      radial,
      height:point[2],
      radialSquared:add(square(exactPoint[0]), square(exactPoint[1])),
      exactHeight:exactPoint[2],
    };
  }

  function classify(lengths, target) {
    const values = geometry(lengths, target);
    const [a, b, c] = values.exactLengths;
    const radialSquared = values.radialSquared, z = values.exactHeight;
    const common = add(add(radialSquared, square(a)), square(z));
    const twiceA = multiply(rational(2n), a);
    const reachNear = margin(subtract(square(add(b, c)), common), twiceA, radialSquared);
    const reachFar = margin(subtract(common, square(subtract(b, c))), twiceA, radialSquared);
    const reach = [reachNear, reachFar];
    const reachGenerators = [
      ["reach:D_minus=b+c", reachNear],
      ["reach:D_plus=abs(b-c)", reachFar],
    ].filter(([, value]) => exactSign(value) === 0).map(([name]) => name);
    const base = {
      radial:values.radial,
      height:values.height,
      reachMarginsSquared:reach.map(exactJson),
      method:"EXACT_CARTESIAN_QUADRATIC_SURD_SIGNS",
    };
    if (reach.some(value => exactSign(value) < 0)) {
      return {...base, kind:"NONE", branch:"unreachable", fullMarginsSquared:[],
        generators:reachGenerators};
    }

    if (compare(radialSquared, square(c)) >= 0) {
      const ordinaryLink = subtract(b, c);
      const ordinaryNear = margin(
        subtract(square(ordinaryLink), common), twiceA, radialSquared,
      );
      const ordinaryFar = margin(
        subtract(common, square(add(b, c))), twiceA, radialSquared,
      );
      const ordinary = [ordinaryLink, ordinaryNear, ordinaryFar];
      const generators = [
        ["full:b=c", ordinaryLink],
        ["full:D_minus=b-c", ordinaryNear],
        ["full:D_plus=b+c", ordinaryFar],
        ["branch:r=c", subtract(radialSquared, square(c))],
      ].filter(([, value]) => exactSign(value) === 0).map(([name]) => name);
      return {...base,
        kind:ordinary.every(value => exactSign(value) >= 0) ? "FULL" : "PARTIAL",
        branch:"ordinary-r>=c",
        fullMarginsSquared:ordinary.map(exactJson),
        generators:[...new Set([...reachGenerators, ...generators])],
      };
    }

    const equality = add(subtract(subtract(square(b), square(a)), square(c)), radialSquared);
    const exceptionalRadius = margin(a, rational(-1n), radialSquared);
    const full = compare(z, ZERO) === 0 && compare(equality, ZERO) === 0 &&
      compare(radialSquared, square(a)) <= 0;
    const exceptional = [
      negate(absolute(z)),
      negate(absolute(equality)),
      exceptionalRadius,
    ];
    const generators = [
      ["exceptional:z=0", compare(z, ZERO) === 0],
      ["exceptional:b2=a2+c2-r2", compare(equality, ZERO) === 0],
      ["exceptional:r=a", compare(radialSquared, square(a)) === 0],
    ].filter(([, condition]) => condition).map(([name]) => name);
    return {...base, kind:full ? "FULL" : "PARTIAL", branch:"exceptional-r<c",
      fullMarginsSquared:exceptional.map(exactJson),
      generators:[...new Set([...reachGenerators, ...generators])],
    };
  }

  function quadraticRoots(linear, constant) {
    const discriminant = linear * linear - 4 * constant;
    if (discriminant < 0) return [];
    const root = Math.sqrt(discriminant);
    if (root === 0) return [-linear / 2];
    const q = -0.5 * (linear + Math.sign(linear || 1) * root);
    if (q === 0) return [(-linear + root) / 2, (-linear - root) / 2];
    return [q, constant / q];
  }

  function rayAtlas(lengths, inclination) {
    const originGeometry = geometry(lengths, [0, 0, 0]);
    const checked = originGeometry.lengths;
    const exactLengths = originGeometry.exactLengths;
    const [a, b, c] = checked;
    const angle = finiteNumber(inclination, "inclination");
    if (angle < -Math.PI / 2 || angle > Math.PI / 2) {
      throw new RangeError("inclination must lie in [-pi/2, pi/2]");
    }
    const axial = angle === -Math.PI / 2 || angle === Math.PI / 2;
    const cosine = axial ? 0 : Math.cos(angle);
    const sine = axial ? Math.sign(angle) : Math.sin(angle);
    const candidates = new Map([[0, new Set(["origin"])]]);
    const algebraicFull = new Map();
    function addCandidate(radius, generator) {
      if (!Number.isFinite(radius) || radius < 0) return;
      if (!candidates.has(radius)) candidates.set(radius, new Set());
      candidates.get(radius).add(generator);
    }
    function boundary(sign, distance, generator) {
      const linear = 2 * sign * a * cosine;
      const constant = a * a - distance * distance;
      for (const radius of quadraticRoots(linear, constant)) addCandidate(radius, generator);
    }

    boundary(-1, b + c, "reach:D_minus=b+c");
    boundary(1, Math.abs(b - c), "reach:D_plus=abs(b-c)");
    if (b >= c) {
      boundary(-1, b - c, "full:D_minus=b-c");
      boundary(1, b + c, "full:D_plus=b+c");
    }
    if (c > 0 && cosine > 0) addCandidate(c / cosine, "branch:r=c");
    if (sine === 0) {
      // Preserve the defining squared radius.  Reclassifying sqrt(r^2) as an
      // exact decimal loses every irrational exceptional ring.
      const [ae, be, ce] = exactLengths;
      const radicand = subtract(add(square(ae), square(ce)), square(be));
      if (compare(radicand, ZERO) >= 0 && compare(radicand, square(ce)) < 0 &&
          compare(radicand, square(ae)) <= 0) {
        const exceptional = Math.sqrt(exactNumber(radicand));
        addCandidate(exceptional, "exceptional:b2=a2+c2-r2");
        algebraicFull.set(exceptional, {
          algebraicRadiusSquared:text(radicand),
          algebraicConditions:[
            "inclination=0", "0<=r2<c2", "r2<=a2", "b2=a2+c2-r2",
          ],
        });
      }
    }

    const radii = [...candidates.keys()].sort((left, right) => left - right);
    const perimeter = a + b + c;
    const target = radius => [radius * cosine, 0, radius * sine];
    const points = new Map(radii.map(radius => [radius, classify(checked, target(radius))]));
    const pointKind = radius => algebraicFull.has(radius) ? "FULL" : points.get(radius).kind;
    const segmentKinds = [];
    const intervals = [];
    for (let index = 1; index < radii.length; index++) {
      const lower = radii[index - 1], upper = radii[index];
      const kind = upper <= lower ? points.get(lower).kind :
        classify(checked, target((lower + upper) / 2)).kind;
      segmentKinds.push(kind);
      if (upper > lower) intervals.push({
        kind,
        lowerRadius:lower,
        upperRadius:upper,
        lowerInclusive:pointKind(lower) === kind,
        upperInclusive:pointKind(upper) === kind,
        lowerNormalized:lower / (perimeter + lower),
        upperNormalized:upper / (perimeter + upper),
        dimension:1,
        revolvedDimension:axial ? 1 : 2,
        inclusion:"endpoint flags are closed-set membership",
      });
    }
    const exterior = radii.at(-1) + Math.max(1, perimeter);
    const exteriorKind = classify(checked, target(exterior)).kind;
    segmentKinds.push(exteriorKind);
    if (exteriorKind !== "NONE") throw new Error("ray event enumeration did not close reachability");

    const events = radii.map((radius, index) => {
      const decision = points.get(radius);
      const kind = pointKind(radius);
      const left = index ? segmentKinds[index - 1] : null;
      const right = segmentKinds[index] ?? null;
      return {
        radius,
        normalizedRadius:radius / (perimeter + radius),
        kind,
        generators:[...new Set([...candidates.get(radius), ...decision.generators])].sort(),
        isolated:kind !== left && kind !== right,
        inclusion:"closed",
        dimension:0,
        revolvedDimension:radius > 0 && !axial ? 1 : 0,
        ...(algebraicFull.get(radius) || {
          algebraicRadiusSquared:null,
          algebraicConditions:[],
        }),
      };
    });
    return {
      family:"B",
      architecture:"RUU",
      sourceAxes:["z", "z", "y", "z", "y"],
      lengths:checked,
      inclination:angle,
      origin:0,
      azimuthConvention:"target ray is +x before revolution about +z",
      intervals,
      events,
      fullIntervals:intervals.filter(interval => interval.kind === "FULL"),
      fullPoints:events.filter(event => event.kind === "FULL" && event.isolated),
      method:"ANALYTICAL_QUADRATIC_EVENTS_WITH_EXACT_CARTESIAN_SURD_PREDICATE",
      tolerance:null,
      displayResolution:null,
      rootCoordinateAuthority:(
        "Exceptional rings retain an exact rational squared radius and branch conditions; " +
        "other quadratic formulas use binary64 coordinates rechecked by the exact point " +
        "predicate, so unresolved multiple/coincident ordering is not certified."
      ),
      claimBoundary:(
        "Set decisions are complete only on this one-dimensional polynomial partition " +
        "when its event ordering is resolved; no sampled or revolved global certificate is made."
      ),
    };
  }

  const api = Object.freeze({classify, rayAtlas});
  globalThis.PointingFamiliesBAtlasExact = api;
  if (typeof module !== "undefined") module.exports = api;
})();
