// Rows follow the same painted features in each view. Coordinates use the
// 1336 x 1536 art canvas, facing right. Each row runs from the nape to the nose.
// Ordered columns keep the far eye and cheek from crossing as they disappear.
const frontHead = [
  [80, 409, 488, 562, 634, 700, 765, 834, 915],
  [300, 409, 478, 558, 618, 674, 738, 808, 918],
  [395, 411, 502, 555, 642, 680, 735, 784, 910],
  [426, 411, 504, 552, 648, 682, 734, 780, 906],
  [502, 451, 526, 573, 625, 668, 721, 781, 884],
  [565, 500, 542, 593, 614, 671, 729, 769, 873],
  [642, 505, 563, 610, 641, 671, 710, 749, 898],
  [716, 500, 556, 599, 634, 668, 708, 762, 927],
];
const cappedHead = [
  [80, 417, 503, 583, 650, 713, 772, 833, 920],
  [300, 425, 501, 599, 670, 735, 779, 829, 915],
  [395, 435, 516, 619, 717, 754, 799, 837, 911],
  [426, 437, 525, 619, 725, 753, 797, 832, 902],
  [502, 469, 541, 619, 686, 748, 786, 824, 884],
  [565, 501, 571, 648, 683, 743, 797, 827, 878],
  [642, 503, 587, 650, 688, 730, 761, 792, 889],
  [716, 500, 556, 599, 634, 668, 708, 762, 899],
];
const quarterHead = [
  [83, 392, 483, 570, 649, 722, 784, 835, 940],
  [298, 409, 502, 601, 673, 749, 803, 849, 932],
  [391, 425, 551, 708, 794, 826, 849, 860, 919],
  [410, 425, 556, 705, 798, 831, 848, 860, 902],
  [495, 464, 563, 673, 764, 852, 856, 860, 866],
  [533, 453, 559, 706, 762, 803, 844, 851, 855],
  [614, 418, 531, 667, 751, 792, 811, 825, 835],
  [700, 402, 512, 583, 630, 668, 710, 755, 811],
];
const sideHead = [
  [83, 410, 485, 564, 643, 718, 780, 829, 922],
  [295, 407, 494, 604, 687, 772, 819, 846, 911],
  [377, 433, 591, 794, 850, 860, 866, 871, 883],
  [399, 437, 614, 800, 854, 862, 868, 871, 875],
  [478, 475, 625, 736, 826, 906, 909, 911, 914],
  [516, 475, 617, 751, 829, 855, 881, 883, 885],
  [594, 451, 585, 729, 823, 851, 863, 870, 875],
  [705, 419, 505, 582, 630, 668, 705, 742, 782],
];

const frontBody = [
  [530, 535, 558, 610, 668, 720, 780, 810],
  [620, 442, 523, 589, 668, 744, 819, 901],
  [740, 231, 435, 565, 668, 773, 887, 1092],
  [888, 164, 366, 534, 672, 806, 967, 1175],
  [1120, 125, 333, 531, 668, 816, 974, 1210],
  [1500, 111, 315, 525, 668, 823, 981, 1215],
];
const quarterBody = [
  [530, 491, 539, 605, 668, 717, 755, 797],
  [620, 408, 503, 575, 668, 765, 812, 854],
  [731, 297, 468, 650, 761, 832, 894, 1027],
  [866, 229, 431, 657, 805, 869, 952, 1088],
  [1120, 197, 403, 656, 804, 867, 955, 1104],
  [1478, 180, 382, 644, 789, 858, 950, 1115],
];
const sideBody = [
  [532, 503, 549, 608, 668, 717, 754, 795],
  [620, 469, 526, 590, 668, 755, 804, 838],
  [710, 428, 495, 650, 763, 814, 850, 888],
  [833, 411, 503, 693, 821, 846, 885, 925],
  [1120, 401, 509, 705, 831, 852, 894, 939],
  [1478, 402, 511, 706, 822, 850, 899, 944],
];

function segment(value, count, at) {
  let i = 0;
  while (i < count - 2 && value > at(i + 1)) i++;
  return i;
}

function mapped(source, dest, x, y) {
  const row = segment(y, source.length, i => source[i][0]);
  const a = source[row], b = source[row + 1], c = dest[row], d = dest[row + 1];
  const v = Math.max(0, Math.min(1, (y - a[0]) / (b[0] - a[0])));
  const mix = (p, q, amount) => p + (q - p) * amount;
  const sourceX = i => mix(a[i + 1], b[i + 1], v);
  const col = segment(x, a.length - 1, sourceX);
  const left = sourceX(col), right = sourceX(col + 1);
  const u = Math.max(0, Math.min(1, (x - left) / (right - left)));
  const leftShift = mix(c[col + 1], d[col + 1], v) - left;
  const rightShift = mix(c[col + 2], d[col + 2], v) - right;
  return [x + mix(leftShift, rightShift, u), y + mix(c[0] - a[0], d[0] - b[0], v)];
}

function viewGrid(head, angle) {
  if (!angle) return head ? cappedHead : frontBody;
  return Math.abs(angle) === 45 ? (head ? quarterHead : quarterBody) : (head ? sideHead : sideBody);
}

function localWeight(x, y, centerX, centerY, radiusX, radiusY) {
  const dx = (x - centerX) / radiusX, dy = (y - centerY) / radiusY;
  return Math.exp(-(dx ** 4 + dy ** 4));
}

// The pocket is on the same side of the jacket in every painting. Its
// position is therefore not symmetric when the head turns the other way.
const pockets = {
  "-45": [705, 1058], "-90": [566, 1018],
  "45": [986, 1058], "90": [927, 951],
};

// Calculate once per mesh vertex. The animation loop only scales the offsets.
export function turnOffset(head, from, to, x, y) {
  const sign = Math.sign(from || to);
  const canonicalX = 668 + sign * (x - 668);
  const source = viewGrid(head, from), dest = viewGrid(head, to);
  // Front ArtMesh vertices arrive in their neutral pose. The SDK supplies
  // their initial front turn before this additional registration is applied.
  const [sx, sy] = !from && head ? mapped(frontHead, cappedHead, canonicalX, y) : [canonicalX, y];
  const [dx, dy] = mapped(source, dest, sx, sy);
  let offsetX = sign * (dx - sx), offsetY = dy - sy;
  if (!head && pockets[from] && pockets[to]) {
    const [px, py] = pockets[from], [tx, ty] = pockets[to];
    const [mx, my] = mapped(source, dest, 668 + sign * (px - 668), py);
    const weight = localWeight(x, y, px, py, 200, 160);
    offsetX += weight * (tx - px - sign * (mx - (668 + sign * (px - 668))));
    offsetY += weight * (ty - py - (my - py));
  }
  return [offsetX, offsetY];
}
