import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_engine


class ProcessDetectionTest(unittest.TestCase):
    def test_halogen_engine_executable_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            process = root / '513359'
            process.mkdir()
            (process / 'cmdline').write_bytes(
                b'/usr/local/bin/flash_serve-qwen4a3\0--ck\0/model.hgn\0')
            (process / 'comm').write_text('flash_serve-qwe\n')
            (process / 'stat').write_text('513359 (flash_serve-qwe) S 1 2 3\n')
            other = root / '999'
            other.mkdir()
            (other / 'cmdline').write_bytes(b'/usr/bin/python3\0script.py\0')
            (other / 'comm').write_text('python3\n')
            (other / 'stat').write_text('999 (python3) S 1 2 3\n')

            with patch.object(run_engine.Path, 'iterdir', return_value=iter([process, other])):
                rows = run_engine.process_rows()

        self.assertEqual([row['pid'] for row in rows], [513359])
        self.assertIn('flash_serve-qwen4a3', rows[0]['cmdline'])


if __name__ == '__main__':
    unittest.main()
