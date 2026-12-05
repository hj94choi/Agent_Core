"""Exercise existing planner + discovery + new inventory with actual local venvs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import venv
from environment_discovery import discover_prepared
from environment_plan import Candidate, Runtime, plan
from environment_inventory import compare_pins


class ComposedTests(unittest.TestCase):
    def test_actual_distinct_local_roots_and_host_observation(self):
        modules = str(Path(__file__).resolve().parent)
        script = ('import sys,json; sys.path.insert(0,' + repr(modules) + '); '
                  'from dataclasses import asdict; from environment_plan import current_runtime; '
                  'from environment_inventory import current_venv_pins; '
                  'print(json.dumps([asdict(current_runtime()), current_venv_pins()]))')
        project, inputs = 'a'*64, 'b'*64
        # Empty independently declared inventory: venv without pip or packages.
        expected = compare_pins([], [])
        observations = []
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(2):
                root = Path(tmp).resolve()/f'project copy {i}'
                root.mkdir()
                venv.EnvBuilder(with_pip=False, symlinks=False).create(root/'local')
                found = discover_prepared(root, fixed=('local',), windows=sys.platform=='win32')
                self.assertEqual(len(found.candidates), 1)
                result = subprocess.run([str(found.candidates[0]), '-I', '-B', '-c', script],
                                        capture_output=True, text=True, check=True, timeout=10)
                identity, rows = json.loads(result.stdout)
                identity['version'] = tuple(identity['version'])
                runtime = Runtime(**identity)
                observed = compare_pins([], rows)
                candidate = Candidate('local', f'fixture-{i}', runtime, project, inputs, observed, 'PREPARED')
                opts = dict(project_sha256=project, inputs_sha256=inputs, expected_inventory={runtime: expected},
                            compatible=lambda r: r == runtime, candidates=[candidate])
                decision = plan(host=f'fixture-{i}', **opts)
                self.assertEqual((decision.status, decision.execution, decision.authority),
                                 ('REUSE_CANDIDATE','NOT_RUN','UNVERIFIED'))
                self.assertEqual(plan(host=f'fixture-{1-i}', **opts).reason, 'OBSERVATION_HOST_MISMATCH')
                self.assertEqual(plan(host=f'fixture-{i}', **dict(opts, inputs_sha256='c'*64)).status, 'BLOCKED')
                observations.append((runtime, observed))
        self.assertEqual(observations[0], observations[1])


if __name__ == '__main__':
    unittest.main()
