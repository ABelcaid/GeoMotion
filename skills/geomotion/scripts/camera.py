import math

import numpy as np
from scipy.interpolate import PchipInterpolator


def ramp(x, a, b):
    u = min(1, max(0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def xyz(lon, lat):
    a, b = np.radians([lon, lat])
    return np.array([math.sin(a) * math.cos(b), math.cos(a) * math.cos(b), math.sin(b)])


class Track:
    def __init__(self, keys):
        arr = np.array(keys, float)
        arr[:, 1] = np.unwrap(arr[:, 1], period=360)
        arr[:, 3] = np.log(arr[:, 3])
        self.track = PchipInterpolator(arr[:, 0], arr[:, 1:], axis=0)

    def __call__(self, t):
        lon, lat, d, head, tilt = self.track(t)
        return Camera(t, lon, lat, math.exp(d), head, tilt)


class Camera:
    def __init__(self, t, lon, lat, dist, head, tilt):
        self.t = t
        self.dist = dist
        self.focal = 1.6
        self.center = xyz(lon, lat)
        east = xyz(lon + 90, 0)
        north = xyz(lon, lat + 90)
        a, b = np.radians([head, tilt])
        forward = north * np.cos(a) + east * np.sin(a)
        self.side = east * np.cos(a) - north * np.sin(a)
        self.up = self.center * np.sin(b) + forward * np.cos(b)
        self.fw = forward * np.sin(b) - self.center * np.cos(b)
        self.eye = self.center * 6371 - self.fw * dist

    def project(self, point):
        n = xyz(*point)
        v = n * 6371 - self.eye
        depth = np.dot(self.fw, v)
        if depth <= 0 or np.dot(v, n) > 0:
            return None
        w = 960 * self.focal / depth
        return np.array([540 + w * np.dot(self.side, v), 960 - w * np.dot(self.up, v)])
