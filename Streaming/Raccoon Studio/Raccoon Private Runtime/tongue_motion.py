"""Estimate visible tongue extension and direction from a private mouth crop."""
import cv2
import numpy as np


# Coordinates use mouth width as the unit and point down from the corners.
_X, _Y = np.meshgrid(np.linspace(-.48, .48, 73, dtype=np.float32),
                     np.linspace(-.16, .67, 64, dtype=np.float32))
_CORE = abs(_X) <= .29
_SKIN = (abs(_X) >= .33) & (abs(_X) <= .46)
_KERNEL = np.ones((3, 3), dtype=np.uint8)
_EXTEND_SCORE = .56


def ramp(value, low, high):
    t = max(0., min(1., (value-low)/(high-low)))
    return t*t*(3-2*t)


def tongue_sample(rgb, points, jaw):
    height, width = rgb.shape[:2]

    def pixel(index):
        vertex = points[index]
        return np.array((vertex.x * width, vertex.y * height), dtype=np.float32)

    left, right = pixel(61), pixel(291)
    if left[0] > right[0]:
        left, right = right, left
    axis = right-left
    span = float(np.linalg.norm(axis))
    if span < 19 or not np.isfinite(span):
        return 0., 0.
    down = np.array((-axis[1], axis[0]), dtype=np.float32)
    center = (left+right)*.5

    def ordinate(index):
        return float((pixel(index)-center) @ down / (span*span))

    gap = ordinate(14)-ordinate(13)
    if gap < .061 and jaw < .115:
        return 0., 0.
    # The center landmark can follow the tip. The outer lip sides anchor the rim.
    side_rim = .5*(ordinate(181)+ordinate(405))
    rim = min(ordinate(17), side_rim+.064)
    border = rim+.019
    if not -.03 <= border <= .45:
        return 0., 0.

    map_x = center[0] + _X*axis[0] + _Y*down[0]
    map_y = center[1] + _X*axis[1] + _Y*down[1]
    if map_x.min()<0 or map_y.min()<0 or map_x.max()>=width-1 or map_y.max()>=height-1:
        return 0., 0.
    samples = cv2.remap(rgb, map_x, map_y, cv2.INTER_LINEAR).astype(np.float32)
    red, green, blue = samples.transpose(2, 0, 1)
    total = np.maximum(65., red+green+blue)
    pink = (red+.65*blue-1.65*green)/total
    skin = _SKIN & (_Y>=border+.022) & (_Y<=border+.215)
    skin_color = float(np.median(pink[skin]))
    min_light = max(42.,float(np.median(green[skin]))*.43)

    # Start at the lower lip. A broad, connected pink patch must extend past it.
    mask = (_CORE & (_Y>border-.035) & (_Y<border+.255)
            & (pink>max(.047,skin_color+.019)) & (red-green>11) & (green>min_light))
    mask = cv2.morphologyEx(mask.astype(np.uint8),cv2.MORPH_OPEN,_KERNEL)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask,connectivity=8)
    best = 0.
    best_outside = None
    for label in range(1,count):
        if stats[label,cv2.CC_STAT_AREA]<22:
            continue
        component = labels == label
        if not np.any(component & (abs(_X)<.16) & (_Y<=border+.035)):
            continue
        outside = component & (_Y>=border+.029)
        if not outside.any():
            continue
        area = float(np.count_nonzero(outside))*float(_X[0,1]-_X[0,0])*float(_Y[1,0]-_Y[0,0])
        reach = float(np.max(_Y[outside]))-border
        breadth = float(np.ptp(_X[outside]))
        centered = abs(float(np.median(_X[outside])))
        if centered > .16:
            continue
        score = min(ramp(area,.0055,.020),ramp(reach,.085,.151),ramp(breadth,.083,.19))
        if score > best:
            best, best_outside = score, outside
    if best < _EXTEND_SCORE:
        return best, 0.

    # Use the deeper pixels with stronger tongue color. Lip and skin can join the patch.
    distal = best_outside & (_Y >= np.quantile(_Y[best_outside], .75))
    color_floor = np.quantile(pink[distal], .90) - .035
    tip = distal & (pink >= color_floor)
    offset = float(np.median(_X[tip]))
    side = ramp(abs(offset), .022, .14)
    return best, -side if offset < 0 else side


class TongueMotion:
    """Debounce brief lip motion and retract the pose on a lost face."""
    def __init__(self):
        self.hits = self.misses = 0
        self.extended = False

    def update(self, score):
        if score is None:
            self.hits = self.misses = 0
            self.extended = False
        elif self.extended:
            self.misses = self.misses+1 if score < .28 else 0
            if self.misses >= 2:
                self.hits = self.misses = 0
                self.extended = False
        else:
            self.hits = self.hits+1 if score >= _EXTEND_SCORE else 0
            if self.hits >= 2:
                self.extended = True
        return float(self.extended)


