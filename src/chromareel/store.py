"""Immutable records on a shared spool. Directory entries are commit points."""

import os
import tempfile
from pathlib import Path

from .wire import Conflict, Missing, canonical, decode


class Store:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, area, key):
        return self.root / area / (key + '.json')

    def get(self, area, key):
        try:
            return decode(self.path(area, key).read_bytes())
        except FileNotFoundError as error:
            raise Missing(f'{area}/{key} was not found') from error

    def find(self, area, key):
        try:
            return self.get(area, key)
        except Missing:
            return None

    def keys(self, area, prefix=''):
        directory = self.root / area
        if not directory.is_dir():
            return []
        return sorted(path.stem for path in directory.iterdir()
                      if path.suffix == '.json' and path.stem.startswith(prefix))

    def publish(self, area, key, value):
        path = self.path(area, key)
        previous = self.find(area, key)
        if previous is not None:
            return self._match(area, key, previous, value)
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.spool-', delete=False) as output:
                pending = Path(output.name)
                output.write((canonical(value) + '\n').encode('ascii'))
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(pending, path)
            except FileExistsError:
                return self._match(area, key, self.get(area, key), value)
            self._sync_directory(path.parent)
            self._sync_directory(self.root)
            return value
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

    @staticmethod
    def _sync_directory(directory):
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    @staticmethod
    def _match(area, key, previous, value):
        if canonical(previous) != canonical(value):
            raise Conflict(f'{area}/{key} already holds different content')
        return previous
