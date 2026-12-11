"""Command registry shared by the JSON CLI, rehearsal, and service."""

from .exposure.service import ACTIONS as exposure_actions
from .film.service import ACTIONS as film_actions
from .palettes.service import ACTIONS as palette_actions
from .ranks.service import ACTIONS as rank_actions
from .reader.service import ACTIONS as reader_actions
from .sheets.service import ACTIONS as sheet_actions
from .viewer.service import ACTIONS as viewer_actions
from .wire import Missing

GROUPS = {'sheet': sheet_actions, 'exposure': exposure_actions, 'rank': rank_actions,
          'palette': palette_actions, 'film': film_actions, 'viewer': viewer_actions,
          'reader': reader_actions}


def invoke(store, group, command, body):
    action = GROUPS.get(group, {}).get(command)
    if action is None:
        raise Missing(f'unknown action {group}/{command}')
    return action(store, body)


def routes():
    return {group: sorted(actions) for group, actions in GROUPS.items()}
