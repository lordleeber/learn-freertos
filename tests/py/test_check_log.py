"""check_log.py 的測試。輸入照 docs/protocol.md 手寫，不經過韌體。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import check_log as cl  # noqa: E402


def line(seq, ms, evt, *args):
    body = ",".join([str(seq), str(ms), evt, *map(str, args)])
    x = 0
    for ch in body.encode():
        x ^= ch
    return f"${body}*{x:02X}"


def log(*events):
    """events: (ms, evt, args...)，序號自動編。"""
    return [line(i, *e) for i, e in enumerate(events)]


BOOT = (0, "BOOT", "qemu-h405", 168000000, 1)


class Parse(unittest.TestCase):
    def test_documented_example(self):
        r = cl.parse_line("$12,3400,LED,0,1*48")
        self.assertEqual((r.seq, r.ms, r.evt, r.args), (12, 3400, "LED", ("0", "1")))

    def test_rejects_bad_checksum(self):
        with self.assertRaises(cl.BadLine):
            cl.parse_line("$12,3400,LED,0,1*49")

    def test_rejects_malformed(self):
        for bad in ("", "$", "12,0,LED*00", "$1,2*1F", "$1,x,LED*00", "$1,2,LED", "$1,2,LED*zz"):
            with self.subTest(bad), self.assertRaises(cl.BadLine):
                cl.parse_line(bad)

    def test_rejects_too_long(self):
        with self.assertRaises(cl.BadLine):
            cl.parse_line(line(1, 2, "LED", "9" * 60))


class Stream(unittest.TestCase):
    def errs(self, lines, **kw):
        return cl.check(lines, **kw).errors

    def test_clean_log_passes(self):
        self.assertEqual(self.errs(log(BOOT, (200, "LED", 0, 1), (400, "LED", 0, 0))), [])

    def test_empty_log_fails(self):
        self.assertTrue(self.errs([]))

    def test_corrupt_line_fails(self):
        lines = log(BOOT, (200, "LED", 0, 1))
        lines[1] = lines[1].replace("LED", "LEE")
        self.assertTrue(any("檢查碼" in e for e in self.errs(lines)))

    def test_boot_text_is_skipped_only_when_told(self):
        lines = ["ESP-ROM:esp32c3-api1-20210207", "", "entry 0x403ce000"] + log(BOOT, (200, "LED", 0, 1))
        self.assertTrue(self.errs(lines))
        self.assertEqual(self.errs(lines, esp_idf=True), [])
        self.assertEqual(self.errs(lines[3:], esp_idf=True), [])  # 沒有開機訊息也可以

    def test_boot_text_must_end_at_boot(self):
        good = log(BOOT, (200, "LED", 0, 1), (400, "LED", 0, 0))
        # BOOT 之後再出現的雜訊、少了 BOOT、BOOT 壞掉，都不能當成開機訊息放過
        self.assertTrue(self.errs(["ESP-ROM", *good[:2], "abort() was called", good[2]], esp_idf=True))
        self.assertTrue(self.errs(["ESP-ROM", *good[1:]], esp_idf=True))
        self.assertTrue(self.errs(["ESP-ROM", good[0].replace("BOOT", "BOOX"), *good[1:]], esp_idf=True))
        self.assertTrue(self.errs(["ESP-ROM"], esp_idf=True))

    def test_line_numbers_count_the_boot_text(self):
        errors = self.errs(["ESP-ROM", "entry", *log(BOOT), "abort()"], esp_idf=True)
        self.assertTrue(any("第 4 行" in e for e in errors), errors)

    def test_reboot_fails_with_boot_text(self):
        once = ["ESP-ROM", *log(BOOT, (200, "LED", 0, 1))]
        self.assertTrue(any("重啟" in e for e in self.errs(once + once, esp_idf=True)))

    def test_missing_seq_fails(self):
        lines = log(BOOT, (200, "LED", 0, 1), (400, "LED", 0, 0))
        del lines[1]
        self.assertTrue(any("序號" in e for e in self.errs(lines)))

    def test_log_must_start_with_boot(self):
        self.assertTrue(any("BOOT" in e for e in self.errs(log((0, "LED", 0, 1)))))

    def test_second_boot_is_a_reset(self):
        lines = log(BOOT, (200, "LED", 0, 1)) + log(BOOT)
        self.assertTrue(any("重啟" in e for e in self.errs(lines)))

    def test_time_going_backwards_fails(self):
        self.assertTrue(any("時間" in e for e in self.errs(log(BOOT, (200, "LED", 0, 1), (199, "LED", 1, 1)))))

    def test_unknown_event_fails(self):
        self.assertTrue(any("不認得" in e for e in self.errs(log(BOOT, (1, "NOPE")))))

    def test_bad_arguments_are_reported_not_crashed_on(self):
        for bad in ((5, "LED", "x", 1), (5, "LED", 7, 1), (5, "LED", 0, 2), (5, "LED", 1), (5, "BTN", "")):
            with self.subTest(bad):
                r = cl.check(log(BOOT, bad), presses=[(1, 2)], gpio=[])
                self.assertTrue(any("參數" in e for e in r.errors))

    def test_wrong_protocol_version_fails(self):
        self.assertTrue(any("版本" in e for e in self.errs(log((0, "BOOT", "x", 1, 2)))))


class Buttons(unittest.TestCase):
    PRESSES = [(100, 120), (300, 320), (500, 520)]

    def run_(self, *events, allow=False):
        return cl.check(log(BOOT, *events, (1000, "LED", 0, 1)), presses=self.PRESSES,
                        allow_missed_in_work=allow)

    def test_all_received(self):
        r = self.run_((105, "BTN", 1), (121, "BTN", 0), (300, "BTN", 1), (321, "BTN", 0),
                      (520, "BTN", 1), (521, "BTN", 0))
        self.assertEqual(r.errors, [])
        self.assertEqual((r.pressed, r.received, r.missed), (3, 3, []))

    def test_missed_fails_by_default(self):
        r = self.run_((105, "BTN", 1), (121, "BTN", 0), (505, "BTN", 1), (521, "BTN", 0))
        self.assertEqual(r.missed, [(300, 320)])
        self.assertTrue(any("漏接" in e for e in r.errors))

    def test_missed_inside_work_is_known_defect_when_allowed(self):
        ev = [(105, "BTN", 1), (121, "BTN", 0), (290, "WORK", 1), (340, "WORK", 0),
              (505, "BTN", 1), (521, "BTN", 0)]
        self.assertEqual(self.run_(*ev, allow=True).errors, [])
        self.assertTrue(self.run_(*ev, allow=False).errors)

    def test_missed_outside_work_is_never_allowed(self):
        r = self.run_((105, "BTN", 1), (121, "BTN", 0), (310, "WORK", 1), (360, "WORK", 0),
                      (505, "BTN", 1), (521, "BTN", 0), allow=True)
        self.assertTrue(any("無法用阻塞工作解釋" in e for e in r.errors))

    def test_missed_press_ending_right_after_work_is_explained(self):
        # WORK,0 之後主迴圈先睡 1 ms 才讀按鍵，所以在 e+1 放開（不含）的按鍵也看不到
        base = [(105, "BTN", 1), (121, "BTN", 0), (290, "WORK", 1)]
        tail = [(505, "BTN", 1), (521, "BTN", 0)]
        self.assertEqual(self.run_(*base, (319, "WORK", 0), *tail, allow=True).errors, [])
        self.assertTrue(self.run_(*base, (318, "WORK", 0), *tail, allow=True).errors)

    def test_lost_release_fails(self):
        r = self.run_((105, "BTN", 1), (300, "BTN", 1), (321, "BTN", 0), (505, "BTN", 1), (521, "BTN", 0))
        self.assertTrue(any("沒有交替" in e for e in r.errors))

    def test_release_reported_before_it_happened_fails(self):
        r = self.run_((105, "BTN", 1), (110, "BTN", 0), (300, "BTN", 1), (321, "BTN", 0),
                      (505, "BTN", 1), (521, "BTN", 0))
        self.assertTrue(any("太早" in e for e in r.errors))

    def test_release_without_press_fails(self):
        r = self.run_((50, "BTN", 0), (105, "BTN", 1), (121, "BTN", 0), (300, "BTN", 1), (321, "BTN", 0),
                      (505, "BTN", 1), (521, "BTN", 0))
        self.assertTrue(any("沒有交替" in e for e in r.errors))

    def test_spurious_press_fails(self):
        r = self.run_((105, "BTN", 1), (121, "BTN", 0), (200, "BTN", 1), (210, "BTN", 0),
                      (300, "BTN", 1), (321, "BTN", 0), (505, "BTN", 1), (521, "BTN", 0))
        self.assertTrue(any("多出" in e for e in r.errors))

    def test_release_that_never_comes_fails(self):
        r = self.run_((105, "BTN", 1), (121, "BTN", 0), (300, "BTN", 1), (321, "BTN", 0), (505, "BTN", 1))
        self.assertTrue(any("沒有回報放開" in e for e in r.errors))

    def test_one_press_counted_twice_fails(self):
        r = self.run_((105, "BTN", 1), (110, "BTN", 0), (112, "BTN", 1), (121, "BTN", 0),
                      (300, "BTN", 1), (321, "BTN", 0), (505, "BTN", 1), (521, "BTN", 0))
        self.assertTrue(any("多出" in e for e in r.errors))

    def test_log_ending_before_last_press_fails(self):
        r = cl.check(log(BOOT, (105, "BTN", 1), (121, "BTN", 0)), presses=self.PRESSES)
        self.assertTrue(any("提早結束" in e for e in r.errors))


class Gpio(unittest.TestCase):
    INIT = ["GPIOC: unimplemented device write (size 4, offset 0x018, value 0x00002000)",
            "GPIOB: unimplemented device write (size 4, offset 0x018, value 0x00010000)"]
    LED0_ON = "GPIOC: unimplemented device write (size 4, offset 0x018, value 0x20000000)"
    LED1_ON = "GPIOB: unimplemented device write (size 4, offset 0x018, value 0x00000001)"
    NOISE = "GPIOC: unimplemented device write (size 4, offset 0x000, value 0x04000000)"
    LOG = log(BOOT, (200, "LED", 0, 1), (700, "LED", 1, 1))

    def errs(self, gpio):
        return cl.check(self.LOG, gpio=gpio).errors

    def test_matching_writes_pass(self):
        self.assertEqual(self.errs([*self.INIT, self.NOISE, self.LED0_ON, self.LED1_ON]), [])

    def test_extra_writes_after_log_end_are_fine(self):
        self.assertEqual(self.errs([*self.INIT, self.LED0_ON, self.LED1_ON, self.LED0_ON]), [])

    def test_claimed_but_not_written_fails(self):
        self.assertTrue(any("暫存器" in e for e in self.errs([*self.INIT, self.LED0_ON])))

    def test_wrong_polarity_fails(self):
        wrong = self.LED0_ON.replace("0x20000000", "0x00002000")
        self.assertTrue(self.errs([*self.INIT, wrong, self.LED1_ON]))

    def test_missing_init_fails(self):
        self.assertTrue(self.errs([self.LED0_ON, self.LED1_ON]))


class LedStats(unittest.TestCase):
    def test_half_periods(self):
        r = cl.check(log(BOOT, (200, "LED", 0, 1), (400, "LED", 0, 0), (650, "LED", 0, 1), (800, "LED", 0, 0)))
        self.assertEqual(r.led_intervals[0], [200, 250, 150])

    def test_toggle_must_alternate(self):
        r = cl.check(log(BOOT, (200, "LED", 0, 1), (400, "LED", 0, 1)))
        self.assertTrue(any("沒有交替" in e for e in r.errors))


class LedSchedule(unittest.TestCase):
    """--led-ms：第 n 次切換要在 n × 半週期 ±1 ms，寫進暫存器的次數也要對。"""

    @staticmethod
    def run_(toggles, work=(), end=1000, drop_writes=0, **kw):
        """toggles 是 [(ms, 編號)]，照時間排好；GPIO 紀錄照著產生，尾巴少寫 drop_writes 筆。"""
        state, events, gpio = {}, [], list(Gpio.INIT)
        for ms, led in toggles:
            state[led] = 1 - state.get(led, 0)
            events.append((ms, "LED", led, state[led]))
            value = {(0, 1): 1 << 29, (0, 0): 1 << 13, (1, 1): 1, (1, 0): 1 << 16}[led, state[led]]
            gpio.append(f"GPIO{'CB'[led]}: unimplemented device write (size 4, offset 0x018, value 0x{value:08x})")
        for s, e in work:
            events += [(s, "WORK", 1), (e, "WORK", 0)]
        events.sort(key=lambda e: e[0])
        lines = log(BOOT, *events, (end, "BEAT", 0))
        return cl.check(lines, gpio=gpio[:len(gpio) - drop_writes], led_ms=[200, 700], **kw)

    GOOD = [(200, 0), (400, 0), (600, 0), (700, 1), (800, 0)]

    def test_on_time_passes_and_counts_register_writes(self):
        r = self.run_(self.GOOD)
        self.assertEqual(r.errors, [])
        self.assertEqual(r.led_counts, {0: (4, 4, 0), 1: (1, 1, 0)})  # 紀錄、暫存器、最多晚幾 ms

    def test_toggle_due_at_the_very_end_is_optional(self):
        # 紀錄剛好在 1000 ms 結束，那一刻該切換的 LED 可能來不及收到
        self.assertEqual(self.run_([*self.GOOD, (1000, 0)]).errors, [])

    def test_counts_only_up_to_the_requested_time(self):
        # 收到 1000 ms，只算到 700 ms（含）：後面的切換與暫存器寫入都不能算進來
        r = self.run_(self.GOOD, count_ms=700)
        self.assertEqual((r.errors, r.led_counts), ([], {0: (3, 3, 0), 1: (1, 1, 0)}))

    def test_log_shorter_than_the_requested_time_fails(self):
        self.assertTrue(any("次數" in e for e in self.run_(self.GOOD, count_ms=2000).errors))

    def test_last_toggle_gets_the_same_tolerance_as_the_others(self):
        # 第 3 次該在 600 ms，晚 1 ms 才切換：在容差內，不能因為只算到 600 ms 就說它不見了
        r = self.run_([(200, 0), (400, 0), (601, 0)], end=690, count_ms=600)
        self.assertEqual((r.errors, r.led_counts[0]), ([], (3, 3, 1)))

    def test_last_toggle_delayed_past_the_end_by_work_is_explained(self):
        toggles = [(200, 0), (440, 0), (600, 0)]
        r = self.run_(toggles, work=[(390, 440)], end=690, count_ms=400, late_in_work=True)
        self.assertEqual((r.errors, r.led_counts[0]), ([], (2, 2, 40)))

    def test_too_many_toggles_fail(self):
        self.assertTrue(self.run_([(200, 0), (300, 0), (400, 0), (600, 0)], end=690).errors)

    def test_missing_toggle_fails(self):
        self.assertTrue(any("LED 0" in e and "次數" in e for e in self.run_(self.GOOD[:-1]).errors))

    def test_drift_fails_even_if_every_interval_is_close(self):
        r = self.run_([(202, 0), (404, 0), (606, 0), (700, 1), (808, 0)])
        self.assertTrue(any("LED 0" in e and "晚" in e for e in r.errors))
        self.assertEqual(r.led_counts[0][2], 8)

    def test_too_early_fails(self):
        self.assertTrue(self.run_([(150, 0), *self.GOOD[1:]]).errors)

    def test_missing_register_writes_fail(self):
        self.assertTrue(self.run_(self.GOOD, drop_writes=1).errors)

    LATE = [(200, 0), (440, 0), (600, 0), (700, 1), (800, 0)]

    def test_late_toggle_during_work_is_explained_only_when_asked(self):
        self.assertTrue(self.run_(self.LATE, work=[(390, 440)]).errors)
        r = self.run_(self.LATE, work=[(390, 440)], late_in_work=True)
        self.assertEqual((r.errors, r.led_counts[0][2]), ([], 40))

    def test_late_toggle_without_matching_work_is_never_explained(self):
        for work in ([], [(300, 350)], [(390, 420)], [(410, 440)]):
            with self.subTest(work):
                r = self.run_(self.LATE, work=work, late_in_work=True)
                self.assertTrue(any("無法用阻塞工作解釋" in e for e in r.errors))


class LedRate(unittest.TestCase):
    """每次按下，LED 0 在 200 與 100 ms 之間切換。新的週期從下一次等待開始算。"""

    @staticmethod
    def run_(*events, **kw):
        return cl.check(log(BOOT, *events, (900, "BEAT", 0)), led_ms=[200, 700], count_ms=800, **kw)

    HEAD = [(200, "LED", 0, 1), (250, "BTN", 1), (250, "RATE", 0, 100), (270, "BTN", 0)]
    LED1 = (700, "LED", 1, 1)

    def test_new_rate_applies_after_the_wait_already_running(self):
        r = self.run_(*self.HEAD, (400, "LED", 0, 0), (500, "LED", 0, 1), (600, "LED", 0, 0),
                      (700, "LED", 0, 1), self.LED1, (800, "LED", 0, 0))
        self.assertEqual((r.errors, r.led_counts[0]), ([], (6, 0, 0)))

    def test_led_that_ignores_the_new_rate_fails(self):
        r = self.run_(*self.HEAD, (400, "LED", 0, 0), (600, "LED", 0, 1), self.LED1, (800, "LED", 0, 0))
        self.assertTrue(any("LED 0" in e for e in r.errors))

    def test_order_within_the_same_millisecond_decides(self):
        after = [(200, "LED", 0, 1), (400, "LED", 0, 0), (400, "BTN", 1), (400, "RATE", 0, 100), (420, "BTN", 0)]
        self.assertEqual(self.run_(*after, (600, "LED", 0, 1), (700, "LED", 0, 0), self.LED1, (800, "LED", 0, 1)).errors, [])
        before = [(200, "LED", 0, 1), (400, "BTN", 1), (400, "RATE", 0, 100), (400, "LED", 0, 0), (420, "BTN", 0)]
        self.assertEqual(self.run_(*before, (500, "LED", 0, 1), (600, "LED", 0, 0), (700, "LED", 0, 1), self.LED1,
                                   (800, "LED", 0, 0)).errors, [])

    def test_every_press_must_change_the_rate(self):
        steady = [(t, "LED", 0, i % 2) for i, t in enumerate(range(200, 801, 200), 1)]
        for extra in ([(250, "BTN", 1), (270, "BTN", 0)],  # 按了沒換
                      [(250, "BTN", 1), (250, "RATE", 0, 200), (270, "BTN", 0)],  # 說換了，其實還是 200
                      [(250, "RATE", 0, 200)],  # 沒按卻換，而且值沒有變
                      ):
            with self.subTest(extra):
                events = sorted([*steady, *extra, self.LED1], key=lambda e: e[0])
                self.assertTrue(any("頻率" in e for e in self.run_(*events).errors))


    def test_led_command_may_change_the_rate_without_a_press(self):
        """led 命令先送 RATE，緊接著就是它的回應。"""
        steady = [(200, "LED", 0, 1), (400, "LED", 0, 0), (700, "LED", 0, 1), self.LED1]
        ok = [(250, "RATE", 0, 300), (250, "RSP", 0, "OK", "led", 300)]
        r = self.run_(*sorted([*steady, *ok], key=lambda e: e[0]))
        self.assertEqual(r.errors, [])
        # 同一個值再設一次：不送 RATE，只有回應
        same = [(450, "RSP", 1, "OK", "led", 300)]
        self.assertEqual(self.run_(*sorted([*steady, *ok, *same], key=lambda e: e[0])).errors, [])
        # 按下和 led 命令撞在一起，值又剛好相同：RATE 可能是按鍵造成的，也可能是命令造成的，兩種都合理
        press, up = (250, "BTN", 1), (270, "BTN", 0)
        for events, half in (([press, (250, "RATE", 0, 100), (250, "RSP", 0, "OK", "led", 100), up], 100),
                             ([press, (250, "RATE", 0, 100), (250, "RSP", 0, "OK", "led", 100), (251, "RATE", 0, 200), up], 200)):
            with self.subTest(half):
                led = [(200, "LED", 0, 1)] + [(t, "LED", 0, i % 2) for i, t in enumerate(range(400, 801, half))]
                r = self.run_(*sorted([*led, *events, self.LED1], key=lambda e: e[0]))
                self.assertEqual(r.errors, [])
        for name, extra in {"說好了卻沒換": [(250, "RSP", 0, "OK", "led", 300)],
                            "換成別的值": [(250, "RATE", 0, 300), (250, "RSP", 0, "OK", "led", 250)],
                            "中間隔著別的事件": [(250, "RATE", 0, 300), (250, "BEAT", 0), (250, "RSP", 0, "OK", "led", 300)],
                            }.items():
            with self.subTest(name):
                r = self.run_(*sorted([*steady, *extra], key=lambda e: e[0]))
                self.assertTrue(any("頻率" in e for e in r.errors))


class Commands(unittest.TestCase):
    """PC 送了哪些命令、每一條應該得到什麼回應，PC 端都知道。"""

    SENT = [["led 250\n", ["OK", "led", 250]], ["\r\n", None], ["hepl\n", ["UNKNOWN", "-", 0]], ["stat\n", ["OK", "stat", 0]]]
    BYTES = 8 + 2 + 5 + 5
    LED = [(10, "RATE", 0, 250), (10, "RSP", 0, "OK", "led", 250)]
    BAD = (11, "RSP", 1, "UNKNOWN", "-", 0)
    STAT = [(12, "RSP", 2, "OK", "stat", 0), (13, "STAT", 13000, 1, 5000, 5000), (13, "TASK", "IDLE", 300, 13000)]

    def run_(self, *events, rx=(BYTES, 0, 0), sent=SENT, **kw):
        tail = [(13, "RX", *rx)] if rx else []
        return cl.check(log(BOOT, *events, *tail), commands=sent, **kw)

    def errs(self, *events, **kw):
        return self.run_(*events, **kw).errors

    def test_every_command_answered_correctly(self):
        r = self.run_(*self.LED, self.BAD, *self.STAT)
        self.assertEqual((r.errors, r.commands, r.replies), ([], 3, 3))

    def test_missing_reply_fails(self):
        self.assertTrue(any("回應" in e for e in self.errs(*self.LED, self.BAD)))

    def test_wrong_reply_fails_and_shows_the_command(self):
        wrong = (11, "RSP", 1, "ARG", "led", 0)
        self.assertTrue(any("hepl" in e for e in self.errs(*self.LED, wrong, *self.STAT)))

    def test_extra_or_repeated_reply_fails(self):
        extra = (14, "RSP", 3, "OK", "help", 0)
        self.assertTrue(any("回應" in e for e in self.errs(*self.LED, self.BAD, *self.STAT, extra)))

    def test_reply_numbers_must_be_consecutive(self):
        skipped = (11, "RSP", 2, "UNKNOWN", "-", 0)
        self.assertTrue(any("編號" in e for e in self.errs(*self.LED, skipped, *self.STAT)))

    def test_byte_count_must_match_what_was_sent(self):
        good = [*self.LED, self.BAD, *self.STAT]
        self.assertTrue(any("bytes" in e for e in self.errs(*good, rx=(self.BYTES - 1, 0, 0))))
        self.assertTrue(any("RX" in e for e in self.errs(*good, rx=None)))

    def test_lost_bytes_fail_unless_expected(self):
        good = [*self.LED, self.BAD, *self.STAT]
        self.assertTrue(any("丟掉" in e for e in self.errs(*good, rx=(self.BYTES, 1, 0))))
        self.assertTrue(any("硬體" in e for e in self.errs(*good, rx=(self.BYTES, 0, 1))))

    def test_stat_must_be_followed_by_a_report(self):
        self.assertTrue(any("狀態回報" in e for e in self.errs(*self.LED, self.BAD, self.STAT[0])))

    def test_help_lists_every_command(self):
        sent = [["help\n", ["OK", "help", 0]], ["stat\n", ["OK", "stat", 0]]]
        head = (10, "RSP", 0, "OK", "help", 0)
        stat = [(12, "RSP", 1, "OK", "stat", 0), *self.STAT[1:]]
        usage = [(10, "HELP", u) for u in ("help", "stat", "led <20-10000>", "fault <stack|heap|cpu|assert>")]
        self.assertEqual(self.errs(head, *usage, *stat, sent=sent, rx=(10, 0, 0)), [])
        self.assertTrue(any("help" in e for e in self.errs(head, *usage[1:], *stat, sent=sent, rx=(10, 0, 0))))

    # ---- 故意送太快：字會丟掉，但不能執行到沒有送過的命令 ----

    FLOOD = [[f"led {v}\n", ["OK", "led", v]] for v in (300, 301, 302, 303)] + [["stat\n", ["OK", "stat", 0]]]
    FLOOD_BYTES = 8 * 4 + 5

    def flood(self, *led, rx=(FLOOD_BYTES, 9, 0)):
        """led：每一筆是收到的毫秒數，None 代表 GARBLED。"""
        events, n = [], 0
        for v in led:
            if v:
                events += [(10, "RATE", 0, v), (10, "RSP", n, "OK", "led", v)]
            else:
                events.append((10, "RSP", n, "GARBLED", "-", 0))
            n += 1
        events += [(12, "RSP", n, "OK", "stat", 0), *self.STAT[1:]]
        return self.run_(*events, rx=rx, sent=self.FLOOD, expect_lost=True)

    def test_flood_with_honest_losses_passes(self):
        r = self.flood(300, None, 303)
        self.assertEqual((r.errors, r.replies, r.rx), ([], 4, (self.FLOOD_BYTES, 9, 0)))

    def test_flood_must_not_run_a_command_nobody_sent(self):
        self.assertTrue(any("沒有送過" in e for e in self.flood(300, None, 30).errors))

    def test_flood_must_keep_the_order(self):
        self.assertTrue(any("沒有送過" in e for e in self.flood(302, None, 301).errors))

    def test_flood_without_losses_tests_nothing(self):
        self.assertTrue(any("一個字都沒丟" in e for e in self.flood(300, 301, 302, 303, rx=(self.FLOOD_BYTES, 0, 0)).errors))

    def test_flood_losing_commands_silently_fails(self):
        self.assertTrue(any("GARBLED" in e for e in self.flood(300, 303).errors))


class Exti(unittest.TestCase):
    """EXTI 事件：收下、略過、丟掉、處理。PC 端知道實際送了哪些邊緣，拿來對。"""

    # 一次按鍵，按下時抖一下：下降 2 次、上升 2 次
    EDGES = [(100800, 0), (101800, 1), (102800, 0), (120800, 1), (500800, 0), (501800, 1)]

    @staticmethod
    def run_(*exti, **kw):
        return cl.check(log(BOOT, (107, "BTN", 1), (107, "RATE", 0, 100), (125, "BTN", 0), (125, "EXTI", *exti)),
                        edges=Exti.EDGES, **kw)

    def test_counts_match_the_edges_so_far(self):
        r = self.run_(2, 2, 0, 2, 0)
        self.assertEqual((r.errors, r.exti), ([], (2, 2, 0, 2, 0)))

    def test_wrong_direction_counted_as_a_press_fails(self):
        self.assertTrue(any("邊緣" in e for e in self.run_(4, 0, 0, 4, 0).errors))

    def test_missing_edge_fails(self):
        self.assertTrue(any("邊緣" in e for e in self.run_(1, 2, 0, 1, 0).errors))

    def test_dropped_messages_fail_unless_expected(self):
        self.assertTrue(any("queue" in e for e in self.run_(2, 2, 1, 1, 0).errors))
        self.assertEqual(self.run_(2, 2, 1, 1, 0, expect_drops=True).errors, [])
        self.assertTrue(any("queue" in e for e in self.run_(2, 2, 0, 2, 0, expect_drops=True).errors))

    def test_silently_lost_message_fails(self):
        # 收下 2 個、處理 1 個、又說沒有丟掉
        self.assertTrue(any("對不起來" in e for e in self.run_(2, 2, 0, 1, 0).errors))

    def test_edge_still_waiting_in_the_queue_is_not_lost(self):
        # 送 BTN 的時候又來一個邊緣：收下了、還沒處理，但看得到它在 queue 裡
        self.assertEqual(self.run_(2, 2, 0, 1, 1).errors, [])
        self.assertTrue(any("對不起來" in e for e in self.run_(2, 2, 0, 3, 1).errors))

    def test_no_report_at_all_fails(self):
        lines = log(BOOT, (600, "BEAT", 0))
        self.assertTrue(any("EXTI" in e for e in cl.check(lines, edges=self.EDGES).errors))


class Beats(unittest.TestCase):
    """心跳每 500 ms 一筆，第一筆在 500 ms，編號從 0 開始。"""

    @staticmethod
    def beats(times):
        return log(BOOT, *((ms, "BEAT", i) for i, ms in enumerate(times)))

    def errs(self, lines, **kw):
        return cl.check(lines, beat_ms=500, **kw).errors

    def test_sixty_seconds_is_120_beats(self):
        r = cl.check(self.beats(range(500, 60001, 500)), beat_ms=500)
        self.assertEqual((r.errors, r.beats), ([], 120))

    def test_too_few_beats_fails(self):
        # 週期正確但中途就停了：最後時間由另一種事件撐到 60 秒
        lines = self.beats(range(500, 59001, 500))
        lines.append(line(len(lines), 60000, "LED", 0, 1))
        self.assertTrue(any("心跳應有" in e for e in self.errs(lines)))

    def test_no_beats_at_all_fails(self):
        self.assertTrue(any("心跳應有" in e for e in self.errs(log(BOOT, (60000, "LED", 0, 1)))))

    def test_wrong_period_fails_even_if_count_is_close(self):
        times = [*range(500, 5001, 500)]
        times[4] += 30
        self.assertTrue(any("間隔" in e for e in self.errs(self.beats(times))))

    def test_first_beat_late_fails(self):
        self.assertTrue(any("間隔" in e for e in self.errs(self.beats([900, 1400, 1900]))))

    def test_skipped_beat_number_fails(self):
        lines = log(BOOT, (500, "BEAT", 0), (1000, "BEAT", 2))
        self.assertTrue(any("心跳編號" in e for e in self.errs(lines)))

    def test_beat_number_must_be_a_number(self):
        self.assertTrue(any("參數" in e for e in self.errs(log(BOOT, (500, "BEAT", "x")))))


class Asserts(unittest.TestCase):
    HALT = [(0, "FAULT", "ASSERT", "main"), (0, "ASSERT", "port.c", 343)]
    LINES = log(BOOT, *HALT)

    def test_assert_fails_and_says_where(self):
        self.assertTrue(any("port.c:343" in e for e in cl.check(self.LINES).errors))

    def test_expected_assert_passes(self):
        self.assertEqual(cl.check(self.LINES, expect_assert="port.c:343").errors, [])

    def test_assert_somewhere_else_fails(self):
        for other in ("port.c:342", "tasks.c:343"):
            with self.subTest(other):
                self.assertTrue(cl.check(self.LINES, expect_assert=other).errors)

    def test_expected_assert_missing_fails(self):
        self.assertTrue(cl.check(log(BOOT, (500, "BEAT", 0)), expect_assert="port.c:343").errors)

    def test_firmware_must_stop_after_assert(self):
        lines = log(BOOT, *self.HALT, (500, "BEAT", 0))
        self.assertTrue(any("沒有停住" in e for e in cl.check(lines, expect_assert="port.c:343").errors))

    def test_assert_without_saying_who_fails(self):
        lines = log(BOOT, self.HALT[1])
        self.assertTrue(any("沒有先說" in e for e in cl.check(lines, expect_assert="port.c:343").errors))

    def test_line_cut_short_by_the_assert_is_reported(self):
        lines = [line(0, *BOOT), "$1,500,BE", line(2, 500, "FAULT", "ASSERT", "isr22"),
                 line(3, 500, "ASSERT", "port.c", 888)]
        errors = cl.check(lines).errors
        self.assertTrue(any("格式不對" in e for e in errors))
        self.assertTrue(any("port.c:888" in e for e in errors))


class Faults(unittest.TestCase):
    """FAULT 說種類與 task，後面跟著這一種的細節，然後就停住。"""

    STACK = [(900, "FAULT", "STACK", "culprit"), (900, "REGS", "08001234", "08000abd"),
             (900, "FSR", "00000082", "40000000", "20000410")]
    CPU = [(900, "FAULT", "CPU", "culprit"), *STACK[1:]]
    HEAP = [(900, "FAULT", "HEAP", "culprit"), (900, "HEAP", 8728, 8700)]
    ASSERT = [(900, "FAULT", "ASSERT", "culprit"), (900, "ASSERT", "work.c", 12)]

    def errs(self, events, **kw):
        return cl.check(log(BOOT, *events), **kw).errors

    def test_each_kind_is_recognised_with_its_task(self):
        for kind in ("STACK", "CPU", "HEAP", "ASSERT"):
            with self.subTest(kind):
                self.assertEqual(self.errs(getattr(self, kind), expect_fault=f"{kind}:culprit"), [])

    def test_fault_is_an_error_unless_expected(self):
        for kind in ("STACK", "CPU", "HEAP", "ASSERT"):
            with self.subTest(kind):
                self.assertTrue(any(kind in e and "culprit" in e for e in self.errs(getattr(self, kind))))

    def test_wrong_kind_or_wrong_task_fails(self):
        self.assertTrue(self.errs(self.STACK, expect_fault="CPU:culprit"))
        self.assertTrue(self.errs(self.STACK, expect_fault="STACK:work"))

    def test_no_fault_when_one_is_expected_fails(self):
        self.assertTrue(self.errs([(500, "BEAT", 0)], expect_fault="STACK:culprit"))

    def test_details_must_follow_and_match_the_kind(self):
        self.assertTrue(any("細節" in e for e in self.errs(self.STACK[:1], expect_fault="STACK:culprit")))
        self.assertTrue(any("細節" in e for e in self.errs([self.STACK[0], self.HEAP[1]], expect_fault="STACK:culprit")))

    def test_firmware_must_stop_after_the_details(self):
        self.assertTrue(any("沒有停住" in e for e in
                            self.errs([*self.STACK, (1000, "BEAT", 0)], expect_fault="STACK:culprit")))

    def test_expected_assert_still_checks_the_line_and_accepts_the_fault_header(self):
        self.assertEqual(self.errs(self.ASSERT, expect_assert="work.c:12"), [])
        self.assertTrue(self.errs(self.ASSERT, expect_assert="work.c:13"))

    def test_line_and_task_can_be_expected_together(self):
        self.assertEqual(self.errs(self.ASSERT, expect_assert="work.c:12", expect_fault="ASSERT:culprit"), [])
        self.assertTrue(self.errs(self.ASSERT, expect_assert="work.c:13", expect_fault="ASSERT:culprit"))
        self.assertTrue(self.errs(self.ASSERT, expect_assert="work.c:12", expect_fault="ASSERT:main"))

    def test_registers_must_be_eight_hex_digits(self):
        bad = [self.STACK[0], (900, "REGS", "8001234", "08000abd"), self.STACK[2]]
        self.assertTrue(any("參數" in e for e in self.errs(bad, expect_fault="STACK:culprit")))


class Status(unittest.TestCase):
    """STAT 開頭，後面每個 task 一行 TASK。"""

    @staticmethod
    def report(ms, work=150000, idle=849000, margin=400, n=2, window=1000000):
        return [(ms, "STAT", window, n, 8728, 8700), (ms, "TASK", "work", margin, work), (ms, "TASK", "IDLE", 300, idle)]

    def run_(self, *reports, **kw):
        kw.setdefault("min_status", 2)
        return cl.check(log(BOOT, *(e for r in reports for e in r)), **kw)

    def test_two_good_reports_pass(self):
        r = self.run_(self.report(1000), self.report(2000, margin=380))
        self.assertEqual(r.errors, [])
        self.assertEqual(r.tasks["work"], (380, 15.0, 15.0))  # 最小餘裕、CPU 最低與最高 %

    def test_too_few_reports_fail(self):
        self.assertTrue(any("狀態回報" in e for e in self.run_(self.report(1000)).errors))

    def test_cpu_total_must_be_100_percent_within_1(self):
        self.assertTrue(any("CPU" in e for e in self.run_(self.report(1000), self.report(2000, idle=835000)).errors))
        self.assertTrue(any("CPU" in e for e in self.run_(self.report(1000), self.report(2000, idle=865000)).errors))

    def test_microseconds_must_match_the_milliseconds(self):
        # 兩個計時器各走各的，少算的那一段會一起從分子與分母消失，百分比看不出來
        short = self.report(2000, window=870000, work=130500, idle=739500)
        self.assertTrue(any("微秒" in e for e in self.run_(self.report(1000), short).errors))

    def test_short_window_allows_a_whole_millisecond(self):
        """stat 命令隨時可以來，兩次回報可能只差幾毫秒。時間戳記只到毫秒，本來就會差 1。"""
        def short(us):
            return [(1003, "STAT", us, 1, 8728, 8700), (1003, "TASK", "IDLE", 300, us)]
        self.assertEqual(self.run_(self.report(1000), short(2100)).errors, [])
        self.assertTrue(any("微秒" in e for e in self.run_(self.report(1000), short(1400)).errors))

    def test_short_window_allows_the_reporting_task_to_miss_its_own_last_slice(self):
        """核心在換 task 時才記帳，正在回報的 task 從醒來到讀計數的那一小段還沒記上。5 秒裡看不出來，2 ms 裡很明顯。"""
        def short(idle):
            return [(1002, "STAT", 2000, 1, 8728, 8700), (1002, "TASK", "IDLE", 300, idle)]
        self.assertEqual(self.run_(self.report(1000), short(1700)).errors, [])
        self.assertTrue(any("CPU" in e for e in self.run_(self.report(1000), short(1400)).errors))
        self.assertTrue(any("CPU" in e for e in self.run_(self.report(1000), short(2600)).errors))

    def test_first_report_of_esp_idf_may_include_the_time_before_the_scheduler(self):
        def short(ms, us, idle):
            return [(ms, "STAT", us, 1, 8728, 8700), (ms, "TASK", "IDLE", 300, idle)]
        first = short(6, 23250, 22600)
        self.assertTrue(self.run_(first, self.report(1006)).errors)
        self.assertEqual(self.run_(first, self.report(1006), esp_idf=True).errors, [])
        # 只能多算，不能少算；差太多，或不是第一次，也不能放過
        self.assertTrue(self.run_(short(1000, 945000, 945000), self.report(2000), esp_idf=True).errors)
        self.assertTrue(self.run_(short(1000, 1000000, 1045000), self.report(2000), esp_idf=True).errors)
        self.assertTrue(self.run_(short(6, 260000, 260000), self.report(1006), esp_idf=True).errors)
        self.assertTrue(self.run_(self.report(1000), short(1006, 23250, 22600), esp_idf=True).errors)

    def test_no_stack_left_fails(self):
        self.assertTrue(any("stack" in e for e in self.run_(self.report(1000), self.report(2000, margin=0)).errors))

    def test_missing_task_line_fails(self):
        self.assertTrue(any("少了" in e for e in self.run_(self.report(1000, n=3), self.report(2000), self.report(3000)).errors))

    def test_report_cut_off_by_the_end_of_the_log_is_not_counted(self):
        r = self.run_(self.report(1000), self.report(2000), self.report(3000)[:2])
        self.assertEqual(r.errors, [])

    def test_task_line_without_a_header_fails(self):
        self.assertTrue(self.run_(self.report(1000), self.report(2000), [(2500, "TASK", "work", 1, 1), (2600, "BEAT", 0)]).errors)

    def test_other_tasks_may_send_events_in_between(self):
        a, b = self.report(1000), self.report(2000)
        self.assertEqual(self.run_(a, [b[0], (2000, "BEAT", 0), *b[1:]]).errors, [])


class Inversion(unittest.TestCase):
    """三個 task 每一輪各做一次。low 拿著鎖的時候 high 要等；mid 不用鎖，但比 low 急。"""

    @staticmethod
    def semaphore(t, mid=20):  # mid 插在 low 前面，high 跟著一起等
        return [(t, "STEP", "low", "WANT", 2), (t, "STEP", "low", "HOLD", 2), (t + 2, "STEP", "high", "WANT", 4),
                (t + 4, "STEP", "mid", "RUN", 3), (t + 4 + mid, "STEP", "mid", "DONE", 3),
                (t + 10 + mid, "STEP", "low", "DONE", 2), (t + 10 + mid, "STEP", "high", "HOLD", 4),
                (t + 11 + mid, "STEP", "high", "DONE", 4)]

    @staticmethod
    def mutex(t, mid=20):  # low 暫時變成 4，mid 插不進來
        return [(t, "STEP", "low", "WANT", 2), (t, "STEP", "low", "HOLD", 2), (t + 2, "STEP", "high", "WANT", 4),
                (t + 10, "STEP", "low", "DONE", 4), (t + 10, "STEP", "high", "HOLD", 4),
                (t + 11, "STEP", "high", "DONE", 4), (t + 11, "STEP", "mid", "RUN", 3),
                (t + 11 + mid, "STEP", "mid", "DONE", 3)]

    def run_(self, *rounds, **kw):
        return cl.check(log(BOOT, *(e for r in rounds for e in r)), **kw)

    def test_semaphore_rounds_are_inverted(self):
        r = self.run_(self.semaphore(200), self.semaphore(400), inversion="yes", min_rounds=2)
        self.assertEqual(r.errors, [])
        self.assertEqual((r.rounds, r.inverted, r.waits, r.low_prio), (2, 2, [28, 28], {2}))

    def test_mutex_rounds_are_not(self):
        r = self.run_(self.mutex(200), self.mutex(400), inversion="no", min_rounds=2)
        self.assertEqual(r.errors, [])
        self.assertEqual((r.rounds, r.inverted, r.waits, r.low_prio), (2, 0, [8, 8], {4}))

    def test_one_round_of_the_other_kind_fails(self):
        mixed = self.semaphore(200), self.mutex(400)
        self.assertTrue(any("反轉" in e for e in self.run_(*mixed, inversion="yes").errors))
        self.assertTrue(any("反轉" in e for e in self.run_(*mixed, inversion="no").errors))

    def test_too_few_rounds_fail(self):
        self.assertTrue(any("輪" in e for e in self.run_(self.mutex(200), inversion="no", min_rounds=2).errors))

    def test_round_cut_off_by_the_end_of_the_log_is_not_counted(self):
        r = self.run_(self.mutex(200), self.mutex(400)[:5], inversion="no", min_rounds=1)
        self.assertEqual((r.errors, r.rounds), ([], 1))

    def test_round_with_a_missing_step_fails(self):
        self.assertTrue(any("少了" in e for e in self.run_(self.mutex(200)[:-1], self.mutex(400), inversion="no").errors))

    def test_high_must_ask_while_low_is_holding(self):
        # high 沒有撞上 low 的話，兩種鎖都不會反轉，這一輪什麼都沒測到
        lucky = [(t, *rest) for t, *rest in self.mutex(200)]
        lucky.insert(5, lucky.pop(2))
        lucky = [(200 + i, *e[1:]) for i, e in enumerate(lucky)]
        self.assertTrue(any("沒有撞在一起" in e for e in self.run_(lucky, inversion="no").errors))


class Burst(unittest.TestCase):
    """每一批送 5 筆。queue 要一筆不少；notification 會少，但最新的一定在。"""

    @staticmethod
    def batch(t, first, got):
        return [(t, "ITEM", got[0]), (t + 4, "BURST", first, first + 4), *((t + 5, "ITEM", n) for n in got[1:])]

    @staticmethod
    def last(batches):  # 接在後面的那一批
        end = max(int(e[3]) for b in batches for e in b if e[1] == "BURST")
        return end + 1, end + 5

    def run_(self, burst, *batches):
        # 最後一批不算，所以補一批空的
        return cl.check(log(BOOT, *(e for b in batches for e in b), (900, "BURST", *self.last(batches))), burst=burst)

    def test_all_received(self):
        r = self.run_("all", self.batch(100, 0, [0, 1, 2, 3, 4]), self.batch(200, 5, [5, 6, 7, 8, 9]))
        self.assertEqual((r.errors, r.sent, r.got), ([], 10, 10))

    def test_missing_item_fails_when_all_are_expected(self):
        r = self.run_("all", self.batch(100, 0, [0, 1, 3, 4]))
        self.assertTrue(any("遺失 [2]" in e for e in r.errors))

    def test_newest_survives(self):
        r = self.run_("newest", self.batch(100, 0, [0, 3, 4]), self.batch(200, 5, [5, 8, 9]))
        self.assertEqual((r.errors, r.sent, r.got), ([], 10, 6))

    def test_newest_missing_fails(self):
        self.assertTrue(any("最新的" in e for e in self.run_("newest", self.batch(100, 0, [0, 3])).errors))

    def test_nothing_lost_fails_when_loss_is_expected(self):
        self.assertTrue(any("沒測到" in e for e in self.run_("newest", self.batch(100, 0, [0, 1, 2, 3, 4])).errors))

    def test_wrong_order_or_duplicate_fails(self):
        for got in ([0, 2, 1, 3, 4], [0, 1, 1, 2, 3, 4]):
            with self.subTest(got):
                self.assertTrue(any("順序" in e for e in self.run_("all", self.batch(100, 0, got)).errors))

    def test_a_whole_batch_missing_fails(self):
        r = self.run_("all", self.batch(100, 0, [0, 1, 2, 3, 4]), self.batch(300, 10, [10, 11, 12, 13, 14]))
        self.assertTrue(any("接不上" in e for e in r.errors))
        self.assertTrue(any("接不上" in e for e in self.run_("all", self.batch(100, 5, [5, 6, 7, 8, 9])).errors))

    def test_no_batches_fails(self):
        self.assertTrue(cl.check(log(BOOT, (1, "BEAT", 0)), burst="all").errors)


class Fpu(unittest.TestCase):
    # 31 個暫存器從 1～31 開始，每圈各加 step：496 + 31 * step * rounds
    GOOD = [(6, "FPU", 0, 1, 20000, 620496), (9, "FPU", 1, 2, 20000, 1240496)]

    def test_correct_sums_pass(self):
        self.assertEqual(cl.check(log(BOOT, *self.GOOD), min_fpu=1).errors, [])

    def test_wrong_sum_fails_without_being_asked(self):
        lines = log(BOOT, (6, "FPU", 0, 1, 20000, 620497))
        self.assertTrue(any("浮點" in e for e in cl.check(lines).errors))

    def test_each_task_must_report_enough(self):
        lines = log(BOOT, *self.GOOD, (12, "FPU", 0, 1, 20000, 620496))
        self.assertEqual(cl.check(lines, min_fpu=1).errors, [])
        self.assertTrue(any("task 1" in e for e in cl.check(lines, min_fpu=2).errors))


class Pressed(unittest.TestCase):
    """板子上由人或 PC 按鍵：沒有模擬器的時間表可以對，只知道一共按了幾次。"""
    # (收下, 略過, 丟掉, 處理, 排隊)。真的按鍵會彈跳，收下的邊緣比按的次數多
    GOOD = (BOOT, (100, "BTN", 1), (150, "BTN", 0), (150, "EXTI", 1, 0, 0, 1, 0),
            (300, "BTN", 1), (350, "BTN", 0), (350, "EXTI", 4, 0, 0, 4, 0))

    def errs(self, *events, pressed=2):
        return cl.check(log(*events), pressed=pressed).errors

    def test_exact_count_passes(self):
        self.assertEqual(self.errs(*self.GOOD), [])

    def test_one_less_or_one_more_fails(self):
        for n in (1, 3):
            self.assertTrue(any(f"按了 {n} 次" in e for e in self.errs(*self.GOOD, pressed=n)))

    def test_still_pressed_at_the_end_fails(self):
        self.assertTrue(any("放開" in e for e in self.errs(*self.GOOD[:5])))

    def test_dropped_edge_fails(self):
        self.assertTrue(any("丟掉 1" in e for e in self.errs(*self.GOOD[:-1], (350, "EXTI", 4, 0, 1, 3, 0))))

    def test_edge_that_went_nowhere_fails(self):
        self.assertTrue(any("對不起來" in e for e in self.errs(*self.GOOD[:-1], (350, "EXTI", 4, 0, 0, 3, 0))))

    def test_fewer_edges_than_presses_fails(self):
        self.assertTrue(any("邊緣" in e for e in self.errs(*self.GOOD[:-1], (350, "EXTI", 1, 0, 0, 1, 0))))

    def test_no_report_fails(self):
        self.assertTrue(self.errs(*[e for e in self.GOOD if e[1] != "EXTI"]))


class Hclk(unittest.TestCase):
    def test_only_the_expected_frequency_passes(self):
        lines = log((0, "BOOT", "esp32c3", 160000000, 1))
        self.assertEqual(cl.check(lines, hclk=160000000).errors, [])
        self.assertTrue(any("160000000" in e for e in cl.check(lines, hclk=80000000).errors))


if __name__ == "__main__":
    unittest.main()
