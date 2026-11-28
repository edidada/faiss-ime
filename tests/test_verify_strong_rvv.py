import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from collect_strong_rvv import save
from strong_rvv_fixture import artifact_directory
from verify_strong_manifest import check_test_commands, build_identity, EXECUTABLES


class VerificationTests(unittest.TestCase):
    def test_reject_old_evidence_for_different_build(self):
        with artifact_directory() as root:
            save(root/'scalar.json', dict(status='ok', returncode=0, signal=None,
                command=['/old/build/test_kernel_correctness']))
            with self.assertRaisesRegex(ValueError, 'test command identity'):
                check_test_commands(root, root/'new-build')

    def test_build_identity_changes_when_any_test_binary_changes(self):
        with artifact_directory() as root:
            for name in (*EXECUTABLES, 'compile_commands.json', 'CMakeCache.txt'):
                (root/name).write_text('fixture-only', encoding='utf-8')
            objects = root/'CMakeFiles/vector_ime_kernels.dir/src'
            objects.mkdir(parents=True)
            (objects/'rvv_stock.cpp.o').write_text('fixture-object', encoding='utf-8')
            before = build_identity(root, 'test-source')
            (root/'test_strong_rvv').write_text('changed-test', encoding='utf-8')
            self.assertNotEqual(build_identity(root, 'test-source'), before)
            self.assertEqual(build_identity(root, 'test-source')['binary_sha256'], before['binary_sha256'])
            self.assertNotEqual(build_identity(root, 'other-source'), before)


if __name__ == '__main__':
    unittest.main()
