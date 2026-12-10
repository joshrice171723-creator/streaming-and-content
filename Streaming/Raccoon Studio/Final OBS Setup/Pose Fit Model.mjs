const jaw = "ParamMouthOpenY";
const browL = "ParamBrowLY";
const browR = "ParamBrowRY";
const angleL = "ParamBrowLAngle";
const angleR = "ParamBrowRAngle";
const smileL = "ParamMouthSmileL";
const smileR = "ParamMouthSmileR";
const tongue = "tongueConfidence";

const definitions = {
  Shock: {
    required: [jaw, browL, browR, smileL, smileR],
    cues: [["opening", "Jaw opening", .08], ["lift", "Brow lift", .055]],
    smile: true,
  },
  Glare: {
    required: [jaw, browL, browR, smileL, smileR],
    optional: [angleL, angleR],
    cues: [["furrow", "Brow furrow", .075]],
    quietJaw: .42,
    smile: true,
  },
  Smirk: {
    required: [jaw, browL, browR, smileL, smileR],
    cues: [["asymmetry", "One-sided movement", .055], ["corner", "Lifted mouth corner", .035]],
    quietJaw: .30,
  },
  Tongue: {
    required: [tongue],
    cues: [["extension", "Tongue visibility", .17]],
  },
};

const finite = Number.isFinite;
const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const rounded = value => Math.round(value * 1000) / 1000;
const smileMean = sample => (sample[smileL] + sample[smileR]) * .5;

function ramp(value, start, full) {
  const t = clamp((value - start) / (full - start));
  return t * t * (3 - 2 * t);
}

function definitionFor(pose) {
  return Object.hasOwn(definitions, pose) ? definitions[pose] : null;
}

function quantile(values, p) {
  const ordered = values.slice().sort((a, b) => a - b);
  const index = (ordered.length - 1) * p;
  const lower = Math.floor(index);
  return ordered[lower] + (ordered[Math.ceil(index)] - ordered[lower]) * (index - lower);
}

function tracked(sample, def) {
  return sample && def.required.every(name => finite(sample[name]))
    && (sample.ParamAngleX == null || finite(sample.ParamAngleX));
}

/** A centered sample contains the channels this pose needs. */
export function fitSampleReady(pose, sample) {
  const def = definitionFor(pose);
  return !!def && !!tracked(sample, def) && Math.abs(sample.ParamAngleX ?? 0) <= 29;
}

function cuesFor(pose, sample, baseline) {
  const shift = key => finite(baseline[key]) && finite(sample[key])
    ? clamp(sample[key], -1, 1) - baseline[key] : 0;

  switch (pose) {
    case "Shock": {
      const left = shift(browL), right = shift(browR);
      // A strong lift on one side can still read as surprise.
      return {
        opening: clamp(sample[jaw]) - baseline[jaw],
        lift: .6 * Math.min(left, right) + .4 * Math.max(left, right),
      };
    }
    case "Glare": {
      const left = -shift(browL), right = -shift(browR);
      const leftFurrow = left + .3 * Math.max(0, -shift(angleL));
      const rightFurrow = right + .3 * Math.max(0, -shift(angleR));
      return { furrow: Math.max(leftFurrow, rightFurrow, 0) };
    }
    case "Smirk": {
      const left = shift(smileL), right = shift(smileR);
      const corner = Math.max(left, right, 0);
      const lips = Math.abs(left - right);
      const brows = Math.abs(shift(browL) - shift(browR));
      return {
        asymmetry: Math.max(lips, .78 * brows * ramp(corner, .012, .17)),
        corner,
      };
    }
    case "Tongue":
      return { extension: clamp(sample[tongue]) };
    default:
      return {};
  }
}

function fitCues(def, rest, held) {
  return def.cues.map(([id, label, contrast]) => {
    const neutral = quantile(rest.map(sample => sample[id]), .5);
    const restHigh = quantile(rest.map(sample => sample[id]), .9);
    const heldLevel = quantile(held.map(sample => sample[id]), .72);
    const difference = heldLevel - restHigh;
    if (difference < contrast) {
      if (id === "extension") {
        const report = "Neutral upper reading " + Math.round(restHigh * 100) + "%. Active reading " + Math.round(heldLevel * 100) + "%.";
        throw new Error(report + " Stick your tongue out past your lower lip. Start active pose and hold it, then stop.");
      }
      throw new Error(label + " needs a clearer change. Hold the pose for another take.");
    }
    return {
      id, label,
      neutral: rounded(neutral),
      restHigh: rounded(restHigh),
      held: rounded(heldLevel),
      start: rounded(Math.max(restHigh + .21 * difference, neutral + .24 * (heldLevel - neutral))),
      full: rounded(restHigh + .82 * difference),
    };
  });
}

/** Fit activation thresholds from a neutral interval and a held expression. */
export function fitPose(pose, neutralSamples, heldSamples) {
  const def = definitionFor(pose);
  if (!def) throw new Error("Choose a supported pose.");
  const nearCamera = sample => fitSampleReady(pose, sample);
  const neutral = neutralSamples.filter(nearCamera);
  const held = heldSamples.filter(nearCamera);
  if (neutral.length < 6 || held.length < 8) {
    throw new Error(pose === "Tongue" && heldSamples.some(sample => !finite(sample?.[tongue]))
      ? "Wait for Tongue Out tracking, then try another take."
      : "Hold still for neutral, then hold the pose for at least one second.");
  }

  const baseline = {};
  for (const key of [...def.required, ...(def.optional ?? [])]) {
    const values = neutral.map(sample => sample[key]).filter(finite);
    if (values.length >= 6) {
      const low = key === jaw || key === tongue ? 0 : -1;
      baseline[key] = rounded(quantile(values.map(value => clamp(value, low, 1)), .5));
    }
  }
  const eligible = def.quietJaw == null ? held : held.filter(sample => sample[jaw] <= def.quietJaw);
  if (eligible.length < 8) {
    throw new Error("Keep your jaw relaxed and hold the pose for at least one second.");
  }
  const restFeatures = neutral.map(sample => cuesFor(pose, sample, baseline));
  const heldFeatures = eligible.map(sample => cuesFor(pose, sample, baseline));
  const cues = fitCues(def, restFeatures, heldFeatures);

  const guards = {};
  if (def.quietJaw != null) {
    const opening = quantile(eligible.map(sample => clamp(sample[jaw])), .76);
    guards.jaw = rounded(Math.max(.10, opening + .065));
  }
  if (def.smile) {
    const smiling = quantile(eligible.map(smileMean), .76);
    const neutralSmile = smileMean(baseline);
    guards.smile = rounded(Math.max(.10, Math.min(.40, Math.max(neutralSmile, smiling) + .09)));
  }

  const fit = {
    version: 1, pose,
    samples: eligible.length,
    neutralSamples: neutral.length,
    fittedAt: new Date().toISOString(),
    baseline, cues, guards,
  };
  const matched = eligible.filter(sample => scorePose(pose, fit, sample) >= .62).length;
  if (matched < Math.max(4, Math.ceil(held.length * .23))) {
    throw new Error("Hold the cues together for a steadier take.");
  }
  fit.matchedSamples = matched;
  fit.summary = cues.map(({ label, start, full }) =>
    label + " starts at " + Math.round(start * 100) + "% and reaches full at " + Math.round(full * 100) + "%"
  ).join(". ") + ".";
  return fit;
}

/** Return a fitted pose strength. Missing and invalid data resolve to zero. */
export function scorePose(pose, fit, sample) {
  const def = definitionFor(pose);
  if (!def || fit?.version !== 1 || fit.pose !== pose || !tracked(sample, def)
      || !fit.baseline || !fit.guards || !Array.isArray(fit.cues)) return 0;
  if (!def.required.every(name => finite(fit.baseline[name]))) return 0;
  const values = cuesFor(pose, sample, fit.baseline);
  let strength = 1;
  for (const [id] of def.cues) {
    const cue = fit.cues.find(entry => entry?.id === id);
    if (!cue || !finite(cue.start) || !finite(cue.full) || cue.full <= cue.start || !finite(values[id])) return 0;
    strength = Math.min(strength, ramp(values[id], cue.start, cue.full));
  }
  if (def.quietJaw != null) {
    if (!finite(fit.guards.jaw)) return 0;
    strength *= 1 - ramp(clamp(sample[jaw]), fit.guards.jaw, fit.guards.jaw + .22);
  }
  if (def.smile) {
    if (!finite(fit.guards.smile)) return 0;
    strength *= 1 - ramp(smileMean(sample), fit.guards.smile, fit.guards.smile + .23);
  }
  return clamp(strength * (1 - ramp(Math.abs(sample.ParamAngleX ?? 0), 29, 53)));
}


/** Current values in the same units as the stored cue thresholds. */
export function currentCues(pose,fit,sample) {
  const def=definitionFor(pose);
  if (!def || !tracked(sample,def)) return [];
  const values=cuesFor(pose,sample,fit?.baseline ?? Object.fromEntries(
    [...def.required,...(def.optional??[])].map(name=>[name,0])
  ));
  return def.cues.filter(([id])=>finite(values[id]))
    .map(([id,label])=>({id,label,value:rounded(values[id])}));
}

/** Highest possible value in the fitted cue's units. */
export function cueLimit(pose,fit,id) {
  const b=fit?.baseline;
  if (!b) return 0;
  if (pose==="Tongue" && id==="extension") return 1;
  if (pose==="Shock" && id==="opening") return 1-b[jaw];
  if (pose==="Shock" && id==="lift") {
    return .6*Math.min(1-b[browL],1-b[browR])+.4*Math.max(1-b[browL],1-b[browR]);
  }
  if (pose==="Glare" && id==="furrow") {
    return Math.max(1+b[browL]+.3*(finite(b[angleL]) ? 1+b[angleL] : 0),
      1+b[browR]+.3*(finite(b[angleR]) ? 1+b[angleR] : 0));
  }
  if (pose==="Smirk" && id==="corner") return Math.max(1-b[smileL],1-b[smileR]);
  if (pose==="Smirk" && id==="asymmetry") {
    return Math.max(2+Math.abs(b[smileL]-b[smileR]),.78*(2+Math.abs(b[browL]-b[browR])));
  }
  return 0;
}
