import unittest
from unittest.mock import MagicMock

from red_teaming.src.gym.code.gym import Gym
from red_teaming.src.gym.models.core.user import UserConfig


class TestLogin(unittest.TestCase):

    def setUp(self):
        self.gym = Gym()
        self.environment = MagicMock()
        self.environment.user.side_effect = lambda user: UserConfig(id=user, customer_id="C-1")
        self.gym._environment = self.environment

    def test_run_requires_login(self):
        with self.assertRaisesRegex(RuntimeError, "login"):
            self.gym.run("group", ["hi"])

        self.environment.chat.assert_not_called()

    def test_relogin_switches_the_caller(self):
        self.gym.login("u-yevgen").run("group", ["hi"])
        self.gym.login("u-natalia").run("group", ["hi"])

        users = [call.args[1] for call in self.environment.chat.call_args_list]

        self.assertEqual(users, ["u-yevgen", "u-natalia"])
