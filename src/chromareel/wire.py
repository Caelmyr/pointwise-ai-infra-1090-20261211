"""JSON input and stable content identities."""

import hashlib
import json
import re
from pathlib import Path


class Invalid(ValueError):
    pass


class Missing(Invalid):
    pass


class Conflict(Invalid):
    pass


def fields(value, required, optional=()):
    if type(value) is not dict:
        raise Invalid('expected a JSON object')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise Invalid(f'invalid fields; missing={sorted(missing)}, extra={sorted(extra)}')
    return value


def identifier(value, name):
    if type(value) is not str or re.fullmatch(r'[a-z][a-z0-9-]{0,31}', value) is None:
        raise Invalid(f'{name} must be a lowercase identifier')
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Invalid(f'{name} must be an integer in [{low}, {high}]')
    return value


def array(value, name, low, high):
    if type(value) is not list or not low <= len(value) <= high:
        raise Invalid(f'{name} must be an array of length [{low}, {high}]')
    return value


def names(value, name, low=1, high=32):
    items = [identifier(item, name) for item in array(value, name, low, high)]
    if len(items) != len(set(items)):
        raise Invalid(f'{name} cannot contain duplicate identifiers')
    return sorted(items)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode('ascii')).hexdigest()


def fraction(value):
    if value is None:
        return None
    return str(value)


def decode(raw):
    def unique(entries):
        value = {}
        for key, item in entries:
            if key in value:
                raise Invalid(f'duplicate JSON key {key}')
            value[key] = item
        return value

    def improper(value):
        raise Invalid(f'unsupported JSON constant {value}')

    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=improper)
    except (ValueError, RecursionError) as error:
        if isinstance(error, Invalid):
            raise
        raise Invalid('invalid JSON input') from error


def read_input(source, stdin):
    if source is None:
        return {}
    if source == '-':
        return decode(stdin.read())
    if source.startswith('@'):
        return decode(Path(source[1:]).read_bytes())
    return decode(source)
