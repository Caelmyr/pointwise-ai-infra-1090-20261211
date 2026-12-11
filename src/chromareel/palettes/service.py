"""Quote, adopt, and issue shared palette cards for inspection groups."""

from ..ranks.service import calibration, fit_rows, domain
from ..sheets import group_values
from ..sheets.service import get_sheet
from ..wire import Invalid, array, digest, fields, identifier, names
from .fit import adopt, choose, diagnose, group_codes, table_difference
from .fit import occupied_ranges, regression_checks


def evaluate(store, run, requested):
    """Quote a palette.  The chosen scope is the adoption decision itself."""
    exposure, sheet, tiles, _values = calibration(store, run)
    selected = names(requested, 'groups', high=12)
    samples = {group: group_values(sheet, group) for group in sheet['groups']}
    unknown = set(selected) - samples.keys()
    if unknown:
        raise Invalid(f'unknown inspection groups: {", ".join(sorted(unknown))}')
    values = domain(exposure, tiles, sheet)
    rows = fit_rows(tiles, values)
    result = adopt(rows, samples, selected)
    held = sorted(samples.keys() - set(result['selected']))
    withheld = sorted(set(selected) - set(result['selected']))
    diagnostics = diagnose({name: samples[name] for name in withheld}, result['table'], result['selected'])
    for entry in diagnostics:
        # A group can be sound on its own yet impossible on the shared table.
        entry['alone'] = choose(rows, {entry['group']: samples[entry['group']]})['status'] == 'ready'
    return {**result, 'run': exposure['run'], 'exposure_stamp': exposure['stamp'],
            'sheet': sheet['sheet'], 'sheet_stamp': sheet['stamp'],
            'requested': selected, 'selected': result['selected'], 'held': held,
            'groups': group_codes(samples, result['table']), 'withheld': diagnostics}


def quote(store, body):
    fields(body, ('run', 'groups'))
    return evaluate(store, body['run'], body['groups'])


def signed_card(result, key):
    card = {field: result[field] for field in (
        'run', 'exposure_stamp', 'sheet', 'sheet_stamp', 'selected', 'held', 'table', 'loss')}
    card['map'] = key
    card['stamp'] = digest(card)
    return card


def issue(store, body):
    """Issue one coherent table for the adopted groups.

    Groups explicitly requested but left out of the adoption set are recorded
    as withheld and, when this request names them, force an explicit
    ``deliver`` instead of silently dropping them.
    """
    fields(body, ('map', 'run', 'groups'))
    key = identifier(body['map'], 'map')
    result = evaluate(store, body['run'], body['groups'])
    if result['status'] != 'ready':
        raise Invalid(f'palette cannot be issued: {result["status"]}')
    withheld = sorted(set(body['groups']) - set(result['selected']))
    if withheld:
        raise Invalid('palette cannot cover all requested groups; use deliver to split the delivery: '
                      + ', '.join(withheld))
    return store.publish('palettes', key, signed_card(result, key))


def deliver(store, body):
    """One operator entry for a whole delivery.

    Takes the sealed batch and the pending groups in any order, decides the
    adoption scope itself, issues a single shared card for the groups that fit
    on that table, and signs an on-the-spot receipt for each released group.
    All later film, mounting and pickup steps reuse the same decision.
    """
    fields(body, ('run', 'groups'), ('map', 'panel', 'pickup'))
    run = identifier(body['run'], 'run')
    requested = names(body['groups'], 'groups', high=12)
    result = evaluate(store, run, requested)
    if result['status'] != 'ready':
        raise Invalid(f'delivery cannot be issued: {result["status"]}')
    map_key = identifier(body.get('map', run), 'map')
    card = signed_card(result, map_key)
    if result['withheld']:
        card['reasons'] = {entry['group']: entry['reason'] for entry in result['withheld']}
        card['alone'] = {entry['group']: entry['alone'] for entry in result['withheld']}
    card = store.publish('palettes', map_key, card)

    # Film and panel share the card's adoption decision; both are replayable.
    from ..film.service import expose
    from ..viewer.service import install
    from ..reader.pick import receipt
    film_key = identifier(body.get('film', map_key), 'film')
    portable = expose(store, {'film': film_key, 'map': card['map']})
    panel_key = identifier(body.get('panel', map_key), 'panel')
    panel = install(store, {'panel': panel_key, 'portable': portable})

    if 'pickup' in body and len(card['selected']) != 1:
        raise Invalid('a single pickup name cannot cover several adopted groups')
    pickups = []
    for group in card['selected']:
        pickup = identifier(body.get('pickup', group), 'pickup')
        record = store.publish('receipts', pickup, receipt(panel, pickup, group))
        pickups.append({'group': group, 'pickup': record['pickup'], 'stamp': record['stamp'],
                        'points': record['points'], 'codes': record['codes']})
    return {'run': run, 'map': card['map'], 'map_stamp': card['stamp'],
            'requested': requested, 'selected': card['selected'], 'held': card['held'],
            'withheld': [{'group': entry['group'], 'reason': entry['reason'],
                          'alone': entry['alone'], 'state': 'recheck'}
                         for entry in result['withheld']],
            'film': film_key, 'film_stamp': portable['stamp'], 'panel': panel_key,
            'panel_stamp': panel['stamp'], 'pickups': pickups}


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


ACTIONS = {'quote': quote, 'issue': issue, 'deliver': deliver, 'show': show, 'inspect': inspect,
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
