"""Tests for reading four-digit years digit by digit (2026年 -> 二零二六年).

Run: python3 -m unittest discover -s tests
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import zh_years  # noqa: E402

TTS = os.path.join(ROOT, "scripts", "tts.py")
PT = os.path.join(ROOT, "scripts", "pinyin_tag.py")


def conv(text):
    return zh_years.convert_years(text).text


class ConvertTest(unittest.TestCase):
    def test_year_with_nian(self):
        self.assertEqual(conv("西元2026年"), "西元二零二六年")
        self.assertEqual(conv("2026年12月2日"), "二零二六年12月2日")

    def test_space_before_nian(self):
        self.assertEqual(conv("在 2026 年"), "在 二零二六 年")

    def test_prefix_without_nian(self):
        self.assertEqual(conv("公元1999，西元2026"), "公元一九九九，西元二零二六")

    def test_fullwidth_digits(self):
        self.assertEqual(conv("２０２６年"), "二零二六年")

    def test_range(self):
        self.assertEqual(conv("2025-2026年"), "二零二五-二零二六年")
        self.assertEqual(conv("2025至2026年"), "二零二五至二零二六年")

    def test_decade(self):
        self.assertEqual(conv("1990年代"), "一九九零年代")

    def test_length_preserved(self):
        text = "2026年和西元1999"
        self.assertEqual(len(conv(text)), len(text))

    def test_durations_untouched(self):
        for text in ("近2000年来", "有5000年历史", "过了1500年之久", "1200年左右", "3000年"):
            self.assertEqual(conv(text), text, text)

    def test_round_year_before_qian_hou_is_skipped(self):
        result = zh_years.convert_years("2000年前")
        self.assertEqual(result.text, "2000年前")
        self.assertEqual([s.original for s in result.skipped], ["2000年"])

    def test_round_year_with_prefix_converts(self):
        self.assertEqual(conv("西元2000年前"), "西元二零零零年前")

    def test_non_year_numbers_untouched(self):
        for text in ("12026年", "共2026人", "1.2026年", "价格2026元", "2026"):
            self.assertEqual(conv(text), text, text)

    def test_reports_conversions(self):
        result = zh_years.convert_years("2026年，西元1999")
        self.assertEqual([(c.original, c.spoken) for c in result.converted],
                         [("2026年", "二零二六年"), ("西元1999", "西元一九九九")])

    def test_input_not_mutated_and_no_years(self):
        text = "没有年份"
        result = zh_years.convert_years(text)
        self.assertEqual(result.text, text)
        self.assertEqual(result.converted, ())


class CliTest(unittest.TestCase):
    def run_tts(self, text):
        with tempfile.TemporaryDirectory() as d:
            return subprocess.run([sys.executable, TTS, "--text", text, "--language", "zh-CN",
                                   "--no-default-dictionary", "--out", os.path.join(d, "o.mp3"),
                                   "--dry-run"], capture_output=True, text=True)

    def test_dry_run_warns_on_digit_year(self):
        r = self.run_tts("西元2026年开始")
        self.assertIn("2026年", r.stdout + r.stderr)
        self.assertIn("二零二六", r.stdout + r.stderr)

    def test_dry_run_quiet_after_conversion(self):
        r = self.run_tts("西元二零二六年开始")
        self.assertNotIn("four-digit year", r.stdout + r.stderr)


@unittest.skipUnless(subprocess.run([sys.executable, "-c", "import pypinyin, opencc"],
                                    capture_output=True).returncode == 0, "needs pypinyin and OpenCC")
class SimplifyTest(unittest.TestCase):
    def simplify(self, *extra):
        return subprocess.run([sys.executable, PT, "simplify", "--text", "西元2026年電腦", *extra],
                              capture_output=True, text=True)

    def test_simplify_converts_years(self):
        r = self.simplify()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "西元二零二六年电脑")
        self.assertIn("2026年", r.stderr)

    def test_simplify_keep_years(self):
        r = self.simplify("--keep-years")
        self.assertEqual(r.stdout.strip(), "西元2026年电脑")

    def test_years_subcommand_keeps_traditional(self):
        r = subprocess.run([sys.executable, PT, "years", "--text", "西元2026年電腦"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "西元二零二六年電腦")


if __name__ == "__main__":
    unittest.main()
