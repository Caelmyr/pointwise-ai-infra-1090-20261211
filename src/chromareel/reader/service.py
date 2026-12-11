"""Take and recheck durable handover receipts from the viewing station."""

from ..viewer.service import get_panel
from ..sheets import position
from ..wire import fields, identifier, integer, names
from .pick import compare_receipts, group_overview, match_panel, observe, receipt
from .pick import code_ledger, observations_at, uptake


def inspect(store, body):
    fields(body, ('panel', 'group'))
    return observe(get_panel(store, body['panel']), identifier(body['group'], 'group'))


def collect(store, body):
    fields(body, ('pickup', 'panel', 'group'))
    pickup = identifier(body['pickup'], 'pickup')
    panel = get_panel(store, body['panel'])
    group = identifier(body['group'], 'group')
    record = receipt(panel, pickup, group)
    return store.publish('receipts', pickup, record)


def get_receipt(store, key):
    return store.get('receipts', identifier(key, 'pickup'))


def show(store, body):
    fields(body, ('pickup',))
    return get_receipt(store, body['pickup'])


def recheck(store, body):
    fields(body, ('pickup', 'panel'))
    record = get_receipt(store, body['pickup'])
    panel = get_panel(store, body['panel'])
    return {'pickup': record['pickup'], 'panel': panel['panel'], **match_panel(record, panel)}


def compare(store, body):
    fields(body, ('left', 'right'))
    left = get_receipt(store, body['left'])
    right = get_receipt(store, body['right'])
    return {'left': left['pickup'], 'right': right['pickup'], **compare_receipts(left, right)}


def scope(store, body):
    fields(body, ('panel',))
    panel = get_panel(store, body['panel'])
    groups = group_overview(panel)
    return {'panel': panel['panel'], 'groups': groups,
            'available': [group for group, info in groups.items() if info['state'] == 'available'],
            'held': panel['held']}


def catalog(store, body):
    fields(body, (), ('panel', 'group', 'after', 'limit'))
    panel = identifier(body['panel'], 'panel') if 'panel' in body else None
    group = identifier(body['group'], 'group') if 'group' in body else None
    after = identifier(body['after'], 'after') if 'after' in body else ''
    limit = integer(body.get('limit', 32), 'limit', 1, 128)
    items = []
    for key in store.keys('receipts'):
        if key <= after:
            continue
        record = get_receipt(store, key)
        if (panel is None or panel == record['panel']) and (group is None or group == record['group']):
            items.append({field: record[field] for field in ('pickup', 'panel', 'group', 'stamp')})
        if len(items) > limit:
            break
    return {'receipts': items[:limit], 'next_after': items[limit - 1]['pickup'] if len(items) > limit else None}


ACTIONS = {'inspect': inspect, 'collect': collect, 'show': show, 'recheck': recheck,
           'compare': compare, 'scope': scope, 'catalog': catalog}


def panel_receipts(store, panel):
    records = []
    for key in store.keys('receipts'):
        record = get_receipt(store, key)
        if record['panel'] == panel:
            records.append(record)
    return records


def uptake_report(store, body):
    fields(body, ('panel',))
    panel = get_panel(store, body['panel'])
    return {'panel': panel['panel'], 'groups': uptake(panel, panel_receipts(store, panel['panel']))}


def ledger(store, body):
    fields(body, ('pickups',))
    keys = names(body['pickups'], 'pickups', high=128)
    return code_ledger(get_receipt(store, key) for key in keys)


def point_trace(store, body):
    fields(body, ('panel', 'point'))
    panel = get_panel(store, body['panel'])
    point = position(body['point'], panel['height'], panel['width'])
    return {'panel': panel['panel'], 'point': point, 'groups': observations_at(panel, point)}


def uncollected(store, body):
    fields(body, ('panel',))
    panel = get_panel(store, body['panel'])
    complete = uptake(panel, panel_receipts(store, panel['panel']))
    reasons = panel.get('reasons', {})
    alone = panel.get('alone', {})
    return {'panel': panel['panel'], 'available': [group['group'] for group in complete
                                                  if group['state'] == 'available' and not group['receipts']],
            'held': panel['held'],
            'recheck': [{'group': group, 'state': 'recheck', 'reason': reason,
                         'alone': alone.get(group)} for group, reason in sorted(reasons.items())]}


ACTIONS.update({'uptake': uptake_report, 'ledger': ledger, 'point-trace': point_trace, 'uncollected': uncollected})
