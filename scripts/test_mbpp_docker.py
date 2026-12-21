"""Run with python -m unittest scripts.test_mbpp_docker. No Docker required."""

import json
import subprocess
import unittest
from unittest.mock import patch

from src.tools import mbpp


class DockerTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.run = self.enter_mock("subprocess.run")
        self.cached = subprocess.CompletedProcess([], 0, "image-id\n")
        self.empty = subprocess.CompletedProcess([], 0, "")
        self.passed = subprocess.CompletedProcess([], 0, '[["PASS", "assert True"]]')

    def enter_mock(self, name):
        mock = patch("src.tools.mbpp." + name)
        self.addCleanup(mock.stop)
        return mock.start()

    def test_cached_image_skips_download(self):
        self.run.side_effect = [self.cached, self.passed]
        result = mbpp.run_mbpp_tests("pass", ["assert True"])
        self.assertTrue(json.loads(result)["success"])
        lookup, run = self.run.call_args_list
        self.assertEqual(lookup.kwargs["timeout"], 5)
        self.assertIn("--pull=never", run.args[0])
        self.assertEqual(run.kwargs["timeout"], 10)

    def test_download_has_separate_timeout(self):
        self.run.side_effect = [self.empty, self.empty, self.passed]
        mbpp.run_mbpp_tests("pass", ["assert True"])
        _, pull, run = self.run.call_args_list
        self.assertEqual(pull.args[0], ["docker", "pull", mbpp.DOCKER_IMAGE])
        self.assertEqual(pull.kwargs["timeout"], 60)
        self.assertEqual(run.kwargs["timeout"], 10)

    def test_download_timeout_skips_tests(self):
        self.run.side_effect = [self.empty, subprocess.TimeoutExpired(
            ["docker", "pull", mbpp.DOCKER_IMAGE], 60)]
        result = mbpp.run_mbpp_tests("pass", ["assert True"])
        self.assertIn("image download timed out", result)
        self.assertEqual(self.run.call_count, 2)

    def test_deadline_rechecked_after_download(self):
        self.enter_mock("perf_counter").side_effect = [100, 101, 119]
        self.run.side_effect = [self.empty, self.empty]
        result = mbpp.run_mbpp_tests("pass", ["assert True"], deadline=119)
        self.assertEqual(self.run.call_args.kwargs["timeout"], 18)
        self.assertIn("time budget exhausted", result)

    def test_lookup_failure_does_not_trigger_pull(self):
        self.run.side_effect = subprocess.CalledProcessError(
            1, ["docker", "image", "ls"], stderr="daemon unavailable")
        result = mbpp.run_mbpp_tests("pass", ["assert True"])
        self.assertIn("daemon unavailable", result)
        self.run.assert_called_once()

    def test_execution_timeout_removes_container(self):
        self.run.side_effect = [self.cached, subprocess.TimeoutExpired(
            ["docker", "run"], 10), self.empty]
        result = mbpp.run_mbpp_tests("pass", ["assert True"])
        self.assertIn("test execution timed out", result)
        _, run, cleanup = self.run.call_args_list
        name = run.args[0][run.args[0].index("--name") + 1]
        self.assertEqual(cleanup.args[0], ["docker", "rm", "-f", name])
