"""Require the braking and lifecycle recovery extensions at launch."""
import json
from pathlib import Path

from .mode_config import OVERRIDE_REVISIONS


def check_nav2_overrides(get_share_directory):
    for package, revision in OVERRIDE_REVISIONS.items():
        path = Path(get_share_directory(package)) / 'open_pnc_revision.json'
        if not path.is_file() or json.loads(path.read_text()).get('revision') != revision:
            raise RuntimeError(
                f'{package} does not contain the open_pnc fixes. '
                'Build tools/build_nav2_overrides.py and source its install/local_setup.bash before launching.')
