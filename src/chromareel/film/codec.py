"""Portable reel format and byte-level framing."""

import re

from ..sheets import MAX_HEIGHT, MAX_WIDTH, point_groups
from ..wire import Invalid, digest, fields, identifier, integer, names

FORMAT = 'gray2-msb-row-v1'
BODY_FIELDS = ('format', 'film', 'sheet', 'map', 'map_stamp', 'width', 'height', 'groups',
               'selected', 'held', 'payload')
OPTIONAL_FIELDS = ('reasons', 'alone')


def stride(width):
    return (width + 3) // 4


def pack(grid):
    payload = bytearray()
    for row in grid:
        for start in range(0, len(row), 4):
            byte = 0
            for index, code in enumerate(row[start:start + 4]):
                byte |= code << (6 - 2 * index)
            payload.append(byte)
    return bytes(payload)


def fingerprint(value, name):
    if type(value) is not str or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise Invalid(f'invalid {name} fingerprint')
    return value


def extract(body):
    fields(body, BODY_FIELDS, OPTIONAL_FIELDS)
    if body['format'] != FORMAT:
        raise Invalid('unsupported film format')
    for name in ('film', 'sheet', 'map'):
        identifier(body[name], name)
    fingerprint(body['map_stamp'], 'map')
    width = integer(body['width'], 'width', 1, MAX_WIDTH)
    height = integer(body['height'], 'height', 1, MAX_HEIGHT)
    groups = point_groups(body['groups'], height, width)
    selected = names(body['selected'], 'selected', high=12)
    held = names(body['held'], 'held', low=0, high=12)
    if set(selected) & set(held) or set(selected + held) != groups.keys():
        raise Invalid('selected and held must partition inspection groups')
    for name in OPTIONAL_FIELDS:
        if name not in body:
            continue
        entries = body[name]
        if type(entries) is not dict or set(entries) - set(held):
            raise Invalid(f'{name} must describe held groups only')
        for group, entry in entries.items():
            identifier(group, 'group')
            if name == 'reasons' and (type(entry) is not str or not entry):
                raise Invalid('reasons must map held groups to text')
            if name == 'alone' and type(entry) is not bool:
                raise Invalid('alone must map held groups to booleans')
    source = body['payload']
    expected_size = stride(width) * height
    if type(source) is not str or len(source) != 2 * expected_size or re.fullmatch(r'[0-9a-f]+', source) is None:
        raise Invalid('payload byte count or hex spelling does not match film shape')
    payload = bytes.fromhex(source)
    if width % 4:
        mask = (1 << (2 * (4 - width % 4))) - 1
        if any(byte & mask for byte in payload[stride(width) - 1::stride(width)]):
            raise Invalid('film row contains nonzero padding bits')
    return payload, groups


def verify(portable):
    fields(portable, ('body', 'stamp'))
    body = portable['body']
    payload, groups = extract(body)
    if fingerprint(portable['stamp'], 'film') != digest(body):
        raise Invalid('film content fingerprint mismatch')
    return body, payload, groups


def build(key, sheet, card):
    by_intensity = dict(card['table'])
    output = [[by_intensity[pixel] for pixel in row] for row in sheet['grid']]
    groups = [{'group': name, 'points': points} for name, points in sorted(sheet['groups'].items())]
    body = {'format': FORMAT, 'film': key, 'sheet': sheet['sheet'], 'map': card['map'],
            'map_stamp': card['stamp'], 'width': sheet['width'], 'height': sheet['height'],
            'groups': groups, 'selected': card['selected'], 'held': card['held'],
            'payload': pack(output).hex()}
    for name in OPTIONAL_FIELDS:
        if name in card:
            body[name] = card[name]
    return {'body': body, 'stamp': digest(body)}


def byte_rows(payload, width, first, count):
    row_size = stride(width)
    return [{'row': row, 'offset': row * row_size,
             'hex': payload[row * row_size:(row + 1) * row_size].hex()}
            for row in range(first, min(first + count, len(payload) // row_size))]


def analyze(payload, width):
    bytes_per_row = stride(width)
    return {'bytes': len(payload), 'bytes_per_row': bytes_per_row,
            'payload_bits': width * 2 * (len(payload) // bytes_per_row),
            'pad_bits_per_row': bytes_per_row * 8 - width * 2}


def byte_coverage(payload, width, height, row, column, requested_height, requested_width):
    row_size = stride(width)
    end_column = min(column + requested_width, width)
    left_byte = column // 4
    right_byte = (end_column + 3) // 4
    lines = []
    for y in range(row, min(row + requested_height, height)):
        start = y * row_size + left_byte
        end = y * row_size + right_byte
        lines.append({'row': y, 'start': start, 'end_exclusive': end, 'hex': payload[start:end].hex()})
    return {'rows': lines, 'first_slot': column % 4, 'width': end_column - column}


def wire_delta(left, right, width, height, limit):
    bytes_per_row = stride(width)
    differences = []
    total = 0
    distinct_rows = set()
    for row in range(height):
        for row_offset in range(bytes_per_row):
            offset = row * bytes_per_row + row_offset
            if left[offset] != right[offset]:
                total += 1
                distinct_rows.add(row)
                if len(differences) < limit:
                    differences.append({'row': row, 'row_byte': row_offset, 'offset': offset,
                                        'left': left[offset], 'right': right[offset]})
    return {'bytes_changed': total, 'rows_changed': sorted(distinct_rows), 'differences': differences}
