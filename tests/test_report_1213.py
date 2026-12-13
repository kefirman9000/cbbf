"""Fixes from the 12/13 report: new eggs aren't dropped the moment they hatch, the minimum hold, self-tuned exits,
never-rules that must actually pick out losers, and the buy-vote text."""
import engine as E

ASSET = "BTC"


def farm(cap=10):
    return E.Tournament([ASSET], 1000.0, 0.006, 0.1, 50, cap=cap)


def test_replayed_newcomer_is_young_until_it_has_live_decisions():
    t = farm()
    v = t.vars[0]
    v.age = 10 ** 6  # a replay made it look a full window old
    v.live_n = 0
    assert not t.young(v)  # without the gate: first in line to be dropped
    v.live_gate = True
    t._gy_key = None
    if t.score(v) is None:
        assert t.young(v)
        v.live_n = t.window_for(v.tf)  # a full window of live decisions: judged like anyone else
        t._gy_key = None
        assert not t.young(v)


def _holding_bot(hold_min, held_bars, bar_s=60.0):
    v = farm().vars[0]
    v.hold_min, v.bar_s = hold_min, bar_s
    v.since = {ASSET: 100}
    return v, 100 + held_bars


def test_minimum_hold():
    v, n = _holding_bot(60, 10)
    assert E.too_young(v, ASSET, n)          # 10 one-minute candles < 60 minutes
    v, n = _holding_bot(60, 61)
    assert not E.too_young(v, ASSET, n)
    v, n = _holding_bot(0, 1)
    assert not E.too_young(v, ASSET, n)      # 0 = off
    v, n = _holding_bot(60, 2, bar_s=3600)
    assert not E.too_young(v, ASSET, n)      # two hourly candles are past an hour
    v, n = _holding_bot(60, 2)
    extra = {ASSET: {"t": [0, 3600, 7200]}}  # bar times in the data win over the farm's own candle size
    assert not E.too_young(v, ASSET, n, extra)


def test_self_tune_widens_a_losing_trailing_stop():
    t = farm()
    v = t.vars[0]
    v.traits = E.clean_traits(dict(v.traits, trail=2.0))
    v.habits = {"trail": [8, -24.0], "other": [8, 4.0]}
    did = t.self_tune(v)
    assert did and "trailing stop" in did and v.traits["trail"] == 3.0
    assert "trail" not in v.habits


def test_self_tune_holds_longer_when_quick_trades_lose():
    t = farm()
    v = t.vars[0]
    v.traits = {k: x for k, x in v.traits.items() if k not in ("trail", "minhold", "exit")}
    v.risk = dict(v.risk, sl=0)
    v.habits = {"quick": [10, -8.0], "long": [10, 2.0], "other": [20, -6.0]}
    did = t.self_tune(v)
    assert did and v.traits.get("minhold")


def test_note_habit_sorts_trades():
    t = farm()
    v = t.vars[0]
    v.habits = {}
    t.note_habit(v, {"why": "its trailing stop (2%)", "held": 5}, -1.0)
    t.note_habit(v, {"why": "RSI said sell", "held": 200}, 0.5)
    assert v.habits["trail"] == [1, -1.0] and v.habits["other"] == [1, 0.5]
    assert v.habits["quick"] == [1, -1.0] and v.habits["long"] == [1, 0.5]


def test_never_rule_must_pick_out_losers():
    t = farm()
    v = t.vars[0]
    v.vetoes = {}
    # every trade lost, flagged or not: the rule picks out nothing
    v.own_review = {"_all": [10, 0], "weekend": [2, 0]}
    t.learn_from_losses(v, {"flags": ["weekend"], "pl": -1.0})
    assert "weekend" not in v.vetoes
    # only weekend trades so far: nothing to compare with
    v.own_review = {"_all": [4, 0], "weekend": [3, 0]}
    t.learn_from_losses(v, {"flags": ["weekend"], "pl": -1.0})
    assert "weekend" not in v.vetoes


def test_exit_kind():
    assert E.exit_kind("its trailing stop (3%)") == "trail"
    assert E.exit_kind("its own safety stop (2%)") == "stop"
    assert E.exit_kind("its own profit target (5%)") == "target"
    assert E.exit_kind("it held as long as it allows") == "time"
    assert E.exit_kind("RSI said sell") == "signal"


def test_new_settings_reach_the_farm():
    o = E.tournament_opts(dict(E.DEFAULT_SETTINGS, bot_min_hold=45, bar_minutes=5))
    assert o["min_hold"] == 45 and o["bar_s"] == 300 and o["self_tune"] is True
    assert E.DEFAULT_SETTINGS["exam_bots"] == 6


def test_never_rule_learned_when_it_separates():
    t = farm()
    v = t.vars[0]
    v.vetoes = {}
    v.own_review = {"_all": [6, 4], "weekend": [3, 0]}
    t.learn_from_losses(v, {"flags": ["weekend"], "pl": -1.0})  # 4 of 4 weekend buys lost, 2 of 6 others did
    assert "weekend" in v.vetoes
