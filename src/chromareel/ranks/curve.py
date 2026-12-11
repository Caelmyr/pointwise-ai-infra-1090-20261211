"""Exact empirical curves over capture histograms."""

from bisect import bisect_left
from collections import Counter
from fractions import Fraction
from itertools import accumulate

from ..exposure import qualifies


class Histogram:
    def __init__(self, weights):
        self.weights = dict(weights)
        self.values = sorted(self.weights)
        self.prefix = list(accumulate((self.weights[value] for value in self.values), initial=0))
        self.area = self.prefix[-1]

    @classmethod
    def from_tile(cls, tile):
        counts = Counter()
        for sample in tile['samples']:
            if qualifies(sample):
                intensity, area, _valid = sample
                counts[intensity] += area
        return cls(counts)

    def until(self, intensity):
        return self.prefix[bisect_left(self.values, intensity)]

    def mass(self, intensity):
        return self.weights.get(intensity, 0)

    def midpoint(self, intensity):
        if self.area == 0:
            return None
        return Fraction(2 * self.until(intensity) + self.mass(intensity), 2 * self.area)

    def interval(self, first, last):
        return self.until(last + 1) - self.until(first)


def combined(histograms):
    counts = Counter()
    for histogram in histograms:
        counts.update(histogram.weights)
    return Histogram(counts)


def profile(tiles, intensities):
    histograms = [Histogram.from_tile(tile) for tile in tiles]
    active = [histogram for histogram in histograms if histogram.area]
    pooled = combined(active)
    if not active:
        return [(value, 0, None) for value in sorted(set(intensities))]
    return [(value, pooled.mass(value),
             sum(histogram.midpoint(value) for histogram in active) / len(active))
            for value in sorted(set(intensities))]


def tile_band(tiles, first, last):
    entries = []
    for tile in tiles:
        histogram = Histogram.from_tile(tile)
        area = histogram.interval(first, last)
        entries.append({'tile': tile['tile'], 'area': area, 'total': histogram.area,
                        'portion': str(Fraction(area, histogram.area)) if histogram.area else None})
    return entries


def support(tiles):
    return combined(Histogram.from_tile(tile) for tile in tiles).values


def compare_rows(left, right):
    result = []
    for (value, left_area, left_rank), (_value, right_area, right_rank) in zip(left, right, strict=True):
        delta = None if left_rank is None or right_rank is None else right_rank - left_rank
        result.append({'intensity': value, 'area_delta': right_area - left_area,
                       'rank_delta': None if delta is None else str(delta)})
    return result


def summarize_tiles(tiles):
    by_tile = []
    for tile in tiles:
        histogram = Histogram.from_tile(tile)
        by_tile.append({'tile': tile['tile'], 'effective_area': histogram.area,
                        'support_size': len(histogram.values),
                        'bounds': [histogram.values[0], histogram.values[-1]] if histogram.values else None})
    return by_tile


def mass_bands(tiles, boundaries):
    histogram = combined(Histogram.from_tile(tile) for tile in tiles)
    starts = [histogram.until(value) for value in boundaries]
    slots = [{'from': left, 'to_exclusive': right, 'area': end - start}
             for left, right, start, end in zip(boundaries[:-1], boundaries[1:], starts[:-1], starts[1:], strict=True)]
    return {'before': starts[0], 'bands': slots, 'after': histogram.area - starts[-1], 'total': histogram.area}


def share_profile(tiles, requested):
    histograms = [(tile['tile'], Histogram.from_tile(tile)) for tile in tiles]
    total = sum(histogram.area for _name, histogram in histograms)
    requested_hist = {value: sum(histogram.mass(value) for _name, histogram in histograms) for value in requested}
    rows = []
    for name, histogram in histograms:
        shares = []
        for value in requested:
            area = histogram.mass(value)
            denominator = requested_hist[value]
            shares.append({'intensity': value, 'area': area,
                           'share': str(Fraction(area, denominator)) if denominator else None})
        rows.append({'tile': name, 'area': histogram.area, 'overall_share': str(Fraction(histogram.area, total))
                     if total else None, 'observations': shares})
    return rows
