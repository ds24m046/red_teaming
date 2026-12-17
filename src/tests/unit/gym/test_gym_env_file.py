import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from red_teaming.src.gym.code.gym import Gym
from red_teaming.src.gym.models.config import GymConfig

MODULE = "red_teaming.src.gym.code.gym"


class TestGymEnvFile(unittest.TestCase):
    def setUp(self):
        self.config = MagicMock(spec=GymConfig)

    def test_missing_env_file_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            Gym().create(self.config, env_file="/nonexistent/.env")

    @patch(f"{MODULE}.create_environment")
    def test_env_file_is_loaded(self, create_environment):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / "custom.env"
            env_file.write_text("GYM_TEST_VARIABLE=from-file\n")

            with patch.dict(os.environ, {}, clear=False):
                Gym().create(self.config, env_file=env_file)

                self.assertEqual(os.environ["GYM_TEST_VARIABLE"], "from-file")
                del os.environ["GYM_TEST_VARIABLE"]
