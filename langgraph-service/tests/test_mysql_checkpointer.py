import inspect
import unittest


from lib.mysql_checkpointer import AgentDBCheckpointer


class TestAgentDBCheckpointer(unittest.TestCase):
    def test_get_next_version_is_sync_value(self):
        checkpointer = AgentDBCheckpointer()

        version = checkpointer.get_next_version(None, None)

        self.assertEqual(version, 1)
        self.assertFalse(inspect.iscoroutine(version))

    def test_get_next_version_increments_numeric_versions(self):
        checkpointer = AgentDBCheckpointer()

        self.assertEqual(checkpointer.get_next_version(1, None), 2)

    def test_get_next_version_rejects_string_versions(self):
        checkpointer = AgentDBCheckpointer()

        with self.assertRaises(NotImplementedError):
            checkpointer.get_next_version("1", None)


if __name__ == "__main__":
    unittest.main()
