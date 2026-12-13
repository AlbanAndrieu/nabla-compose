"""Offline contracts for the TrueNAS generic LiteLLM catalogue.

No runtime access, secret material, model inference or third-party services.
"""
import re
import unittest
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "apps/litellm/config.yaml"
SOURCE = CONFIG.read_text(encoding="utf-8")


def active_models():
    parts = re.split(r"(?m)^  - model_name: ", SOURCE)
    for part in parts[1:]:
        name, _, body = part.partition("\n")
        yield name.split("#", 1)[0].strip(), body.split("\nmcp_servers:", 1)[0]


class TrueNASGenericLiteLLMTests(unittest.TestCase):
    def test_forbidden_private_deployment_material_is_absent(self):
        # Exclusion applies to aliases, comments, endpoints and secret names.
        fragments = ("jm-", "jm_", "jusai", "jusmundi", "jm-dataai")
        for forbidden in fragments:
            self.assertNotIn(forbidden, SOURCE.lower())

    def test_generic_models_align_with_gpu_workstation(self):
        routes = dict(active_models())
        self.assertEqual(len(routes), len(set(routes)))
        gpu = {name for name, body in routes.items() if "172.17.0.57:11434" in body and name != "embedding-local"}
        self.assertEqual(gpu, {"bonsai", "bonsai-think", "rr-json", "bonsai-uncensored", "qwen-abliterated", "legal-local", "uncensored"})
        # The 6 GB GPU holds one chat model: another model or num_ctx reloads it,
        # so the occasional ones unload at once and hand the GPU back to bonsai.
        for name in {"bonsai-uncensored", "qwen-abliterated", "legal-local", "uncensored"}:
            with self.subTest(occasional_gpu_route=name):
                self.assertIn("keep_alive: 0", routes[name])
        for name in gpu - {"bonsai-uncensored", "qwen-abliterated", "legal-local", "uncensored"}:
            with self.subTest(gpu_route=name):
                self.assertIn("model: ollama_chat/bonsai-2:9b", routes[name])
                self.assertIn("num_ctx: 32768", routes[name])
        self.assertIn("think: false", routes["bonsai"])
        self.assertIn("think: true", routes["bonsai-think"])
        self.assertIn("default_fallbacks: [\"bonsai\"]", SOURCE)

    def test_private_bonsai_alias_is_opt_in(self):
        import json
        routes = dict(active_models())
        route = routes["bonsai-uncensored"]
        self.assertIn("ollama_chat/eriktonon/bonsai-2-uncensored:9b", route)
        self.assertIn("num_ctx: 8192", route)
        self.assertIn("keep_alive: 0", route)
        self.assertIn("supports_function_calling: false", route)
        self.assertIn('- { "bonsai-uncensored": [] }', SOURCE)
        self.assertEqual(SOURCE.count('"bonsai-uncensored"'), 1)
        self.assertNotIn("bonsai-uncensored", routes["auto"])
        keys = json.loads((CONFIG.parents[2] / "config/litellm/app-keys.json").read_text())
        for key in keys["keys"]:
            self.assertNotIn("bonsai-uncensored", key["models"])
            self.assertNotIn("qwen-abliterated", key["models"])
        self.assertIn("ollama_chat/huihui_ai/qwen3.5-abliterated:4b", routes["qwen-abliterated"])
        self.assertIn("num_ctx: 6144", routes["qwen-abliterated"])
        self.assertIn('- { "qwen-abliterated": [] }', SOURCE)
        self.assertNotIn("qwen-abliterated", routes["auto"])

    def test_critical_existing_routes_are_preserved(self):
        routes = dict(active_models())
        self.assertIn("embedding", routes)
        self.assertIn("model: openai/embedding", routes["embedding"])
        self.assertIn("LITELLM_WORKSTATION_API_BASE", routes["embedding"])
        self.assertIn("embedding-local", routes)
        self.assertIn("172.17.0.57:11434", routes["embedding-local"])
        self.assertIn("ollama/nomic-embed-text", routes["embedding-local"])
        for alias in ("workstation-qwen", "fastapi-qwen",
                      "hermes-opus-5-5", "hermes-opus-5",
                      "hermes-opus-4-8", "hermes-openai"):
            self.assertIn(alias, routes)

    def test_no_unsupported_fallbacks_or_retry_amplification(self):
        models = {name for name, _ in active_models()}
        section = SOURCE.split("\nlitellm_settings:", 1)[1].split(
            "\nrouter_settings:", 1)[0]
        fallback = section.split("  fallbacks:", 1)[1].split(
            "  default_fallbacks:", 1)[0]
        refs = re.findall(r'"([A-Za-z0-9_.-]+)"', fallback)
        for name in refs:
            self.assertIn(name, models)
        self.assertIn("num_retries: 1", section)
        self.assertIn("routing_strategy: least-busy", SOURCE)
        self.assertIn("enable_pre_call_checks: true", SOURCE)
        self.assertNotIn("num_retries: 5", SOURCE)

    def test_workstation_only_and_auto_router_stay_local(self):
        routes = dict(active_models())
        self.assertNotIn("qwen-cpu", routes)
        self.assertNotIn("172.17.0.24:30068", SOURCE)
        for name in ("bonsai", "bonsai-think", "rr-json", "embedding",
                     "embedding-local", "text-embedding-3-large",
                     "text-embedding-ada-002", "workstation-qwen"):
            self.assertIn('- { "%s": [] }' % name, SOURCE)
        ollama = (CONFIG.parents[1] / "ollama/compose.yml").read_text(encoding="utf-8")
        self.assertIn('restart: "no"', ollama)
        catalog = (CONFIG.parents[1] / "ollama/catalog-info.yaml").read_text(encoding="utf-8")
        self.assertIn("albandrieu.com/operational-state: disabled", catalog)
        manifest = (CONFIG.parents[2] / "config/truenas/custom-apps.yml").read_text(encoding="utf-8")
        self.assertRegex(manifest, r"(?m)^  - name: ollama\n    include:\n      - apps/ollama/compose.yml\n    state: stopped$")
        # Simple prompts stay free and local; only harder tiers use the paid mini model.
        self.assertIn("model: auto_router/complexity_router", routes["auto"])
        tiers = dict(re.findall(r"(?m)^          ([A-Z]+): (\S+)$", routes["auto"]))
        self.assertEqual(tiers["SIMPLE"], "bonsai")
        self.assertEqual(set(tiers.values()), {"bonsai", "gpt-4.1-mini"})
        # The paid tier degrades to local models, also on provider content filters.
        self.assertEqual(SOURCE.count('- { "gpt-4.1-mini": ["bonsai"] }'), 2)
        self.assertIn("content_policy_fallbacks:", SOURCE)

    def test_langfuse_logged_once(self):
        section = SOURCE.split("\nlitellm_settings:", 1)[1].split("\nrouter_settings:", 1)[0]
        self.assertIn("    - langfuse_otel", section)
        self.assertNotIn("success_callback", section)
        self.assertNotIn("failure_callback", section)

    def test_optional_paid_generic_providers_not_active(self):
        routes = dict(active_models())
        for alias in ("gpt-image", "claude-3-5-sonnet-20241022", "deepseek-chat"):
            self.assertNotIn(alias, routes)


    def test_bonsai_rename_keeps_hidden_qwen_aliases_and_prices_claude(self):
        """05/12: routes named after bonsai-2:9b; old names stay callable, Claude spend is priced."""
        self.assertIn("    qwen: { model: bonsai, hidden: true }", SOURCE)
        self.assertIn("    qwen-think: { model: bonsai-think, hidden: true }", SOURCE)
        self.assertNotIn("  - model_name: qwen\n", SOURCE)
        routes = dict(re.findall(r"  - model_name: (\S+)\n((?:    .*\n|\s*\n)*)", SOURCE))
        for name, price in (("claude-sonnet-5-5", "input_cost_per_token: 2.0e-06"),
                            ("hermes-opus-5-5", "input_cost_per_token: 4.0e-06")):
            self.assertIn(price, routes[name])


if __name__ == "__main__":
    unittest.main()
