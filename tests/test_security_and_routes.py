import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SecurityAndRoutesRegressionTests(unittest.TestCase):
    def test_no_hardcoded_secrets_in_config(self):
        src = (ROOT / "config.py").read_text(encoding="utf-8")
        self.assertNotIn("240810", src)
        self.assertNotIn("gateway_secret_token_123", src)

    def test_no_hardcoded_gemini_key_and_os_imported_in_video_processor(self):
        src = (ROOT / "services" / "video_processor.py").read_text(encoding="utf-8")
        self.assertNotIn("AIzaSy", src)
        tree = ast.parse(src)
        imported_modules = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        self.assertIn("os", imported_modules)
        self.assertIn("httpx", imported_modules)

    def test_dead_unauthenticated_api_jobs_removed(self):
        self.assertFalse((ROOT / "api" / "jobs.py").exists())

    def test_jobs_router_uses_ownership_check_and_valid_reprocess_fields(self):
        src = (ROOT / "api" / "routers" / "jobs.py").read_text(encoding="utf-8")
        self.assertIn("async def _get_owned_job(", src)
        self.assertEqual(src.count("await _get_owned_job("), 5)
        self.assertNotIn("job.publish_results =", src)
        self.assertNotIn("job.caption =", src)
        self.assertIn('job.platform_post_ids = "[]"', src)
        self.assertIn("job.generated_caption = None", src)

    def test_compliance_uses_emailstr(self):
        src = (ROOT / "api" / "routers" / "compliance.py").read_text(encoding="utf-8")
        self.assertIn("claimant_email: EmailStr", src)

    def test_docker_compose_local_mounts_video_tmp_on_api(self):
        src = (ROOT / "docker-compose.local.yml").read_text(encoding="utf-8")
        api_section = src.split("worker:")[0]
        self.assertIn("video_tmp:/tmp/videos", api_section)


if __name__ == "__main__":
    unittest.main()
