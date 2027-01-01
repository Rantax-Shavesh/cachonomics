"""Tests for pricing resolution and override files."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from cachonomics.model import Usage
from cachonomics.pricing import DEFAULT_PRICES, Price, Pricing


class PricingTest(unittest.TestCase):
    def test_current_generation_opus_pricing(self) -> None:
        pricing = Pricing()
        expected = (5.0, 25.0, 0.5, 6.25, 10.0)
        for model in (
            "claude-opus-4-5-20251101",
            "claude-opus-4-6-20260101",
            "claude-opus-4-7-20260401",
            "claude-opus-4-8-20260801",
            "claude-opus-5-20260601",
        ):
            price = pricing.price_for(model)
            self.assertIsNotNone(price, model)
            assert price is not None
            actual = (
                price.input,
                price.output,
                price.cache_read,
                price.cache_write_5m,
                price.cache_write_1h,
            )
            self.assertEqual(actual, expected, model)

    def test_opus_5_5_family_is_cheaper_and_reads_at_half_rate(self) -> None:
        price = Pricing().price_for("claude-opus-5-5-20261001")
        self.assertIsNotNone(price)
        assert price is not None
        self.assertEqual(
            (
                price.input,
                price.output,
                price.cache_read,
                price.cache_write_5m,
                price.cache_write_1h,
            ),
            (4.0, 20.0, 0.2, 5.0, 8.0),
        )

    def test_sonnet_5_family_pricing(self) -> None:
        pricing = Pricing()
        five = pricing.price_for("claude-sonnet-5-20260201")
        five_five = pricing.price_for("claude-sonnet-5-5-20261101")
        self.assertIsNotNone(five)
        self.assertIsNotNone(five_five)
        assert five is not None and five_five is not None
        self.assertEqual((five.input, five.output), (2.0, 10.0))
        self.assertEqual(five.cache_read, 0.2)
        self.assertEqual((five_five.input, five_five.output), (2.0, 10.0))
        self.assertEqual(five_five.cache_read, 0.1)

    def test_older_generations_keep_their_fallback_prices(self) -> None:
        pricing = Pricing()
        self.assertEqual(pricing.price_for("claude-opus-4-1-20250805"), DEFAULT_PRICES["opus"])
        self.assertEqual(pricing.price_for("claude-opus-4-20250514"), DEFAULT_PRICES["opus"])
        self.assertEqual(
            pricing.price_for("claude-sonnet-4-5-20250929"), DEFAULT_PRICES["sonnet"]
        )
        self.assertEqual(
            pricing.price_for("claude-haiku-4-5-20251001"), DEFAULT_PRICES["haiku"]
        )

    def test_gemini_3_generation_pricing(self) -> None:
        pricing = Pricing()
        # Snapshot 2026-12-30, https://aistudio.google.com/docs/pricing (paid
        # standard tier); 3.8/3.6 Flash refreshed 2027-01-01 to the scheduled
        # post-introductory rates. Gemini implicit caching: reads at the cache
        # rate, writes free.
        cases = (
            ("gemini-3.8-flash", (1.5, 7.5, 0.15, 0.0, 0.0)),
            ("gemini-3.6-flash", (1.5, 7.5, 0.15, 0.0, 0.0)),
            ("gemini-3.5-flash-lite", (0.3, 2.5, 0.03, 0.0, 0.0)),
            ("models/gemini-3.5-flash-lite", (0.3, 2.5, 0.03, 0.0, 0.0)),
            ("gemini-3.1-pro", (2.0, 12.0, 0.2, 0.0, 0.0)),
            ("gemini-3.1-pro-preview-customtools", (2.0, 12.0, 0.2, 0.0, 0.0)),
            ("gemini-3-pro-preview", (2.0, 12.0, 0.2, 0.0, 0.0)),
            ("gemini-3-flash", (0.5, 3.0, 0.05, 0.0, 0.0)),
            ("gemini-3-flash-preview", (0.5, 3.0, 0.05, 0.0, 0.0)),
        )
        for model, expected in cases:
            price = pricing.price_for(model)
            self.assertIsNotNone(price, model)
            assert price is not None
            actual = (
                price.input,
                price.output,
                price.cache_read,
                price.cache_write_5m,
                price.cache_write_1h,
            )
            self.assertEqual(actual, expected, model)

    def test_gemini_flash_and_pro_entries_do_not_cross_match(self) -> None:
        pricing = Pricing()
        # "gemini-3.8-flash" must not fall through to the older "gemini-3-flash"
        # entry, and unlisted generations stay unpriced instead of invented.
        flash_38 = pricing.price_for("gemini-3.8-flash")
        flash_3 = pricing.price_for("gemini-3-flash")
        self.assertIsNotNone(flash_38)
        self.assertIsNotNone(flash_3)
        assert flash_38 is not None and flash_3 is not None
        self.assertEqual(flash_38.input, 1.5)
        self.assertEqual(flash_3.input, 0.5)
        self.assertIsNone(pricing.price_for("gemini-2.5-flash"))
        self.assertIsNone(pricing.price_for("gemini-1.5-pro"))

    def test_opencode_deepseek_and_openrouter_pricing(self) -> None:
        pricing = Pricing()
        # Snapshot 2026-12-31: models.dev/pi.dev (OpenCode Zen), api-docs.deepseek.com
        # (off-peak direct rates), openrouter.ai listed routing price (glm-5.3-flash).
        cases = (
            ("opencode/subq-savant-1.4-free", (0.0, 0.0, 0.0, 0.0, 0.0)),
            ("opencode/subq-savant-1.4", (0.1, 0.5, 0.01, 0.0, 0.0)),
            ("opencode/deepseek-v4.1-flash-free", (0.0, 0.0, 0.0, 0.0, 0.0)),
            ("openrouter/deepseek/deepseek-v4.1-flash-1214", (0.15, 0.6, 0.003, 0.0, 0.0)),
            ("deepseek-flash", (0.15, 0.6, 0.003, 0.0, 0.0)),
            ("openrouter/z-ai/glm-5.3-flash", (0.075, 0.25, 0.015, 0.0, 0.0)),
            ("google/gemini-helium", (1.5, 7.5, 0.075, 0.0, 0.0)),
            ("google/gemini-4-hydrogen", (1.5, 7.5, 0.075, 0.0, 0.0)),
            ("google/gemini-3.1-flash-lite", (0.25, 1.5, 0.025, 0.0, 0.0)),
            ("google/gemini-4-carbon", (4.0, 20.0, 0.2, 0.0, 0.0)),
            ("google/gemini-4-neon", (3.0, 15.0, 0.15, 0.0, 0.0)),
            ("deepseek-v4-pro", (0.66, 1.98, 0.022, 0.0, 0.0)),
            ("opencode/subq-savant-1.5", (0.1, 0.5, 0.01, 0.0, 0.0)),
            ("nvidia/moonshotai/kimi-k3.1-pro", (2.0, 10.0, 0.2, 0.0, 0.0)),
            ("kimi-k3.1-pro-highspeed", (4.0, 20.0, 0.2, 0.0, 0.0)),
        )
        for model, expected in cases:
            price = pricing.price_for(model)
            self.assertIsNotNone(price, model)
            assert price is not None
            actual = (
                price.input,
                price.output,
                price.cache_read,
                price.cache_write_5m,
                price.cache_write_1h,
            )
            self.assertEqual(actual, expected, model)

    def test_free_variant_beats_its_paid_sibling(self) -> None:
        pricing = Pricing()
        free = pricing.price_for("opencode/subq-savant-1.4-free")
        paid = pricing.price_for("opencode/subq-savant-1.4")
        self.assertIsNotNone(free)
        self.assertIsNotNone(paid)
        assert free is not None and paid is not None
        self.assertEqual(free.input, 0.0)
        self.assertEqual(paid.input, 0.1)
        free_ds = pricing.price_for("opencode/deepseek-v4.1-flash-free")
        self.assertIsNotNone(free_ds)
        assert free_ds is not None
        self.assertEqual(free_ds.output, 0.0)

    def test_deepseek_pro_and_flash_entries_do_not_cross_match(self) -> None:
        pricing = Pricing()
        pro = pricing.price_for("deepseek-v4-pro")
        flash = pricing.price_for("deepseek-v4.1-flash")
        self.assertIsNotNone(pro)
        self.assertIsNotNone(flash)
        assert pro is not None and flash is not None
        self.assertEqual(pro.input, 0.66)
        self.assertEqual(flash.input, 0.15)
        self.assertIsNone(pricing.price_for("deepseek-v4"))

    def test_similar_model_ids_do_not_cross_match(self) -> None:
        pricing = Pricing()
        # The -highspeed variant must win over the pro entry it contains, and
        # subq-savant-1.5 must not resolve through the 1.4 or 1.4-free keys.
        highspeed = pricing.price_for("kimi-k3.1-pro-highspeed")
        pro = pricing.price_for("kimi-k3.1-pro")
        self.assertIsNotNone(highspeed)
        self.assertIsNotNone(pro)
        assert highspeed is not None and pro is not None
        self.assertEqual(highspeed.input, 4.0)
        self.assertEqual(pro.input, 2.0)
        savant_15 = pricing.price_for("opencode/subq-savant-1.5")
        savant_14_free = pricing.price_for("opencode/subq-savant-1.4-free")
        self.assertIsNotNone(savant_15)
        self.assertIsNotNone(savant_14_free)
        assert savant_15 is not None and savant_14_free is not None
        self.assertEqual(savant_15.input, 0.1)
        self.assertEqual(savant_14_free.input, 0.0)

    def test_openai_pricing_table(self) -> None:
        pricing = Pricing()
        # Snapshot 2027-01-01 from the official pricing page
        # (developers.openai.com/api/docs/pricing.md), standard short-context.
        cases = (
            ("gpt-6.3-astra", (8.0, 40.0, 0.4, 10.0, 20.0)),
            ("gpt-6-luna", (0.1, 0.5, 0.01, 0.125, 0.25)),
            ("gpt-6.1-sol", (2.0, 10.0, 0.1, 2.5, 5.0)),
            ("gpt-6-sol", (2.0, 10.0, 0.2, 2.5, 5.0)),
            ("gpt-5.6-terra", (2.0, 12.0, 0.2, 2.5, 5.0)),
            ("gpt-5.5-pro", (30.0, 180.0, 0.0, 0.0, 0.0)),
            ("gpt-5.4-mini", (0.75, 4.5, 0.075, 0.0, 0.0)),
            ("gpt-5.3-codex", (1.75, 14.0, 0.175, 0.0, 0.0)),
            ("openai/gpt-4.1", (2.0, 8.0, 0.5, 0.0, 0.0)),
            ("gpt-4o-mini", (0.15, 0.6, 0.075, 0.0, 0.0)),
        )
        for model, expected in cases:
            price = pricing.price_for(model)
            self.assertIsNotNone(price, model)
            assert price is not None
            actual = (
                price.input,
                price.output,
                price.cache_read,
                price.cache_write_5m,
                price.cache_write_1h,
            )
            self.assertEqual(actual, expected, model)

    def test_openai_similar_ids_do_not_cross_match(self) -> None:
        pricing = Pricing()

        def price_of(model: str) -> Price:
            price = pricing.price_for(model)
            self.assertIsNotNone(price, model)
            assert price is not None
            return price

        # The -pro/-mini/-nano suffixes must win over their base entries, and
        # 5.6-luna / 6.1-sol must not fall through to same-tail 6.x entries.
        self.assertEqual(price_of("gpt-5.5-pro").input, 30.0)
        self.assertEqual(price_of("gpt-5.5").input, 5.0)
        self.assertEqual(price_of("gpt-5.4").input, 2.5)
        self.assertEqual(price_of("gpt-5.4-pro").input, 30.0)
        self.assertEqual(price_of("gpt-5.4-mini").input, 0.75)
        self.assertEqual(price_of("gpt-5.4-nano").input, 0.2)
        self.assertEqual(price_of("gpt-4o").input, 2.5)
        self.assertEqual(price_of("gpt-4o-mini").input, 0.15)
        self.assertEqual(price_of("gpt-5.6-luna").input, 0.2)
        self.assertEqual(price_of("gpt-6-luna").input, 0.1)
        self.assertEqual(price_of("gpt-6.1-sol").cache_read, 0.1)
        self.assertEqual(price_of("gpt-6-sol").cache_read, 0.2)

    def test_openai_cache_write_mapping(self) -> None:
        # The 30-minute write rate lands in cache_write_5m and the 12-hour
        # rate in cache_write_1h (field names follow the Anthropic TTLs).
        usage = Usage(
            input_tokens=1_000_000,
            cache_read=1_000_000,
            cache_write_5m=1_000_000,
            cache_write_1h=1_000_000,
            output_tokens=1_000_000,
        )
        cost = Pricing().cost("gpt-6.3-astra", usage)
        self.assertIsNotNone(cost)
        assert cost is not None
        self.assertAlmostEqual(cost, 8.0 + 0.4 + 10.0 + 20.0 + 40.0)

    def test_models_without_verified_pricing_stay_unpriced(self) -> None:
        pricing = Pricing()
        # NVIDIA NIM hosting paths and other models without a verified per-token
        # price must not silently pick up an unrelated fragment.
        for model in (
            "nvidia/qwen/qwen4-35b-a3b",
            "nvidia/nvidia/nemotron-3-ultra-550b-a55b",
            "opencode/hy4-flash-free",
        ):
            self.assertIsNone(pricing.price_for(model), model)

    def test_free_model_cost_is_zero(self) -> None:
        usage = Usage(input_tokens=1_000_000, cache_read=1_000_000, output_tokens=1_000_000)
        cost = Pricing().cost("opencode/subq-savant-1.4-free", usage)
        self.assertIsNotNone(cost)
        assert cost is not None
        self.assertEqual(cost, 0.0)

    def test_gemini_cost_uses_published_rates(self) -> None:
        usage = Usage(input_tokens=1_000_000, cache_read=1_000_000, output_tokens=1_000_000)
        cost = Pricing().cost("gemini-3.5-flash-lite", usage)
        self.assertIsNotNone(cost)
        assert cost is not None
        self.assertAlmostEqual(cost, 0.30 + 0.03 + 2.50)

    def test_gemini_flash_cost_uses_2027_rates(self) -> None:
        # The 3.8/3.6 Flash introductory rates ($0.75/$3.75/$0.075) expired
        # 2026-12-31; from 2027-01-01 the standard tier bills the doubled rates.
        usage = Usage(input_tokens=1_000_000, cache_read=1_000_000, output_tokens=1_000_000)
        for model in ("gemini-3.8-flash", "gemini-3.6-flash"):
            with self.subTest(model=model):
                cost = Pricing().cost(model, usage)
                self.assertIsNotNone(cost)
                assert cost is not None
                self.assertAlmostEqual(cost, 1.50 + 0.15 + 7.50)

    def test_matches_model_fragment_case_insensitively(self) -> None:
        pricing = Pricing()
        self.assertEqual(pricing.price_for("claude-sonnet-4-5-20250929"), DEFAULT_PRICES["sonnet"])
        self.assertEqual(pricing.price_for("Claude-OPUS-4-1"), DEFAULT_PRICES["opus"])
        self.assertIsNone(pricing.price_for("mystery-model"))

    def test_cost_uses_each_token_class(self) -> None:
        pricing = Pricing(
            {"m": Price(input=1, output=10, cache_read=0.1, cache_write_5m=1.25, cache_write_1h=2)}
        )
        usage = Usage(
            input_tokens=1_000_000,
            cache_read=1_000_000,
            cache_write_5m=1_000_000,
            cache_write_1h=1_000_000,
            output_tokens=1_000_000,
        )
        cost = pricing.cost("m", usage)
        self.assertIsNotNone(cost)
        assert cost is not None
        self.assertAlmostEqual(cost, 1 + 0.1 + 1.25 + 2 + 10)

    def test_cost_is_none_for_unknown_model(self) -> None:
        self.assertIsNone(Pricing().cost("mystery", Usage(input_tokens=10)))

    def test_cost_clamps_absurd_usage_instead_of_overflowing(self) -> None:
        pricing = Pricing(
            {"m": Price(input=1, output=1, cache_read=1, cache_write_5m=1, cache_write_1h=1)}
        )
        huge = 10**400  # far beyond float range: unclamped math would raise OverflowError
        usage = Usage(
            input_tokens=huge,
            cache_read=huge,
            cache_write_5m=huge,
            cache_write_1h=huge,
            output_tokens=huge,
        )
        cost = pricing.cost("m", usage)
        self.assertIsNotNone(cost)
        assert cost is not None
        # five counters clamped to 10**12 tokens, one dollar per million each
        self.assertAlmostEqual(cost, 5 * 10**12 / 1_000_000)

    def test_cost_clamps_negative_counts_to_zero(self) -> None:
        pricing = Pricing(
            {"m": Price(input=1, output=1, cache_read=1, cache_write_5m=1, cache_write_1h=1)}
        )
        cost = pricing.cost("m", Usage(input_tokens=-10**9, output_tokens=-5))
        self.assertEqual(cost, 0.0)

    def test_override_rejects_invalid_values(self) -> None:
        cases: list[object] = [None, True, float("nan"), float("inf"), "expensive"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            for value in cases:
                with self.subTest(value=value):
                    path.write_text(json.dumps({"sonnet": {"input": value}}), encoding="utf-8")
                    with self.assertRaises(ValueError) as raised:
                        Pricing.from_file(path)
                    message = str(raised.exception)
                    self.assertIn(str(path), message)
                    self.assertIn("input", message)

    def test_override_rejects_huge_int_literal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text('{"sonnet": {"input": ' + "9" * 400 + "}}", encoding="utf-8")
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_override_rejects_negative_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"sonnet": {"input": -1}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_override_file_merges_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            payload = {
                "sonnet": {"input": 2.5},
                "local": {
                    "input": 0,
                    "output": 0,
                    "cache_read": 0,
                    "cache_write_5m": 0,
                    "cache_write_1h": 0,
                },
            }
            path.write_text(json.dumps(payload))
            pricing = Pricing.from_file(path)
            sonnet = pricing.price_for("sonnet")
            assert sonnet is not None
            self.assertEqual(sonnet.input, 2.5)
            self.assertEqual(sonnet.output, DEFAULT_PRICES["sonnet"].output)
            local = pricing.price_for("local-model")
            assert local is not None
            self.assertEqual(local.input, 0)

    def test_override_rejects_unknown_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"sonnet": {"inptu": 3}}))
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_override_rejects_non_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps([1, 2]))
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_longest_fragment_wins(self) -> None:
        specific = Price(input=99, output=99, cache_read=9, cache_write_5m=9, cache_write_1h=9)
        pricing = Pricing({"opus": DEFAULT_PRICES["opus"], "opus-4": specific})
        self.assertEqual(pricing.price_for("claude-opus-4-5"), specific)
        self.assertEqual(pricing.price_for("claude-opus-3"), DEFAULT_PRICES["opus"])

    def test_partial_new_key_reuses_matching_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"opus-4": {"input": 99}}))
            pricing = Pricing.from_file(path)
            price = pricing.price_for("claude-opus-4-5")
            assert price is not None
            self.assertEqual(price.input, 99)
            self.assertEqual(price.cache_read, DEFAULT_PRICES["opus"].cache_read)

    def test_partial_unknown_key_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"brand-new-model": {"input": 1}}))
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_override_rejects_non_finite_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"sonnet": {"input": float("inf")}}))
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices2.json"
            path.write_text(json.dumps({"sonnet": {"input": float("nan")}}))
            with self.assertRaises(ValueError):
                Pricing.from_file(path)

    def test_override_rejects_null_and_bool(self) -> None:
        for bad in ("null", "true"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "prices.json"
                path.write_text(f'{{"sonnet": {{"input": {bad}}}}}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    Pricing.from_file(path)


if __name__ == "__main__":
    unittest.main()
