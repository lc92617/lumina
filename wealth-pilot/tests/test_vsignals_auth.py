import unittest
from unittest.mock import patch
from vsignals_client import VSignalsClient


class VSignalsAuthTests(unittest.TestCase):
    def test_background_service_never_prompts(self):
        with patch('vsignals_client.sys.stdin') as stdin, patch('builtins.input') as prompt:
            stdin.isatty.return_value = False
            with self.assertRaisesRegex(RuntimeError, 'VSIGNALS_ACCOUNT'):
                VSignalsClient().prompt_and_save_credentials()
            prompt.assert_not_called()

    def test_environment_credentials_support_renewal(self):
        with patch.dict('os.environ', {'VSIGNALS_ACCOUNT': 'test-account', 'VSIGNALS_PASSWORD': 'test-password'}):
            self.assertEqual(VSignalsClient().load_credentials(),
                             {'account': 'test-account', 'password': 'test-password'})
