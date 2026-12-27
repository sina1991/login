import unittest
from install_013_control import units, DROP, HANDLER, SOCK, WORKER


class ControlInstall(unittest.TestCase):
    def test_private_socket_fixed_worker_and_scope(self):
        values=units()
        self.assertIn(b'SocketMode=0600',values[SOCK])
        self.assertIn(b'DirectoryMode=0700',values[SOCK])
        self.assertIn(b'BindReadOnlyPaths=',values[DROP])
        self.assertIn(b'worker',values[WORKER])
        self.assertNotIn(b'--machine engine',b'\n'.join(values.values()))
        self.assertIn(b'StandardInput=socket',values[HANDLER])
