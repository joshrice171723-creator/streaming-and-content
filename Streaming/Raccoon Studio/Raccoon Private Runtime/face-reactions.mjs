const fields = [
  "browDownLeft","browDownRight","eyeSquintLeft","eyeSquintRight",
  "mouthSmileLeft","mouthSmileRight","noseSneerLeft","noseSneerRight",
  "mouthUpperUpLeft","mouthUpperUpRight","mouthPressLeft","mouthPressRight",
];

function smooth(value, start, end) {
  const t = Math.min(1, Math.max(0, (value-start)/(end-start)));
  return t*t*(3-2*t);
}

export function makeFaceReactions() {
  let rest, filtered, latest = 0, active = "neutral", pending = null, since = 0;
  let amount = 0, side = 0;
  const buffer = [];

  function read(now) {
    const age = now-latest;
    if (!rest || age > 340) return {label:"neutral",amount:0,side:0,ready:!!rest};
    return {label:active,amount:amount*(1-smooth(age,175,340)),side,ready:true};
  }

  function ingest(scores, now) {
    if (!Array.isArray(scores) || scores.length !== fields.length ||
        !scores.every(score => Number.isFinite(score) && score >= 0 && score <= 1) || now < latest) return;
    const gap = now-latest;
    latest = now;
    if (!rest) {
      buffer.push(scores);
      if (buffer.length >= 12) {
        rest = fields.map((_, i)=>buffer.map(row=>row[i]).sort((a,b)=>a-b)[5]);
        buffer.length = 0;
      }
      return;
    }
    if (!filtered || gap > 350) {
      active = "neutral";
      pending = null;
      amount = 0;
      filtered = scores.slice();
    } else {
      const t = 1-Math.exp(-Math.max(10,gap)/72);
      filtered = filtered.map((v,i)=>v + (scores[i]-v)*t);
    }
    const [bL,bR,eL,eR,mL,mR,nL,nR,uL,uR,pL,pR] = filtered.map((score,i)=>Math.max(0,score-rest[i]));
    const brow = smooth(.65*Math.max(bL,bR)+.35*Math.min(bL,bR),.12,.47);
    const eyes = smooth((eL+eR)/2,.09,.41);
    const smile = smooth(Math.max(mL,mR),.20,.58);
    const crooked = smooth(Math.abs(mL-mR),.10,.32);
    const nose = smooth(Math.max(nL,nR),.065,.27);
    const upper = smooth(Math.max(uL,uR),.165,.47);
    const lipPress = smooth(Math.max(pL,pR),.10,.48);
    const confidence = {
      angry: brow*(.72+.19*eyes+.09*lipPress)*(1-.70*smile),
      evil: smile*Math.max(.90*brow,crooked*(.38+.62*eyes)),
      snarl: Math.max(nose*(.62+.38*upper),upper*brow*(1-.88*smile))
    };
    const on = .48, keep = .29;
    const next = ["snarl","evil","angry"].find(label => confidence[label] >= on)
      ?? (confidence[active] >= keep ? active : "neutral");
    if (next === active) {
      pending = null;
    } else if (next !== pending) {
      pending = next;
      since = now;
    } else if (now - since >= (next === "neutral" ? 110 : 105)) {
      active = next;
      pending = null;
    }
    amount = active === "neutral" ? 0 : .58+.42*smooth(confidence[active],keep,.88);
    side = active === "snarl" ? nL+uL-nR-uR : mL-mR;
  }

  return {ingest,read};
}
