"""Geometry of a grayscale calibration sheet and physical inspection points."""

from collections import Counter

from ..wire import Invalid, array, fields, identifier, integer

MAX_INTENSITY = 4095
MAX_WIDTH = 64
MAX_HEIGHT = 48
MAX_GROUPS = 12
MAX_POINTS = 16


def position(value, height, width, name='point'):
    row, column = array(value, name, 2, 2)
    return [integer(row, name + ' row', 0, height - 1),
            integer(column, name + ' column', 0, width - 1)]


def point_groups(value, height, width):
    result = {}
    for group in array(value, 'groups', 1, MAX_GROUPS):
        fields(group, ('group', 'points'))
        name = identifier(group['group'], 'group')
        if name in result:
            raise Invalid(f'duplicate inspection group {name}')
        points = [position(item, height, width)
                  for item in array(group['points'], 'points', 2, MAX_POINTS)]
        if len(set(map(tuple, points))) != len(points):
            raise Invalid(f'duplicate position in {name}')
        result[name] = points
    return result


def read_sheet(body):
    fields(body, ('sheet', 'anchors', 'grid', 'groups'))
    sheet = identifier(body['sheet'], 'sheet')
    black, white = array(body['anchors'], 'anchors', 2, 2)
    black = integer(black, 'black anchor', 0, MAX_INTENSITY - 1)
    white = integer(white, 'white anchor', black + 1, MAX_INTENSITY)
    rows = array(body['grid'], 'grid', 1, MAX_HEIGHT)
    width = len(array(rows[0], 'row', 1, MAX_WIDTH))
    height = len(rows)
    raster = []
    for row in rows:
        raster.append([integer(value, 'intensity', black, white)
                       for value in array(row, 'row', width, width)])
    values = {pixel for row in raster for pixel in row}
    values.update((black, white))
    if len(values) > 32:
        raise Invalid('sheet supports at most 32 calibration intensities including its anchors')
    return {'sheet': sheet, 'anchors': [black, white], 'width': width, 'height': height,
            'grid': raster, 'groups': point_groups(body['groups'], height, width),
            'intensities': sorted(values)}


def group_values(sheet, name):
    if name not in sheet['groups']:
        raise Invalid(f'unknown inspection group {name}')
    return [sheet['grid'][row][column] for row, column in sheet['groups'][name]]


def crop(grid, row, column, height, width):
    return [line[column:column + width] for line in grid[row:row + height]]


def window_args(value, height, width):
    fields(value, ('row', 'column', 'height', 'width'))
    row, column = position([value['row'], value['column']], height, width, 'origin')
    return row, column, integer(value['height'], 'window height', 1, MAX_HEIGHT), integer(
        value['width'], 'window width', 1, MAX_WIDTH)


def group_catalog(sheet):
    output = []
    for name, points in sorted(sheet['groups'].items()):
        values = group_values(sheet, name)
        output.append({'group': name, 'points': points, 'intensities': values,
                       'different_intensities': len(set(values)), 'size': len(points)})
    return output


def intensity_counts(grid):
    counts = Counter(pixel for row in grid for pixel in row)
    return [{'intensity': value, 'pixels': counts[value]} for value in sorted(counts)]


def coverage(sheet):
    groups_at = {}
    for name, points in sorted(sheet['groups'].items()):
        for point in points:
            groups_at.setdefault(tuple(point), []).append(name)
    shared = [{'point': list(point), 'groups': members}
              for point, members in sorted(groups_at.items()) if len(members) > 1]
    return {'marked': len(groups_at), 'unmarked': sheet['width'] * sheet['height'] - len(groups_at),
            'shared': shared}


def footprint(sheet, name):
    samples = group_values(sheet, name)
    points = sheet['groups'][name]
    rows = [point[0] for point in points]
    columns = [point[1] for point in points]
    by_intensity = {}
    for point, intensity in zip(points, samples, strict=True):
        by_intensity.setdefault(intensity, []).append(point)
    return {'origin': [min(rows), min(columns)], 'end': [max(rows), max(columns)],
            'box_pixels': (max(rows) - min(rows) + 1) * (max(columns) - min(columns) + 1),
            'counts': [{'intensity': value, 'points': by_intensity[value]} for value in sorted(by_intensity)]}


def raster_delta(left, right):
    if [left['height'], left['width']] != [right['height'], right['width']]:
        raise Invalid('sheet comparison requires equal raster shapes')
    deltas = []
    for row, (before, after) in enumerate(zip(left['grid'], right['grid'], strict=True)):
        for column, (initial, final) in enumerate(zip(before, after, strict=True)):
            if initial != final:
                deltas.append({'point': [row, column], 'initial': initial, 'final': final})
    return deltas


def group_revision(left, right):
    left_names = left['groups'].keys()
    right_names = right['groups'].keys()
    moved = []
    for group in sorted(left_names & right_names):
        before = left['groups'][group]
        after = right['groups'][group]
        if before != after:
            moved.append({'group': group, 'before': before, 'after': after})
    return {'added': sorted(right_names - left_names), 'removed': sorted(left_names - right_names), 'moved': moved}
