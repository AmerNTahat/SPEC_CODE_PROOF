"""Workspace preferences for new setups; never authorization or run amendments."""
from datetime import datetime, timezone

from .config import PolicyError, defaults, merge


def factory_values():
    return {mode: {'assistance': defaults(mode)['assistance'],
                   'budget': {key: defaults(mode)['budget'][key]
                              for key in ('wall_seconds', 'aggregate_model_tokens')}}
            for mode in ('learning', 'user')}


def validate(values):
    if not isinstance(values, dict) or set(values) != {'learning', 'user'}:
        raise PolicyError('Settings require learning and user defaults')
    for mode, value in values.items():
        if not isinstance(value, dict) or set(value) != {'assistance', 'budget'}:
            raise PolicyError('Only assistance and time/token defaults may be saved')
        if value['assistance'] not in ('automatic', 'interactive'):
            raise PolicyError('Choose automatic or interactive assistance')
        budget = value['budget']
        if not isinstance(budget, dict) or set(budget) != {'wall_seconds', 'aggregate_model_tokens'}:
            raise PolicyError('Settings require wall_seconds and aggregate_model_tokens')
        for key, number in budget.items():
            if type(number) is not int or not 1 <= number <= 9007199254740991:
                raise PolicyError(key + ' must be a positive safe integer')
    return values


class Settings:
    def __init__(self, store):
        self.store = store

    def get(self):
        row = self.store.db.execute("SELECT id FROM records WHERE kind='workspace_settings' ORDER BY rowid DESC LIMIT 1").fetchone()
        record = self.store.read_record('workspace_settings', row[0]) if row else None
        return {'revision': record['id'] if record else 'builtin',
                'saved_at': record['saved_at'] if record else None,
                'values': validate(record['values']) if record else factory_values(),
                'factory': factory_values(),
                'precedence': 'Built-in defaults → saved workspace defaults → project profile → explicit run edits',
                'scope': 'Defaults for new setups only; not campaign or spending authorization'}

    def save(self, values, expected_revision):
        validate(values)
        self.store.db.execute('BEGIN IMMEDIATE')
        try:
            current = self.get()
            if expected_revision != current['revision']:
                raise PolicyError('Settings changed in another client. Reload before saving.')
            if values != current['values']:
                self.store.record('workspace_settings', {'values': values, 'previous_revision': expected_revision,
                                  'saved_at': datetime.now(timezone.utc).isoformat()})
            result = self.get()
            self.store.db.execute('COMMIT')
            return result
        except BaseException:
            self.store.db.execute('ROLLBACK')
            raise

    def profile(self, profile, overrides=None, expected_revision=None):
        current = self.get()
        if expected_revision is not None and expected_revision != current['revision']:
            raise PolicyError('Settings changed. Reload setup and resolve again before preparing a run.')
        mode = (overrides or {}).get('mode', profile.get('mode', 'user'))
        if mode not in current['values']:
            raise PolicyError('Mode must be learning or user')
        return merge(current['values'][mode], profile)

    def describe_resolution(self, resolved):
        return {**resolved, 'settings_revision': self.get()['revision'],
                'precedence': ['built_in_defaults', 'saved_workspace_defaults', 'profile',
                               'explicit_overrides', 'policy_validation']}
