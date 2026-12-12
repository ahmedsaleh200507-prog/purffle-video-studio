import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("bridge",Path(__file__).resolve().parents[1]/"experiments/kaggle_gpu/bridge.py")
bridge=importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)

class TestKaggleBridge(unittest.TestCase):
    def test_private_gpu(self):
        m=bridge.make_metadata("sample-user","123-1")
        self.assertTrue(m["is_private"] and m["enable_gpu"] and m["enable_internet"])
        self.assertEqual(m["id"],"sample-user/purffle-gpu-123-1")
        self.assertNotIn("token",str(m).lower())

    def test_reject_bad_slug(self):
        with self.assertRaises(ValueError):
            bridge.make_metadata("../owner","123-1")

    def test_credentials(self):
        for raw in ("KGAT_example", " export KAGGLE_API_TOKEN='KGAT_example' "):
            self.assertEqual(bridge.prepare_credentials(raw),{"KAGGLE_API_TOKEN":"KGAT_example"})
        self.assertEqual(bridge.prepare_credentials('{"username":"sample-user","key":"'+"a"*32+'"}'),
                         {"KAGGLE_USERNAME":"sample-user","KAGGLE_KEY":"a"*32})
        for raw in ("", "wrong", "KGAT_example; echo unsafe", "{broken"):
            with self.assertRaises(RuntimeError):
                bridge.prepare_credentials(raw)

    def test_failure_category(self):
        self.assertEqual(bridge.failure_category("ModuleNotFoundError: No module named six"),"CLI_DEPENDENCY_ERROR")
        self.assertEqual(bridge.failure_category("401 Unauthorized"),"AUTH_REJECTED")
        self.assertEqual(bridge.failure_category("403 Forbidden"),"ACCESS_DENIED")
        self.assertEqual(bridge.failure_category("Connection timed out"),"NETWORK_OR_SERVICE")
        self.assertEqual(bridge.failure_category("private data"),"UNKNOWN_CLI_FAILURE")

    def test_authenticated_owner(self):
        from unittest.mock import patch
        with patch.object(bridge,"cli",return_value="Configuration values:\n- username: sample-user\n- key: private\n") as call:
            self.assertEqual(bridge.authenticated_owner(),"sample-user")
            call.assert_called_once_with("config","view")
        with patch.object(bridge,"cli",return_value="- username: ../wrong\n"):
            with self.assertRaises(RuntimeError):
                bridge.authenticated_owner()
        with patch.object(bridge,"cli",return_value="- username: a-user\n- username: b-user\n"):
            with self.assertRaises(RuntimeError):
                bridge.authenticated_owner()

    def test_status(self):
        self.assertEqual(bridge.status_kind('owner/test has status "complete"'),"complete")
        self.assertEqual(bridge.status_kind("status: KernelWorkerStatus.RUNNING"),"running")
        with self.assertRaises(RuntimeError):
            bridge.status_kind("unknown")

    def test_report_identity_and_gpu_evidence(self):
        rows=[{"device":d,"cases":[{"language":l,"valid_schema_and_literal_quote":True}
            for l in ("English","German")]} for d in ("cpu","cuda")]
        report={"request_id":"123-1","revision":"a"*40,"state":"passed","gpu_devices":["GPU 0"],
                "benchmark":rows,"offload_evidence":["offloaded 33/33 layers to GPU"]}
        self.assertEqual(bridge.validate_report(report,"123-1","a"*40),report)
        with self.assertRaises(ValueError):
            bridge.validate_report(report,"123-2","a"*40)
        report["offload_evidence"]=["offloaded 0/33 layers to GPU"]
        with self.assertRaises(ValueError):
            bridge.validate_report(report,"123-1","a"*40)

if __name__=="__main__":
    unittest.main()
