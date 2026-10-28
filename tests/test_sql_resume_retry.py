import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "services"))
from treasury_services import azure_clients  # noqa: E402


class SqlResumeRetryTests(unittest.TestCase):
    def test_retries_while_serverless_database_resumes(self):
        resuming = RuntimeError("Database 'x' is not currently available (40613)")
        with mock.patch.object(azure_clients, "credential"), mock.patch.object(azure_clients.time, "sleep") as sleep, mock.patch.object(
            azure_clients.mssql_python, "connect", side_effect=[resuming, resuming, "conn"]
        ) as connect:
            self.assertEqual(azure_clients.sql_connect("srv", "db"), "conn")
        self.assertEqual(connect.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_other_errors_are_not_retried(self):
        with mock.patch.object(azure_clients, "credential"), mock.patch.object(azure_clients.time, "sleep"), mock.patch.object(
            azure_clients.mssql_python, "connect", side_effect=RuntimeError("login failed")
        ) as connect:
            with self.assertRaises(RuntimeError):
                azure_clients.sql_connect("srv", "db")
        self.assertEqual(connect.call_count, 1)


if __name__ == "__main__":
    unittest.main()
