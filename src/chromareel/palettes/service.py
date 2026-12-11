"""Quote and issue shared palette cards for named inspection groups."""

from ..ranks.service import calibration, fit_rows
from ..sheets import group_values
from ..sheets.service import get_sheet
from ..wire import Invalid, array, digest, fields, identifier, names
from .fit import choose, group_codes, table_difference
from .fit import occupied_ranges, regression_checks


def evaluate(store, run, requested):
    exposure, sheet, tiles, values = calibration(store, run)
    selected = names(requested, 'groups', high=12)
    samples = {group: group_values(sheet, group) for group in sheet['groups']}
    unknown = set(selected) - samples.keys()
    if unknown:
        raise Invalid(f'unknown inspection groups: {", ".join(sorted(unknown))}')
    result = choose(fit_rows(tiles, values), {name: samples[name] for name in selected})
    return {**result, 'run': exposure['run'], 'exposure_stamp': exposure['stamp'],
            'sheet': sheet['sheet'], 'sheet_stamp': sheet['stamp'], 'selected': selected,
            'held': sorted(samples.keys() - set(selected)), 'groups': group_codes(samples, result['table'])}


def quote(store, body):
    fields(body, ('run', 'groups'))
    return evaluate(store, body['run'], body['groups'])


def issue(store, body):
    fields(body, ('map', 'run', 'groups'))
    key = identifier(body['map'], 'map')
    result = evaluate(store, body['run'], body['groups'])
    if result['status'] != 'ready':
        raise Invalid(f'palette cannot be issued: {result["status"]}')
    card = {field: result[field] for field in (
        'run', 'exposure_stamp', 'sheet', 'sheet_stamp', 'selected', 'held', 'table', 'loss')}
    card['map'] = key
    card['stamp'] = digest(card)
    return store.publish('palettes', key, card)


def get_card(store, key):
    return store.get('palettes', identifier(key, 'map'))


def show(store, body):
    fields(body, ('map',))
    return get_card(store, body['map'])


def inspect(store, body):
    fields(body, ('map', 'intensities'))
    card = get_card(store, body['map'])
    values = array(body['intensities'], 'intensities', 1, 128)
    lookup = dict(card['table'])
    result = []
    for value in values:
        if type(value) is not int or value not in lookup:
            raise Invalid(f'intensity {value!r} is outside the issued table')
        result.append({'intensity': value, 'code': lookup[value]})
    return {'map': card['map'], 'entries': result}


def compare(store, body):
    fields(body, ('left', 'right'))
    left = get_card(store, body['left'])
    right = get_card(store, body['right'])
    return {'left': left['map'], 'right': right['map'], 'same_exposure': left['exposure_stamp'] == right['exposure_stamp'],
            'newly_held': sorted(set(right['held']) - set(left['held'])),
            'newly_selected': sorted(set(right['selected']) - set(left['selected'])),
            'code_changes': table_difference(left['table'], right['table'])}


def catalog(store, body):
    fields(body, (), ('run',))
    run = identifier(body['run'], 'run') if 'run' in body else None
    maps = []
    for key in store.keys('palettes'):
        card = get_card(store, key)
        if run is None or run == card['run']:
            maps.append({field: card[field] for field in ('map', 'run', 'selected', 'held', 'stamp')})
    return {'maps': maps}


ACTIONS = {'quote': quote, 'issue': issue, 'show': show, 'inspect': inspect,
           'compare': compare, 'catalog': catalog}


def ranges(store, body):
    card = show(store, body)
    seal, _sheet, tiles, values = calibration(store, card['run'])
    if seal['stamp'] != card['exposure_stamp']:
        raise Invalid('issued exposure fingerprint no longer matches')
    train = fit_rows(tiles, values)
    return {'map': card['map'], 'ranges': occupied_ranges(card['table'], {value: area for value, area, _rank in train})}


def check_sheet(store, body):
    fields(body, ('map', 'sheet'))
    card = get_card(store, body['map'])
    sheet = get_sheet(store, body['sheet'])
    samples = {name: group_values(sheet, name) for name in sheet['groups']}
    results = regression_checks(card, samples)
    prior = set(card['selected']) - samples.keys()
    return {'map': card['map'], 'sheet': sheet['sheet'], 'prior_groups_missing': sorted(prior),
            'matches_issued_sheet': card['sheet_stamp'] == sheet['stamp'], 'groups': results}


def provenance(store, body):
    card = show(store, body)
    seal, sheet, _tiles, values = calibration(store, card['run'])
    return {'map': card['map'], 'seal_matches': card['exposure_stamp'] == seal['stamp'],
            'sheet_matches': card['sheet_stamp'] == sheet['stamp'], 'domain_matches': values == [
                value for value, _code in card['table']]}


ACTIONS.update({'ranges': ranges, 'check-sheet': check_sheet, 'provenance': provenance})
