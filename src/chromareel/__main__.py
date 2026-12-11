"""Command-line entry for standalone calibration and intake."""

import argparse
import os
import sys

from .dispatch import GROUPS, invoke, routes
from .http import StationServer
from .rehearsal import bench, fault_replay, run_demo
from .store import Store
from .wire import Invalid, canonical, identifier, integer, read_input


def parser():
    cli = argparse.ArgumentParser(prog='python -m chromareel')
    cli.add_argument('--state', default=os.environ.get('CHROMAREEL_STATE', '.reel-spool'), help='local spool directory')
    groups = cli.add_subparsers(dest='group', required=True)
    for name, actions in GROUPS.items():
        group = groups.add_parser(name)
        methods = group.add_subparsers(dest='action', required=True)
        for action in actions:
            methods.add_parser(action).add_argument('body', nargs='?', help='JSON object, @input.json, or - for stdin')
    groups.add_parser('routes')
    demo = groups.add_parser('demo')
    demo.add_argument('--name', default='rehearsal')
    timing = groups.add_parser('bench')
    timing.add_argument('--repeat', type=int, default=8)
    replay = groups.add_parser('fault-replay')
    replay.add_argument('--repeat', type=int, default=20)
    replay.add_argument('--seed', type=int, default=74)
    server = groups.add_parser('serve')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=22350)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    state = Store(args.state)
    try:
        if args.group in GROUPS:
            result = invoke(state, args.group, args.action, read_input(args.body, sys.stdin))
        elif args.group == 'demo':
            result = run_demo(state, identifier(args.name, 'name'))
        elif args.group == 'bench':
            result = bench(integer(args.repeat, 'repeat', 1, 200))
        elif args.group == 'fault-replay':
            result = fault_replay(state, args.seed, integer(args.repeat, 'repeat', 1, 200))
        elif args.group == 'serve':
            with StationServer((args.host, integer(args.port, 'port', 0, 65535)), state) as server:
                print(canonical({'host': server.server_address[0], 'port': server.server_address[1]}), flush=True)
                server.serve_forever(poll_interval=0.025)
            return 0
        else:
            result = routes()
        print(canonical(result))
    except (Invalid, OSError) as error:
        print(canonical({'error': str(error)}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
