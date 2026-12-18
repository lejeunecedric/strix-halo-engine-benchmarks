import unittest

import validate_generated_rust
import validate_repaired_rust


def rows(header='key_bits,round,elapsed_ms'):
    lines = [header]
    for bits in (1024, 2048, 4096):
        for round_number in range(1, 8):
            lines.append(f'{bits},{round_number},10.0')
        lines.append(f'{bits},summary,,10.0,10.0,10.0,10.0')
    return '\n'.join(lines) + '\n'


class QualityValidatorTests(unittest.TestCase):
    def test_repaired_validator_accepts_all_21_csv_rounds(self):
        result = validate_repaired_rust.validate_output(rows())
        self.assertEqual(result['sample_rows'], 21)
        self.assertEqual(result['missing_rounds'], [])
        self.assertEqual(result['unexpected_rounds'], [])
        self.assertTrue(result['complete_21_rounds'])

    def test_generated_validator_accepts_all_21_csv_rounds(self):
        result = validate_generated_rust.validate_output(rows())
        self.assertEqual(result['sample_rows'], 21)
        self.assertEqual(result['missing_rounds'], [])
        self.assertEqual(result['unexpected_rounds'], [])
        self.assertTrue(result['complete_21_rounds'])


if __name__ == '__main__':
    unittest.main()
