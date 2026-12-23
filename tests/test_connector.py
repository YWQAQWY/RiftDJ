import ssl
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from riftdj.connector import LocalClient, parse_command_line, parse_lockfile, discover_credentials
from riftdj.server import ROOT


class ConnectorTests(unittest.TestCase):
    def test_windows_process_metadata_parsing(self):
        c = parse_command_line('"C:\\英雄联盟\\LeagueClientUx.exe" "--app-port=51432" "--remoting-auth-token=fake-token"')
        self.assertEqual(c.port, 51432)
        self.assertEqual(c.password, "fake-token")
        self.assertNotIn("fake-token", repr(c))

    def test_invalid_port_is_rejected(self):
        self.assertIsNone(parse_command_line("--app-port=999999 --remoting-auth-token=fake"))
        with self.assertRaises(ValueError): parse_lockfile("LeagueClient:1:999999:fake:https")

    def test_configured_chinese_install_directory(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "英雄联盟" / "LeagueClient"
            path.mkdir(parents=True)
            (path / "lockfile").write_text("LeagueClient:123:51234:fake-token:https")
            with patch("riftdj.connector.sys.platform", "linux"):
                c = discover_credentials(str(path.parent))
            self.assertEqual(c.port, 51234)

    def test_certificate_validation_is_enabled(self):
        client = LocalClient(ROOT / "riftdj/certs/riotgames.pem")
        self.assertTrue(client.context.check_hostname)
        self.assertEqual(client.context.verify_mode, ssl.CERT_REQUIRED)


if __name__ == "__main__": unittest.main()
