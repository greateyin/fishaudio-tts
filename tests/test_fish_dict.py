"""Tests for pronunciation dictionary matching, the TTS CLI, and both dictionary builders.

Run: python3 -m unittest discover -s tests (builder tests need pypinyin and OpenCC)
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import fish_dict  # noqa: E402

TTS = os.path.join(ROOT, "scripts", "tts.py")
DICTS = os.path.join(ROOT, "dictionaries")


def rules(*pairs, **opts):
    return [{"items": [dict({"key": k, "value": v}, **opts) for k, v in pairs]}]


def matched(text, data):
    return [(pos, r["key"]) for pos, r in fish_dict.find_matches(text, data)]


class MatchingTest(unittest.TestCase):
    def test_earliest_match_wins_over_longer_later_key(self):
        data = rules(("若干", "ruo4 gan1"), ("干事", "gan4 shi4"))
        self.assertEqual(matched("若干事项", data), [(0, "若干")])

    def test_longest_key_wins_at_same_position(self):
        data = rules(("调", "tiao2"), ("调度", "diao4 du4"))
        self.assertEqual(matched("调度员", data), [(0, "调度")])

    def test_matches_do_not_overlap_and_continue_after(self):
        data = rules(("调度", "diao4 du4"), ("干事", "gan4 shi4"))
        self.assertEqual(matched("调度干事，调度", data), [(0, "调度"), (2, "干事"), (5, "调度")])

    def test_first_duplicate_key_wins_across_dictionaries(self):
        data = rules(("干事", "gan4 shi4")) + rules(("干事", "gan1 shi4"))
        self.assertEqual(fish_dict.find_matches("干事", data)[0][1]["value"], "gan4 shi4")

    def test_ascii_case_folding(self):
        insensitive = rules(("SQL", "S Q L"))
        sensitive = rules(("SQL", "S Q L"), case_sensitive=True)
        self.assertEqual(matched("use sql", insensitive), [(4, "SQL")])
        self.assertEqual(matched("use sql", sensitive), [])

    def test_mixed_case_priority_uses_length_then_insertion_order(self):
        insensitive = rules(("SQL", "first"))
        sensitive = rules(("SQL", "second"), case_sensitive=True)
        longer = rules(("SQL server", "longest"), case_sensitive=True)
        for text, data, expected in (
            ("SQL", insensitive + sensitive, "first"),
            ("SQL", sensitive + insensitive, "second"),
            ("sql", sensitive + insensitive, "first"),
            ("SQL server", insensitive + sensitive + longer, "longest"),
        ):
            with self.subTest(text=text, expected=expected):
                self.assertEqual(fish_dict.find_matches(text, data)[0][1]["value"], expected)

    def test_matching_skips_malformed_rules(self):
        data = [{"items": [{"key": "调度"}, {"key": "调度", "value": ""},
                           {"key": "调度", "value": 5}, {"key": [], "value": "diao4"}]}]
        self.assertEqual(matched("调度", data + rules(("调", "diao4"))), [(0, "调")])

    def test_summary_uses_first_appearance_without_default_limit(self):
        data = rules(*((f"词{i:02}", "ci2") for i in range(22)), type=None)
        text = " ".join([f"词{i:02}" for i in range(22)] + ["词01", "词01"])
        matches = fish_dict.find_matches(text, data)
        self.assertEqual(fish_dict.summarize(matches).split(", ")[:2], ["词00=ci2 x1", "词01=ci2 x3"])
        self.assertIn("词21=ci2 x1", fish_dict.summarize(matches))
        self.assertEqual(fish_dict.summarize(matches, 1), "词00=ci2 x1 (+21 more)")

    def test_no_match(self):
        self.assertEqual(matched("你好", rules(("调度", "diao4 du4"))), [])


class ValidationTest(unittest.TestCase):
    def check(self, data):
        errors, warnings = [], []
        fish_dict.validate(data, errors, warnings)
        return errors, warnings

    def test_limits(self):
        errors, _ = self.check(rules(("a", "b")) * 4)
        self.assertTrue(any("at most 3" in e for e in errors))

    def test_marker_in_value_is_error(self):
        errors, _ = self.check(rules(("调", "<|phoneme_start|>diao4")))
        self.assertTrue(any("markers" in e for e in errors))

    def test_duplicate_is_warning(self):
        _, warnings = self.check(rules(("调度", "diao4 du4"), ("调度", "tiao2 du4")))
        self.assertTrue(any("duplicate" in w for w in warnings))

    def test_earlier_case_insensitive_key_shadows_exact_key_in_same_dictionary(self):
        data = rules(("sql", "first"))
        data[0]["items"].append({"key": "SQL", "value": "second", "case_sensitive": True})
        errors, warnings = self.check(data)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("duplicate key", warnings[0])

    def test_earlier_case_sensitive_key_only_partially_shadows_insensitive_key(self):
        data = rules(("sql", "first"), case_sensitive=True)
        data[0]["items"].extend(rules(("SQL", "second"))[0]["items"])
        self.assertEqual(self.check(data), ([], []))

    def test_phoneme_values_warn_on_pinyin_formatting(self):
        for value, expected in (("háng", "tone marks"), ("lü4", "ü as v"),
                                ("hang11", "invalid pinyin tone"), ("hang6", "invalid pinyin tone"),
                                ("yin2, hang2", "punctuation"), ("yin2，hang2", "punctuation")):
            with self.subTest(value=value):
                errors, warnings = self.check(rules(("银行", value), type=None))
                self.assertEqual(errors, [])
                self.assertTrue(any(expected in w for w in warnings), warnings)

    def test_valid_phonemes_and_alias_values_do_not_warn(self):
        self.assertEqual(self.check(rules(("english", "HH EH1 L OW0"), ("japanese", "ha0shi1ga0"),
                                          ("ipa", "ˈɡɛ.tə"), ("pinyin", "lv4 cha2"))), ([], []))
        self.assertEqual(self.check(rules(("name", "A, B."), type="alias")), ([], []))

    def test_read_file_drops_metadata_fields(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump({"_note": "x", "items": [{"key": "调度", "value": "diao4 du4"}]}, f)
        try:
            self.assertEqual(fish_dict.read_file(f.name), [{"items": [{"key": "调度", "value": "diao4 du4"}]}])
        finally:
            os.unlink(f.name)


class ShippedDictionaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = []
        for name in ("zh-custom.json", "zh-polyphones.json"):
            cls.data += fish_dict.read_file(os.path.join(DICTS, name))

    def reading(self, text, key):
        for _, r in fish_dict.find_matches(text, self.data):
            if r["key"] == key:
                return r["value"]
        return None

    def test_valid_and_within_limits(self):
        errors, warnings = [], []
        fish_dict.validate(self.data, errors, warnings)
        self.assertEqual(errors, [])
        poly = fish_dict.read_file(os.path.join(DICTS, "zh-polyphones.json"))
        fish_dict.validate(poly, errors, warnings)
        self.assertEqual((errors, warnings), ([], []))

    def test_user_terms(self):
        self.assertEqual(self.reading("统一调度人力", "调度"), "diao4 du4")
        self.assertEqual(self.reading("統一調度人力", "調度"), "diao4 du4")
        self.assertEqual(self.reading("请访视干事回报", "干事"), "gan4 shi4")
        self.assertEqual(self.reading("請訪視幹事回報", "幹事"), "gan4 shi4")

    def test_ceo_title_reads_zhang3_not_chang2(self):
        # 执行 alone would leave 长 untagged (heard as 肠), and 行长 would give hang2.
        self.assertEqual(self.reading("公司执行长今天宣布", "执行长"), "zhi2 xing2 zhang3")
        self.assertEqual(self.reading("公司執行長今天宣布", "執行長"), "zhi2 xing2 zhang3")
        self.assertEqual(self.reading("执行长官", "执行长"), "zhi2 xing2 zhang3")
        self.assertEqual(self.reading("执行长期计划", "执行长期"), "zhi2 xing2 chang2 qi1")
        self.assertEqual(self.reading("執行長達三年", "執行長達"), "zhi2 xing2 chang2 da2")
        self.assertIsNone(self.reading("执行长时间任务", "执行长"))

    def test_taiwan_readings_requested_by_user(self):
        for text, key, value in (("新闻报导指出", "报导", "bao4 dao3"), ("新聞報導指出", "報導", "bao4 dao3"),
                                 ("她是会计师", "会计", "kuai4 ji4"), ("公司會計", "會計", "kuai4 ji4"),
                                 ("申请豁免", "豁免", "huo4 mian3"), ("心里有数", "心里有数", "xin1 li3 you3 shu3"),
                                 ("心裡有數", "心裡有數", "xin1 li3 you3 shu3"), ("量子電腦", "量子", "liang4 zi3"),
                                 ("股價跌落谷底", "跌落", "die2 luo4"), ("老交情", "交情", "jiao1 qing2"),
                                 ("两人比试一下", "比试", "bi3 shi4"), ("兩人比試一下", "比試", "bi3 shi4"),
                                 ("这种说法不对", "说法", "shuo1 fa3"), ("這種說法不對", "說法", "shuo1 fa3"),
                                 ("遭受重大打击", "打击", "da3 ji2"), ("遭受重大打擊", "打擊", "da3 ji2"),
                                 ("防范骇客攻击", "骇客", "hai4 ke4"), ("防範駭客攻擊", "駭客", "hai4 ke4"),
                                 ("公共广播系统", "广播", "guang3 bo1"), ("公共廣播系統", "廣播", "guang3 bo1"),
                                 ("大家积极参与", "参与", "can1 yu4"), ("大家積極參與", "參與", "can1 yu4"),
                                 ("因为下雨所以取消", "因为", "yin1 wei4"), ("因為下雨所以取消", "因為", "yin1 wei4"),
                                 ("一串数字很大", "数字", "shu4 zi4"), ("一串數字很大", "數字", "shu4 zi4"),
                                 ("提升工作效率", "效率", "xiao4 lv4"),
                                 ("这件事值得一看", "值得", "zhi2 de2"),
                                 ("全面检查设备", "检查", "jian3 cha2"), ("全面檢查設備", "檢查", "jian3 cha2"),
                                 ("清理垃圾邮件", "垃圾", "le4 se4"),
                                 ("大型企业合作", "企业", "qi4 ye4"), ("大型企業合作", "企業", "qi4 ye4"),
                                 ("考试分数很高", "分数", "fen1 shu4"), ("考試分數很高", "分數", "fen1 shu4"),
                                 ("登入帳號密碼", "帳號", "zhang4 hao4"), ("登入賬號密碼", "賬號", "zhang4 hao4"),
                                 ("申請寬限期", "寬限", "kuan1 xian4"), ("這個假設成立", "假設", "jia3 she4"),
                                 ("比較兩個方案", "比較", "bi3 jiao4"), ("數學題很難", "數學", "shu4 xue2"),
                                 ("開車轉彎小心", "轉彎", "zhuan3 wan1"), ("他很聰明", "聰明", "cong1 ming2"),
                                 ("雲端伺服器", "伺服器", "si4 fu2 qi4"), ("微軟推出更新", "微軟", "wei2 ruan3"),
                                 ("優化演算法", "演算法", "yan3 suan4 fa3"), ("打開資料夾", "資料夾", "zi1 liao4 jia2"),
                                 ("數位轉型", "數位", "shu4 wei4"), ("中獎機率", "機率", "ji1 lv4"),
                                 ("全球供應鏈", "供應鏈", "gong1 ying4 lian4"), ("氣氛很好", "氣氛", "qi4 fen1"),
                                 ("記得帶傘", "記得", "ji4 de2"), ("獲得大獎", "獲得", "huo4 de2"),
                                 ("現場直播節目", "直播", "zhi2 bo1"), ("綜藝節目", "綜藝", "zong1 yi4"),
                                 ("內容概括重點", "概括", "gai4 kuo4"), ("一隻蝸牛", "蝸牛", "wo1 niu2")):
            self.assertEqual(self.reading(text, key), value, text)

    def test_boundary_trap_guards_and_removed_risky_keys(self):
        self.assertEqual(self.reading("這裡有數字", "數字"), "shu4 zi4")
        self.assertIsNone(self.reading("這裡有數據", "有數"))
        self.assertEqual(self.reading("線上行銷活動", "線上行銷"), "xian4 shang4 xing2 xiao1")
        self.assertEqual(self.reading("我們馬上行動", "馬上行動"), "ma3 shang4 xing2 dong4")
        self.assertEqual(self.reading("這件事有多重要", "多重要"), "duo1 zhong4 yao4")
        self.assertEqual(self.reading("避免變成長期問題", "變成長期"), "bian4 cheng2 chang2 qi2")
        self.assertEqual(self.reading("天上星星數不清", "數不清"), "shu3 bu4 qing1")
        self.assertEqual(self.reading("好手屈指可數", "屈指可數"), "qu1 zhi3 ke3 shu3")
        for risky in ("上行", "成行", "上调", "上調", "外传", "外傳", "大乐", "大樂", "小调", "小調"):
            self.assertIsNone(self.reading(risky, risky), risky)

    def test_die_always_reads_die2(self):
        for text in ("股价下跌", "小心跌倒", "股價暴跌", "跌破年线"):
            self.assertEqual(self.reading(text, "跌"), "die2", text)

    def test_guards_keep_verb_readings_next_to_new_terms(self):
        self.assertEqual(self.reading("我们会计划好", "会计划"), "hui4 ji4 hua4")
        self.assertEqual(self.reading("他不会计较", "会计较"), "hui4 ji4 jiao4")
        self.assertEqual(self.reading("我們會計畫好", "會計畫"), "hui4 ji4 hua4")
        self.assertIsNone(self.reading("他会计算", "会计"))

    def test_guards_stop_cross_boundary_matches(self):
        self.assertIsNone(self.reading("若干事项", "干事"))
        self.assertIsNone(self.reading("协调度很高", "调度"))

    def test_standalone_character_does_not_swallow_next_word(self):
        self.assertIsNone(self.reading("并重新评估", "并重"))

    def test_function_characters_are_never_keys(self):
        for text in ("他带着手机", "慢慢地上楼"):
            keys = [r["key"] for _, r in fish_dict.find_matches(text, self.data)]
            self.assertFalse(any(set(k) & set("着了得地的") for k in keys), keys)

    def test_meaning_dependent_words_are_left_out(self):
        for word in ("同行", "便宜", "一行", "重重", "累累", "调档", "单行", "相差",
                     "所长", "火种", "杆子", "行会", "干重", "还原", "只当"):
            self.assertIsNone(self.reading(word, word))

    def test_boundary_traps_are_not_applied(self):
        self.assertIsNone(self.reading("他还清楚地记得", "还清"))
        self.assertIsNone(self.reading("还给她买了花", "还给"))

    def test_skill_example_readings(self):
        text = "他带着手机去银行还款，行长说这件事很重要。"
        self.assertEqual([(r["key"], r["value"]) for _, r in fish_dict.find_matches(text, self.data)],
                         [("银行", "yin2 hang2"), ("还款", "huan2 kuan3"),
                          ("行长", "hang2 zhang3"), ("重要", "zhong4 yao4")])
        trad = "他帶著手機去銀行還款，行長說這件事很重要。"
        self.assertEqual([(r["key"], r["value"]) for _, r in fish_dict.find_matches(trad, self.data)],
                         [("銀行", "yin2 hang2"), ("還款", "huan2 kuan3"),
                          ("行長", "hang2 zhang3"), ("重要", "zhong4 yao4")])

    def test_merged_characters(self):
        self.assertEqual(self.reading("干净", "干净"), "gan1 jing4")
        self.assertEqual(self.reading("头发", "头发"), "tou2 fa4")
        self.assertEqual(self.reading("发展", "发展"), "fa1 zhan3")

    def test_non_default_single_reading_polyphones_retained(self):
        self.assertEqual(self.reading("归还", "归还"), "gui1 huan2")
        self.assertEqual(self.reading("偿还", "偿还"), "chang2 huan2")
        self.assertEqual(self.reading("退还", "退还"), "tui4 huan2")
        self.assertEqual(self.reading("讨价还价", "讨价还价"), "tao3 jia4 huan2 jia4")


class TtsCliTest(unittest.TestCase):
    def run_tts(self, *args, env_files=None, text="统一调度人力，访视干事回报。", language="zh-CN", home=None):
        env = {"HOME": home or os.path.expanduser("~")}
        if env_files:
            env["FISH_DICTIONARY_FILE"] = os.pathsep.join(env_files)
        with tempfile.TemporaryDirectory() as d:
            cmd = [sys.executable, TTS, "--text", text, "--language", language,
                   "--out", os.path.join(d, "o.mp3"), "--dry-run", *args]
            return subprocess.run(cmd, capture_output=True, text=True, env=env)

    def test_env_default_dictionaries_are_used(self):
        p = self.run_tts(env_files=[os.path.join(DICTS, "zh-custom.json"), os.path.join(DICTS, "zh-polyphones.json")])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("default dictionaries from FISH_DICTIONARY_FILE", p.stderr)
        self.assertIn("调度=diao4 du4 x1", p.stderr)
        self.assertIn("干事=gan4 shi4 x1", p.stderr)

    def test_no_default_dictionary_flag(self):
        p = self.run_tts("--no-default-dictionary", env_files=[os.path.join(DICTS, "zh-custom.json")])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("dictionary rules matched", p.stderr)

    def test_repeatable_dictionary_file(self):
        p = self.run_tts("--dictionary-file", os.path.join(DICTS, "zh-custom.json"),
                         "--dictionary-file", os.path.join(DICTS, "zh-polyphones.json"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("in 2 dictionary(ies)", p.stderr)

    def test_published_dictionary_ignores_env(self):
        p = self.run_tts("--dictionary", "abc:def", env_files=[os.path.join(DICTS, "zh-custom.json")])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("is ignored because --dictionary", p.stderr)

    def test_missing_file_is_error(self):
        p = self.run_tts("--dictionary-file", "/nonexistent/x.json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("cannot read JSON", p.stderr)

    def test_malformed_rules_exit_cleanly_and_report_validation_errors(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "rules.json")
            path.write_text(json.dumps({"items": [{"key": "调度"}, {"key": "人力", "value": 3}]}),
                            encoding="utf-8")
            p = self.run_tts("--dictionary-file", str(path))
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("error: dictionary 1, rule '调度': value must be text", p.stderr)
        self.assertIn("error: dictionary 1, rule '人力': value must be text", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_multi_file_read_errors_are_all_reported(self):
        with tempfile.TemporaryDirectory() as d:
            bad_json = Path(d, "broken.json")
            bad_json.write_text("{", encoding="utf-8")
            p = self.run_tts("--dictionary-file", str(Path(d, "missing.json")),
                             "--dictionary-file", str(bad_json))
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("error: dictionary file: cannot read JSON from " + str(Path(d, "missing.json")), p.stderr)
        self.assertIn("error: dictionary file: cannot read JSON from " + str(bad_json), p.stderr)

    def test_explicit_dictionary_options_are_mutually_exclusive(self):
        p = self.run_tts("--dictionary", "abc:def", "--dictionary-file", os.path.join(DICTS, "zh-custom.json"))
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("not both", p.stderr)

    def test_more_than_three_dictionaries_is_an_error(self):
        p = self.run_tts(*(["--dictionary-file", os.path.join(DICTS, "zh-custom.json")] * 4))
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertIn("at most 3 per request", p.stderr)

    def test_env_files_expand_home_and_skip_empty_segments(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "rules.json").write_text(json.dumps(rules(("调度", "diao4 du4"))), encoding="utf-8")
            p = self.run_tts(env_files=["", " ~/rules.json ", "", " "], home=d)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("in 1 dictionary(ies)", p.stderr)
        self.assertIn("调度=diao4 du4", p.stderr)

    def test_empty_dictionary_list_omits_request_field(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "empty.json")
            path.write_text("[]", encoding="utf-8")
            p = self.run_tts("--dictionary-file", str(path))
        self.assertEqual(p.returncode, 0, p.stderr)
        request = next(line for line in p.stdout.splitlines() if line.startswith("request (without text): "))
        self.assertNotIn("pronunciation_dictionary", json.loads(request.split(": ", 1)[1]))

    def test_zero_matches_warns_and_advises_skipping_global_dictionary_for_english(self):
        path = os.path.join(DICTS, "zh-custom.json")
        zh = self.run_tts("--dictionary-file", path, text="你好")
        en = self.run_tts(env_files=[path], text="Hello, world.", language="en")
        self.assertEqual((zh.returncode, en.returncode), (0, 0))
        self.assertIn("warning: no dictionary rule matches the text; check that keys", zh.stderr)
        self.assertIn("warning: no dictionary rule matches the text; use --no-default-dictionary", en.stderr)

    def test_cue_and_phoneme_overlap_warnings(self):
        samples = (
            ("[高兴] 你好", "高兴", "s2.1-pro", ()),
            ("<|phoneme_start|>gao1<|phoneme_end|> 兴奋", "gao1", "s2.1-pro", ()),
            ("<|speaker:0|> 你好", "speaker", "s2.1-pro", ("--voice", "abc")),
            ("<whisper>你好</whisper>", "whisper", "drama-3", ()),
            ("(happy) 你好", "happy", "s1", ()),
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "rules.json")
            for text, key, model, args in samples:
                with self.subTest(text=text):
                    path.write_text(json.dumps(rules((key, "gao1"))), encoding="utf-8")
                    p = self.run_tts("--dictionary-file", str(path), "--model", model, *args, text=text)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    self.assertIn(f"warning: dictionary keys {key!r} match inside cues or tags", p.stderr)

    def test_auto_loads_bundled_dictionaries_for_han_text(self):
        with tempfile.TemporaryDirectory() as empty_home:
            p = self.run_tts(text="這項研究很重要，伺服器運作順利。", language="zh-TW", home=empty_home)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("auto-loaded bundled dictionaries:", p.stderr)
        self.assertIn("研究=yan2 jiu4 x1", p.stderr)
        self.assertIn("伺服器=si4 fu2 qi4 x1", p.stderr)
        request = next(line for line in p.stdout.splitlines() if line.startswith("request (without text): "))
        req = json.loads(request.split(": ", 1)[1])
        self.assertEqual(req["pronunciation_dictionary"], "<3 inline rule(s)>")

    def test_auto_load_skipped_for_japanese_and_english(self):
        with tempfile.TemporaryDirectory() as empty_home:
            ja = self.run_tts(text="日本語の漢字研究", language="ja", home=empty_home)
            en = self.run_tts(text="Hello, world.", language="en", home=empty_home)
        self.assertEqual((ja.returncode, en.returncode), (0, 0))
        self.assertNotIn("auto-loaded bundled dictionaries:", ja.stderr)
        self.assertNotIn("auto-loaded bundled dictionaries:", en.stderr)

    def test_prune_before_send_omits_dictionary_when_no_matches(self):
        p = self.run_tts("--dictionary-file", os.path.join(DICTS, "zh-custom.json"), text="你好")
        self.assertEqual(p.returncode, 0, p.stderr)
        request = next(line for line in p.stdout.splitlines() if line.startswith("request (without text): "))
        self.assertNotIn("pronunciation_dictionary", json.loads(request.split(": ", 1)[1]))

    def test_expand_dictionary_expands_zh_phonemes_and_keeps_aliases(self):
        text = "<|speaker:0|>[研究] SpaceX 的研究與<|phoneme_start|>jiu4<|phoneme_end|>"
        p = self.run_tts("--dictionary-file", os.path.join(DICTS, "zh-custom.json"),
                         "--voice", "v1", "--expand-dictionary", text=text, language="zh-TW")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("expanded 1 matched Chinese phoneme occurrence(s)", p.stderr)
        request = next(line for line in p.stdout.splitlines() if line.startswith("request (without text): "))
        req = json.loads(request.split(": ", 1)[1])
        self.assertEqual(req["pronunciation_dictionary"], "<1 inline rule(s)>")
        preview = next(line for line in p.stdout.splitlines() if line.startswith("text preview: "))
        self.assertIn("[研究]", preview)
        self.assertIn("SpaceX 的<|phoneme_start|>yan2<|phoneme_end|><|phoneme_start|>jiu4<|phoneme_end|>與", preview)


class PruneAndExpandTest(unittest.TestCase):
    def test_prune_for_text_keeps_only_distinct_matches_in_priority_order(self):
        data = rules(("研究", "yan2 jiu4"), ("伺服器", "si4 fu2 qi4"), ("未出現", "wei4 chu1 xian4"))
        pruned = fish_dict.prune_for_text("伺服器研究與研究", data)
        self.assertEqual(pruned, [{"items": [
            {"key": "伺服器", "value": "si4 fu2 qi4"},
            {"key": "研究", "value": "yan2 jiu4"},
        ]}])
        self.assertEqual(fish_dict.prune_for_text("沒有命中", data), [])

    def test_prune_preserves_case_sensitive_priority(self):
        data = rules(("SQL", "cs"), case_sensitive=True) + rules(("SQL", "ci"))
        pruned = fish_dict.prune_for_text("sql then SQL", data)
        self.assertEqual([r["value"] for r in pruned[0]["items"]], ["cs", "ci"])
        self.assertEqual(fish_dict.find_matches("SQL", pruned)[0][1]["value"], "cs")
        self.assertEqual(fish_dict.find_matches("sql", pruned)[0][1]["value"], "ci")

    def test_expand_phonemes_skips_protected_spans_and_keeps_aliases(self):
        data = rules(("研究", "yan2 jiu4")) + rules(("SpaceX", "Space X"), type="alias")
        text = "[研究] <|speaker:0|> SpaceX 研究 <|phoneme_start|>yan2<|phoneme_end|>"
        skip = [(0, 4), (5, 18), (29, 65)]
        expanded, remaining, count = fish_dict.expand_phonemes(text, data, skip_spans=skip)
        self.assertEqual(count, 1)
        self.assertEqual(
            expanded,
            "[研究] <|speaker:0|> SpaceX <|phoneme_start|>yan2<|phoneme_end|><|phoneme_start|>jiu4<|phoneme_end|> "
            "<|phoneme_start|>yan2<|phoneme_end|>",
        )
        self.assertEqual(remaining, [{"items": [{"key": "SpaceX", "value": "Space X", "type": "alias"}]}])


class OverrideTest(unittest.TestCase):
    def test_cross_dictionary_duplicate_is_info_not_warning(self):
        errors, warnings, info = [], [], []
        data = rules(("恶心", "e3 xin1")) + rules(("恶心", "e4 xin1"))
        fish_dict.validate(data, errors, warnings, info)
        self.assertEqual(warnings, [])
        self.assertTrue(any("earlier dictionary" in line for line in info))

    def test_case_insensitive_rule_overrides_later_case_sensitive_key(self):
        errors, warnings, info = [], [], []
        data = rules(("SQL", "first")) + rules(("SQL", "second"), case_sensitive=True)
        fish_dict.validate(data, errors, warnings, info)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(len(info), 1)
        self.assertIn("1 key(s) also appear in an earlier dictionary", info[0])


try:
    import pypinyin  # noqa: F401
    import opencc  # noqa: F401
    HAVE_PINYIN = True
except ImportError:
    HAVE_PINYIN = False


@unittest.skipUnless(HAVE_PINYIN, "needs pypinyin and opencc")
class PolyphoneBuilderTest(unittest.TestCase):
    def test_build_applies_phrase_fixes_and_filters_boundary_traps(self):
        import build_zh_dict as b

        entries = {
            "还款": "hái kuǎn", "还清": "huán qīng", "还给": "huán gěi", "并重": "bìng zhòng",
            "还原": "huán yuán", "只当": "zhǐ dàng", "行会": "háng huì", "干重": "gān zhòng",
            "上行": "shàng háng", "成行": "chéng háng", "上调": "shàng diào",
            "外传": "wài zhuàn", "大乐": "dà lè", "小调": "xiǎo diào",
            "偿还": "cháng huán", "还有人": "hái yǒu rén", "重要": "zhòng yào", "重新": "chóng xīn",
        }
        with tempfile.TemporaryDirectory() as d:
            phrases, freq = Path(d, "pinyin.txt"), Path(d, "freq.txt")
            phrases.write_text("".join(f"{w}: {r}\n" for w, r in entries.items()), encoding="utf-8")
            freq.write_text("".join(f"{w} 100 n\n" for w in entries), encoding="utf-8")
            args = SimpleNamespace(phrases=phrases, freq=freq, min_freq=100, min_share=0.0, max_rules=5000,
                                   extra_chars="还重行干只调传乐", skip_chars="")
            result = {r["key"]: r["value"] for r in b.build(args)["items"]}
        self.assertEqual(result, {
            "还款": "huan2 kuan3", "還款": "huan2 kuan3",
            "偿还": "chang2 huan2", "償還": "chang2 huan2",
            "还有人": "hai2 you3 ren2", "還有人": "hai2 you3 ren2",
            "重要": "zhong4 yao4", "重新": "chong2 xin1",
        })

    def test_merged_chars_ignores_unreadable_variants_and_extension_targets(self):
        import build_zh_dict as b

        self.assertTrue({"干", "发", "脏"} <= b.merged_chars())
        conversions = {"乾": "干", "錈": "𨥂"}
        converter = SimpleNamespace(convert=lambda ch: conversions.get(ch, ch))
        pinyin = {"干": "gan1", "錈": "juan3", "𨥂": "mi2"}
        with patch.object(b, "OpenCC", return_value=converter), \
             patch.object(b, "pinyin", new=lambda ch, **_: [[pinyin.get(ch, ch)]]):
            self.assertEqual(b.merged_chars(), set())

    def test_build_retains_char_when_all_surviving_entries_differ_from_default(self):
        import build_zh_dict as b

        entries = {"还款": "hái kuǎn", "归还": "guī huán", "偿还": "cháng huán"}
        with tempfile.TemporaryDirectory() as d:
            phrases, freq = Path(d, "pinyin.txt"), Path(d, "freq.txt")
            phrases.write_text("".join(f"{w}: {r}\n" for w, r in entries.items()), encoding="utf-8")
            freq.write_text("".join(f"{w} 100 n\n" for w in entries), encoding="utf-8")
            args = SimpleNamespace(phrases=phrases, freq=freq, min_freq=100, min_share=0.0, max_rules=5000,
                                   extra_chars="还", skip_chars="")
            out = b.build(args)
        self.assertIn("还", out["_chars"])
        self.assertEqual({r["key"]: r["value"] for r in out["items"]},
                         {"还款": "huan2 kuan3", "還款": "huan2 kuan3",
                          "归还": "gui1 huan2", "歸還": "gui1 huan2",
                          "偿还": "chang2 huan2", "償還": "chang2 huan2"})


@unittest.skipUnless(HAVE_PINYIN, "needs pypinyin and opencc")
class TaiwanBuilderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import build_zh_tw_dict
        cls.b = build_zh_tw_dict
        cls.table = build_zh_tw_dict.bopomofo_table()

    def test_bopomofo_to_tone3(self):
        self.assertEqual(self.b.to_tone3("ㄌㄜˋ　ㄙㄜˋ", self.table), ["le4", "se4"])
        self.assertEqual(self.b.to_tone3("ㄊㄡˊ　˙ㄈㄚ", self.table), ["tou2", "fa5"])
        self.assertEqual(self.b.to_tone3("ㄒ丨ㄥ　ㄑ丨ˊ", self.table), ["xing1", "qi2"])
        self.assertEqual(self.b.to_tone3("ㄌㄩˋ", self.table), ["lv4"])

    def test_sandhi_only_difference_is_ignored(self):
        self.assertFalse(self.b.real_difference("一个", ["yi2", "ge4"], ["yi1", "ge4"]))
        self.assertTrue(self.b.real_difference("星期", ["xing1", "qi2"], ["xing1", "qi1"]))

    def test_usable_filters(self):
        self.assertFalse(self.b.usable("和", ["han4"]))
        self.assertFalse(self.b.usable("睡着", ["shui4", "zhao2"]))
        self.assertTrue(self.b.usable("垃圾", ["le4", "se4"]))
        self.assertFalse(self.b.usable("一会", ["yi2", "hui3"]))
        self.assertFalse(self.b.usable("重重", ["zhong4", "zhong4"]))

    def collect(self, rows, **options):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "readings.csv")
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(("正體字形", "簡化字形", "臺灣音讀", "大陸音讀", "臺灣漢拼", "大陸漢拼"))
                writer.writerows(rows)
            return self.b.collect(path, self.table, **options)

    def test_collect_excludes_multireadings_even_if_rows_match_or_lack_mainland_values(self):
        found, ambiguous = self.collect((
            ("養生", "养生", "ㄧㄤˇ ㄕㄥ", "ㄧㄤˇ ㄕㄥ", "same", "same"),
            ("養生", "养生", "ㄧㄤˋ ㄕㄥ", "ㄧㄤˇ ㄕㄥ", "different", "same"),
            ("衣冠", "衣冠", "ㄧ ㄍㄨㄢ", "", "only-taiwan", ""),
            ("衣冠", "衣冠", "ㄧ ㄍㄨㄢˋ", "ㄧ ㄍㄨㄢ", "different", "same"),
            ("星期", "星期", "ㄒㄧㄥ ㄑㄧˊ", "ㄒㄧㄥ ㄑㄧ", "different", "same"),
        ))
        self.assertEqual(found, {"星期": "xing1 qi2"})
        self.assertCountEqual(ambiguous, ["养生", "衣冠"])

    def test_collect_uses_opencc_key_instead_of_mainland_variant(self):
        found, ambiguous = self.collect((
            ("從橫", "纵横", "ㄗㄨㄥ ㄏㄥˊ", "ㄗㄨㄥˋ ㄏㄥˊ", "different", "same"),
            ("沙拉寺", "色拉寺", "ㄕㄚ ㄌㄚ ㄙˋ", "ㄙㄜˋ ㄌㄚ ㄙˋ", "different", "same"),
        ))
        self.assertEqual(found, {"沙拉寺": "sha1 la1 si4"})
        self.assertEqual(ambiguous, [])

    def test_skip_neutral_only_keeps_syllable_and_full_tone_differences(self):
        rows = (
            ("時候", "时候", "ㄕˊ ㄏㄡˋ", "ㄕˊ ˙ㄏㄡ", "different", "same"),
            ("星期", "星期", "ㄒㄧㄥ ㄑㄧˊ", "ㄒㄧㄥ ㄑㄧ", "different", "same"),
            ("垃圾", "垃圾", "ㄌㄜˋ ㄙㄜˋ", "ㄌㄚ ˙ㄐㄧ", "different", "same"),
        )
        self.assertEqual(self.collect(rows)[0]["时候"], "shi2 hou4")
        self.assertEqual(self.collect(rows)[0]["時候"], "shi2 hou4")
        self.assertEqual(self.collect(rows, skip_neutral_only=True)[0],
                         {"星期": "xing1 qi2", "垃圾": "le4 se4"})

    def test_collect_emits_dual_script_and_skips_char_reading(self):
        rows = (
            ("廣播", "广播", "ㄍㄨㄤˇ ㄅㄛˋ", "ㄍㄨㄤˇ ㄅㄛ", "different", "same"),
            ("綜藝", "综艺", "ㄗㄨㄥˋ ㄧˋ", "ㄗㄨㄥ ㄧˋ", "different", "same"),
            ("企業", "企业", "ㄑㄧˋ ㄧㄝˋ", "ㄑㄧˇ ㄧㄝˋ", "different", "same"),
        )
        skip_cr = self.b.parse_skip_char_reading("播:bo4,综:zong4")
        found, _ = self.collect(rows, skip_char_reading=skip_cr)
        self.assertEqual(found, {"企业": "qi4 ye4", "企業": "qi4 ye4"})

    def test_load_freqs_merges_multiple_files(self):
        with tempfile.TemporaryDirectory() as d:
            f1, f2 = Path(d, "f1.txt"), Path(d, "f2.txt")
            f1.write_text("企业 50 n\n广播 100 n\n", encoding="utf-8")
            f2.write_text("企业 200 n\n伺服器 80 n\n", encoding="utf-8")
            merged = self.b.load_freqs([str(f1), str(f2)], 20)
        self.assertEqual(merged, {"企业": 200, "广播": 100, "伺服器": 80})


if __name__ == "__main__":
    unittest.main()
