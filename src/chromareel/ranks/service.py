"""Calibration rank inspection on sealed exposures."""

from ..exposure.service import load_ready
from ..sheets.service import get_sheet
from ..wire import Invalid, array, fields, fraction, integer
from .curve import compare_rows, profile, summarize_tiles, support, tile_band
from .curve import mass_bands, share_profile


def calibration(store, run):
    seal, tiles = load_ready(store, run)
    sheet = get_sheet(store, seal['sheet'])
    values = domain(seal, tiles, sheet)
    return seal, sheet, tiles, values


def domain(seal, tiles, sheet):
    """Sorted calibration domain: the full sealed range of this sheet.

    Covers the declared sheet intensities, the pooled effective support and
    the sheet anchors.  Masked, zero-area and empty tiles add no support.
    """
    return sorted(set(sheet['intensities']) | set(support(tiles)) | set(sheet['anchors']))


def table(rows):
    return [{'intensity': value, 'area': area, 'rank': fraction(rank)} for value, area, rank in rows]


def report(store, body):
    fields(body, ('run',), ('values',))
    seal, sheet, tiles, values = calibration(store, body['run'])
    if 'values' in body:
        values = select_values(body['values'], sheet)
    return {'run': seal['run'], 'sheet': sheet['sheet'], 'entries': table(profile(tiles, values)),
            'total_area': sum(tile['area'] for tile in seal['tiles']), 'exposure_stamp': seal['stamp']}


def select_values(raw, sheet):
    black, white = sheet['anchors']
    return sorted({integer(value, 'intensity', black, white)
                   for value in array(raw, 'values', 1, 128)})


def band(store, body):
    fields(body, ('run', 'first', 'last'))
    seal, sheet, tiles, _values = calibration(store, body['run'])
    black, white = sheet['anchors']
    first = integer(body['first'], 'first', black, white)
    last = integer(body['last'], 'last', first, white)
    entries = tile_band(tiles, first, last)
    return {'run': seal['run'], 'first': first, 'last': last, 'tiles': entries,
            'area': sum(entry['area'] for entry in entries)}


def compare(store, body):
    fields(body, ('left', 'right'), ('values',))
    left, left_sheet, left_tiles, left_values = calibration(store, body['left'])
    right, right_sheet, right_tiles, right_values = calibration(store, body['right'])
    if 'values' in body:
        bounds = {'anchors': [min(left_sheet['anchors'][0], right_sheet['anchors'][0]),
                              max(left_sheet['anchors'][1], right_sheet['anchors'][1])]}
        values = select_values(body['values'], bounds)
    else:
        values = sorted(set(left_values) | set(right_values))
    return {'left': left['run'], 'right': right['run'],
            'entries': compare_rows(profile(left_tiles, values), profile(right_tiles, values))}


def overview(store, body):
    fields(body, ('run',))
    seal, sheet, tiles, values = calibration(store, body['run'])
    return {'run': seal['run'], 'anchors': sheet['anchors'], 'intensity_domain': values,
            'tiles': summarize_tiles(tiles), 'total_area': sum(item['area'] for item in seal['tiles'])}


def fit_rows(tiles, values):
    return profile(tiles, values)


ACTIONS = {'report': report, 'band': band, 'compare': compare, 'overview': overview}


def bands(store, body):
    fields(body, ('run', 'boundaries'))
    seal, sheet, tiles, _values = calibration(store, body['run'])
    black, white = sheet['anchors']
    boundaries = [integer(value, 'boundary', black, white + 1)
                  for value in array(body['boundaries'], 'boundaries', 2, 64)]
    if boundaries != sorted(set(boundaries)):
        raise Invalid('band boundaries must be strictly increasing')
    return {'run': seal['run'], **mass_bands(tiles, boundaries)}


def shares(store, body):
    fields(body, ('run', 'values'))
    seal, sheet, tiles, _values = calibration(store, body['run'])
    values = select_values(body['values'], sheet)
    return {'run': seal['run'], 'values': values, 'tiles': share_profile(tiles, values)}


def sealed_counts(store, body):
    fields(body, ('run',))
    seal, _sheet, tiles, values = calibration(store, body['run'])
    data = mass_bands(tiles, [values[0], values[-1] + 1])
    return {'run': seal['run'], 'intensities': len(values), 'area': data['total'],
            'samples': sum(item['effective'] for item in seal['tiles']),
            'captured_tiles': len(seal['tiles']), 'populated_tiles': sum(item['area'] > 0 for item in seal['tiles'])}


ACTIONS.update({'bands': bands, 'shares': shares, 'counts': sealed_counts})
