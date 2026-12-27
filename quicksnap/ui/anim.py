# -*- coding: utf-8 -*-
"""非线性缓动与弹簧物理工具，用于让界面动效更自然。"""
import math


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def out_quint(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 5


def in_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2.0


def out_back(t, s=1.6):
    t = clamp(t, 0.0, 1.0)
    t -= 1.0
    return 1.0 + t * t * ((s + 1.0) * t + s)


def out_elastic(t):
    t = clamp(t, 0.0, 1.0)
    if t <= 0.0 or t >= 1.0:
        return t
    return 1.0 - math.pow(2, -9 * t) * math.cos(t * 22.0)


class Spring:
    """一维阻尼谐振子（半隐式欧拉 + 子步积分），保证稳定且带回弹。"""

    def __init__(self, value=0.0, stiffness=170.0, damping=20.0, mass=1.0):
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0
        self.k = float(stiffness)
        self.c = float(damping)
        self.m = float(mass)

    def snap(self, value):
        self.value = self.target = float(value)
        self.velocity = 0.0

    def set_target(self, target):
        self.target = float(target)

    def step(self, dt):
        dt = clamp(dt, 0.0, 0.05)
        if dt <= 0.0:
            return self.value
        h = 1.0 / 240.0
        n = max(1, int(math.ceil(dt / h)))
        h = dt / n
        for _ in range(n):
            a = (self.k * (self.target - self.value) - self.c * self.velocity) / self.m
            self.velocity += a * h
            self.value += self.velocity * h
        return self.value

    def settled(self, eps=0.0015, veps=0.012):
        return abs(self.target - self.value) < eps and abs(self.velocity) < veps
