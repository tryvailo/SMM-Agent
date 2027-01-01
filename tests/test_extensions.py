"""Owner-approved renderers for products that live outside the agent checkout."""
import contextlib
import fcntl
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ops import __main__ as metrics, schedule
from production.engine import extensions
from production.engine.picture import renderer

CUSTOM = {'scenes': [{'kind': 'custom'}]}
ENTRY = "from . import shots\nCLOSE={'custom'}\ndef render(*args):return shots.NAME\n"


class Workspaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.agent = self.base/'agent'
        self.agent.mkdir()
        patcher = patch.object(extensions, 'ROOT', self.agent)
        patcher.start()
        self.addCleanup(patcher.stop)

    def product(self, project, name='shared', *, text='First'):
        folder = self.base/project/'.smm-agent/products'/name
        folder.mkdir(parents=True)
        source = self.base/project/'tools/renderer'
        source.mkdir(parents=True)
        (source/'__init__.py').write_text(ENTRY)
        (source/'shots.py').write_text(f'NAME={text!r}\n')
        return folder, source

    def approve(self, product, source):
        return extensions.install(product, source, extensions.review(product, source)['digest'])


class Extensions(Workspaces):
    def test_approved_renderer_loads_for_its_own_workspace(self):
        product, source = self.product('one')
        with self.assertRaisesRegex(ValueError, 'renderer'):
            renderer(product, CUSTOM)
        self.approve(product, source)
        plugin = renderer(product, CUSTOM)
        self.assertEqual(plugin.render(), 'First')
        self.assertEqual(plugin.CLOSE, {'custom'})
        # Loading never leaves bytecode that could later replace the approved source.
        self.assertFalse(list(self.agent.rglob('__pycache__')))
        self.assertIs(renderer(product, CUSTOM), plugin)

    def test_same_slug_in_two_projects_stays_separate(self):
        first, source_a = self.product('one')
        second, source_b = self.product('two', text='Second')
        self.approve(first, source_a)
        with self.assertRaises(ValueError):
            renderer(second, CUSTOM)
        self.approve(second, source_b)
        self.assertEqual(renderer(first, CUSTOM).render(), 'First')
        self.assertEqual(renderer(second, CUSTOM).render(), 'Second')

    def test_workspace_never_inherits_a_studio_renderer(self):
        product, _ = self.product('one')
        studio = self.agent/'.local/renderers/shared'
        studio.mkdir(parents=True)
        (studio/'__init__.py').write_text("CLOSE=set()\ndef render(*args):return 'studio'\n")
        with self.assertRaises(ValueError):
            renderer(product, CUSTOM)
        legacy = self.agent/'products/shared'
        legacy.mkdir(parents=True)
        self.assertEqual(renderer(legacy, CUSTOM).render(), 'studio')

    def test_copied_approval_is_rejected(self):
        first, source = self.product('one')
        second, _ = self.product('two')
        self.approve(first, source)
        extensions.folder(first).rename(extensions.folder(second))
        with self.assertRaisesRegex(ValueError, 'another product'):
            renderer(second, CUSTOM)

    def test_changed_installed_files_are_blocked(self):
        product, source = self.product('one')
        self.approve(product, source)
        base = extensions.folder(product)
        original = (base/'shots.py').read_bytes()
        (base/'shots.py').write_text("NAME='Changed'\n")
        with self.assertRaisesRegex(ValueError, 'changed'):
            renderer(product, CUSTOM)
        (base/'shots.py').write_bytes(original)
        (base/'extra.py').write_text('')
        with self.assertRaisesRegex(ValueError, 'changed'):
            renderer(product, CUSTOM)
        (base/'extra.py').unlink()
        (base/'__pycache__').mkdir()
        with self.assertRaisesRegex(ValueError, 'changed'):
            renderer(product, CUSTOM)

    def test_changed_project_source_needs_a_new_approval(self):
        product, source = self.product('one')
        self.approve(product, source)
        (source/'shots.py').write_text("NAME='Next'\n")
        self.assertEqual(extensions.review(product)['state'], 'blocked')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            renderer(product, CUSTOM)
        self.approve(product, source)
        self.assertEqual(renderer(product, CUSTOM).render(), 'Next')

    def test_missing_project_source_needs_a_new_approval(self):
        product, source = self.product('one')
        self.approve(product, source)
        source.rename(source.with_name('moved'))
        self.assertEqual(extensions.review(product)['state'], 'blocked')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            renderer(product, CUSTOM)

    def test_module_names_cannot_replace_the_entry_points(self):
        product, source = self.product('one')
        (source/'render.py').write_text('')
        (source/'CLOSE.py').write_text('')
        self.approve(product, source)
        plugin = renderer(product, CUSTOM)
        self.assertEqual(plugin.render(), 'First')
        self.assertEqual(plugin.CLOSE, {'custom'})

    def test_install_needs_the_reviewed_digest(self):
        product, source = self.product('one')
        digest = extensions.review(product, source)['digest']
        (source/'shots.py').write_text("NAME='Swapped'\n")
        for value in (digest, None, ''):
            with self.assertRaisesRegex(ValueError, 'digest'):
                extensions.install(product, source, value)
        self.assertFalse(extensions.folder(product).exists())

    def test_failed_replacement_keeps_the_approved_version(self):
        product, source = self.product('one')
        self.approve(product, source)
        (source/'shots.py').write_text("NAME='Next'\n")
        digest = extensions.review(product, source)['digest']
        real = Path.rename
        def fail(path, target):
            if Path(target) == extensions.folder(product) and path.name == 'new':
                raise OSError('interrupted')
            return real(path, target)
        with patch.object(Path, 'rename', fail), self.assertRaises(OSError):
            extensions.install(product, source, digest)
        (source/'shots.py').write_text("NAME='First'\n")
        self.assertEqual(renderer(product, CUSTOM).render(), 'First')

    def test_unsafe_sources_are_rejected(self):
        product, source = self.product('one')
        other, outside = self.product('two')
        with self.assertRaises(ValueError):
            extensions.review(product, outside)
        with self.assertRaises(ValueError):
            extensions.review(product, product.parents[1])
        private = product/'renderer'
        private.mkdir()
        (private/'__init__.py').write_text(ENTRY)
        with self.assertRaises(ValueError):
            extensions.review(product, Path(str(private).replace('.smm-agent', '.SMM-Agent')))
        (source/'link.py').symlink_to(outside/'shots.py')
        with self.assertRaises(ValueError):
            extensions.review(product, source)
        (source/'link.py').unlink()
        (source/'native.so').write_bytes(b'x')
        with self.assertRaises(ValueError):
            extensions.review(product, source)
        (source/'native.so').unlink()
        (source/'__init__.py').unlink()
        with self.assertRaises(ValueError):
            extensions.review(product, source)

    def test_incomplete_renderer_is_not_cached(self):
        product, source = self.product('one')
        (source/'__init__.py').write_text('CLOSE=set()\n')
        self.approve(product, source)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, 'render'):
                renderer(product, CUSTOM)

    def test_review_and_install_do_not_run_product_code(self):
        product, source = self.product('one')
        (source/'__init__.py').write_text("raise SystemExit('executed')\n")
        self.approve(product, source)
        self.assertEqual(extensions.review(product)['state'], 'approved')

    def test_remove_revokes_only_this_workspace(self):
        first, source_a = self.product('one')
        second, source_b = self.product('two')
        self.approve(first, source_a)
        self.approve(second, source_b)
        extensions.remove(first)
        self.assertEqual(extensions.review(first)['state'], 'not_installed')
        self.assertTrue((source_a/'__init__.py').is_file())
        renderer(second, CUSTOM)

    def test_command_reports_errors_without_a_traceback(self):
        product, source = self.product('one')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            extensions.main([str(product), 'status', '--source', str(source)])
        self.assertEqual(json.loads(out.getvalue())['state'], 'not_installed')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            extensions.main([str(product), 'install', '--source', str(source), '--digest', '0'*64])
        self.assertEqual(caught.exception.code, 1)


class BackgroundCopy(Workspaces):
    """The scheduled worker receives the approved copy, never the project folder."""
    def worker(self, product):
        (product/'product.json').write_text('{}')
        (product/'autoproduction.json').write_text(json.dumps(dict(enabled=True, stories=[], assets=[])))
        for name in ('production/audience.py', 'production/engine/speak.mjs',
                     'campaign/__init__.py', 'campaign/brief.py', 'campaign/jtbd.py'):
            path = self.agent/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('')
        root = self.base/'worker'
        (root/'input').mkdir(parents=True, exist_ok=True)
        schedule.sync_studio(self.agent, product, root)
        return root

    def test_worker_gets_verified_files_only(self):
        product, source = self.product('one')
        self.approve(product, source)
        copied = self.worker(product)/'.local/renderers/shared'
        self.assertEqual({p.name for p in copied.iterdir()}, {'__init__.py', 'shots.py'})
        with patch.object(extensions, 'ROOT', self.base/'worker'):
            self.assertEqual(renderer(self.base/'worker/products/shared', CUSTOM).render(), 'First')

    def test_worker_without_a_renderer_still_syncs(self):
        product, _ = self.product('one')
        root = self.worker(product)
        self.assertFalse((root/'.local/renderers').exists())
        self.assertTrue(json.loads((root/'input/autoproduction.json').read_text())['enabled'])

    def test_blocked_renderer_is_withdrawn_without_stopping_other_work(self):
        product, source = self.product('one')
        self.approve(product, source)
        self.worker(product)
        (source/'shots.py').write_text('')
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            root = self.worker(product)
        self.assertIn('Renderer source changed', errors.getvalue())
        self.assertFalse((root/'.local/renderers/shared').exists())
        self.assertTrue(json.loads((root/'input/autoproduction.json').read_text())['enabled'])

    def test_metrics_commands_survive_a_blocked_renderer(self):
        product, source = self.product('one')
        self.approve(product, source)
        root = self.worker(product)
        (root/'input/metrics').mkdir()
        (product/'metrics').symlink_to(root/'input/metrics', target_is_directory=True)
        (source/'shots.py').write_text('')
        def sync(folder):
            schedule.sync_studio(self.agent, folder, root)
        with patch.object(schedule, 'runtime', return_value=root), \
                patch.object(schedule, 'sync', sync), contextlib.redirect_stderr(io.StringIO()):
            with metrics.ledger(product, sync=True) as (folder, db):
                self.assertEqual(db.execute('SELECT 1').fetchone(), (1,))

    def test_worker_copy_is_not_replaced_during_a_render(self):
        product, source = self.product('one')
        self.approve(product, source)
        root = self.worker(product)
        (root/'input/metrics').mkdir()
        extensions.remove(product)
        with (root/'input/metrics/production.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                self.worker(product)
            self.assertIn('next metrics command', errors.getvalue())
            self.assertTrue((root/'.local/renderers/shared/shots.py').is_file())
        self.worker(product)
        self.assertFalse((root/'.local/renderers/shared').exists())

    def test_remove_command_revokes_the_worker_at_once(self):
        product, source = self.product('one')
        self.approve(product, source)
        root = self.worker(product)
        with patch.object(schedule, 'runtime', return_value=root), contextlib.redirect_stdout(io.StringIO()):
            extensions.main([str(product), 'remove'])
        self.assertFalse((root/'.local/renderers/shared').exists())

    def test_revoked_renderer_is_removed_from_the_worker(self):
        product, source = self.product('one')
        self.approve(product, source)
        root = self.worker(product)
        extensions.remove(product)
        self.worker(product)
        self.assertFalse((root/'.local/renderers/shared').exists())


if __name__ == '__main__':
    unittest.main()
