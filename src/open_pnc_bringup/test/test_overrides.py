"""Never silently fall back to the underlay's unbounded lifecycle manager."""
import json
from pathlib import Path
import tempfile
import unittest

from open_pnc_bringup.mode_config import OVERRIDE_REVISIONS
from open_pnc_bringup.overrides import check_nav2_overrides


class OverrideMarkersTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for package, revision in OVERRIDE_REVISIONS.items():
            folder = self.root / package
            folder.mkdir()
            (folder / 'open_pnc_revision.json').write_text(json.dumps({'revision': revision}))

    def share(self, package):
        return str(self.root / package)

    def test_all_four_extensions_are_accepted(self):
        check_nav2_overrides(self.share)

    def test_missing_lifecycle_marker_is_rejected(self):
        (self.root / 'nav2_lifecycle_manager' / 'open_pnc_revision.json').unlink()
        with self.assertRaisesRegex(RuntimeError, 'nav2_lifecycle_manager'):
            check_nav2_overrides(self.share)

    def test_old_lifecycle_marker_is_rejected(self):
        (self.root / 'nav2_lifecycle_manager' / 'open_pnc_revision.json').write_text(
            json.dumps({'revision': 'old'}))
        with self.assertRaisesRegex(RuntimeError, 'nav2_lifecycle_manager'):
            check_nav2_overrides(self.share)


if __name__ == '__main__':
    unittest.main()
