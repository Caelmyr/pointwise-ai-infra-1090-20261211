"""Installed panel observations in physical coordinates."""

from collections import Counter

from ..film.codec import stride
from ..wire import Invalid


def decode_rows(payload, width, height):
    """Unpack rows honouring the per-row byte stride and row-tail padding.

    Each row starts on a fresh ``ceil(width / 4)``-byte boundary, exactly as
    ``film.codec.pack`` wrote it; the final partial byte keeps its high bits
    first and its unused low bits stay zero.
    """
    row_size = stride(width)
    if len(payload) != row_size * height:
        raise Invalid('payload byte count does not match panel shape')
    rows = []
    for row in range(height):
        start = row * row_size
        codes = []
        for column in range(width):
            byte, slot = divmod(column, 4)
            codes.append((payload[start + byte] >> (6 - slot * 2)) & 3)
        rows.append(codes)
    return rows


def quantized_counts(rows):
    counts = Counter(code for row in rows for code in row)
    return [{'code': code, 'pixels': counts[code]} for code in range(4)]


def inspect_groups(panel, points):
    return [panel['rows'][row][column] for row, column in points]


def changes(left, right):
    if (left['width'], left['height']) != (right['width'], right['height']):
        raise Invalid('panel comparison requires equal shapes')
    return [{'point': [row, column], 'left': left_code, 'right': right_code}
            for row, (left_line, right_line) in enumerate(zip(left['rows'], right['rows'], strict=True))
            for column, (left_code, right_code) in enumerate(zip(left_line, right_line, strict=True))
            if left_code != right_code]


def transitions(line):
    return [index for index in range(1, len(line)) if line[index] != line[index - 1]]


def bounding_boxes(panel):
    boxes = {}
    for row, line in enumerate(panel['rows']):
        for column, code in enumerate(line):
            if code not in boxes:
                boxes[code] = [row, column, row, column]
            else:
                bounds = boxes[code]
                bounds[1] = min(bounds[1], column)
                bounds[2] = row
                bounds[3] = max(bounds[3], column)
    return [{'code': code, 'first': bounds[:2], 'last': bounds[2:]} for code, bounds in sorted(boxes.items())]


def scan_lines(panel, first, last):
    result = []
    for row in range(first, last):
        line = panel['rows'][row]
        result.append({'row': row, 'codes': line, 'transitions': transitions(line),
                       'codes_present': sorted(set(line))})
    return result


def adjacent_codes(panel, axis):
    joins = Counter()
    rows = panel['rows']
    if axis == 'horizontal':
        for line in rows:
            joins.update(zip(line, line[1:]))
    else:
        for top, bottom in zip(rows, rows[1:]):
            joins.update(zip(top, bottom, strict=True))
    return [{'before': a, 'after': b, 'count': count} for (a, b), count in sorted(joins.items())]


def examine_points(panel, points):
    observations = []
    for row, column in points:
        neighbors = []
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            near_row, near_column = row + dy, column + dx
            if 0 <= near_row < panel['height'] and 0 <= near_column < panel['width']:
                neighbors.append({'point': [near_row, near_column], 'code': panel['rows'][near_row][near_column]})
        observations.append({'point': [row, column], 'code': panel['rows'][row][column], 'neighbors': neighbors})
    return observations


def vertical_tracks(panel, column):
    spans = []
    for row, line in enumerate(panel['rows']):
        code = line[column]
        if not spans or spans[-1]['code'] != code:
            spans.append({'first': row, 'last': row, 'code': code})
        else:
            spans[-1]['last'] = row
    return spans


def boundary_codes(panel):
    rows = panel['rows']
    entries = {'top': rows[0], 'bottom': rows[-1],
               'left': [line[0] for line in rows], 'right': [line[-1] for line in rows]}
    return {edge: {'codes': codes, 'transitions': transitions(codes)} for edge, codes in entries.items()}
