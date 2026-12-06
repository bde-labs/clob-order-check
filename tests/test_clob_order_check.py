import contextlib
import io
import json
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from clob_order_check import cli
from clob_order_check.book import check_book, check_responses
from clob_order_check.decimals import round_usd
from clob_order_check.loader import load_document
from clob_order_check.model import InputError
from clob_order_check.orders import check_orders

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = 1800000000
Hit = Tuple[str, str, str]


def limit(side: str, price: str, size: str, maker: str, taker: str, **extra: Any) -> Dict[str, Any]:
    order: Dict[str, Any] = {"id": "o1", "kind": "limit", "side": side, "order_type": "GTC", "price": price, "size": size,
                             "maker_amount": maker, "taker_amount": taker}
    order.update(extra)
    return order


def market(side: str, maker: str, taker: str, **extra: Any) -> Dict[str, Any]:
    order: Dict[str, Any] = {"id": "m1", "kind": "market", "side": side, "order_type": "FOK", "maker_amount": maker, "taker_amount": taker}
    order.update(extra)
    return order


def build(orders: Optional[List[Dict[str, Any]]] = None, tick: str = "0.01", minimum: str = "5", **top: Any) -> Dict[str, Any]:
    doc: Dict[str, Any] = {"tick_size": tick, "min_order_size": minimum, "now": NOW, "orders": orders or []}
    doc.update(top)
    return doc


def findings(doc: Dict[str, Any]) -> List[Any]:
    loaded = load_document(json.dumps(doc), "t.json")
    return check_orders(loaded, "t.json") + check_book(loaded, "t.json") + check_responses(loaded, "t.json")


def hits(doc: Dict[str, Any]) -> List[Hit]:
    return [(f.order, f.check, f.severity) for f in findings(doc)]


def errors(doc: Dict[str, Any]) -> List[Tuple[str, str]]:
    return [(f.order, f.check) for f in findings(doc) if f.severity == "error"]


def messages(doc: Dict[str, Any]) -> List[str]:
    return [f.message for f in findings(doc)]


def book(declared: str, bids: List[str], asks: List[str]) -> Dict[str, Any]:
    side = lambda prices: [{"price": p, "size": "10"} for p in prices]
    return build(book={"declared_order": declared, "bids": side(bids), "asks": side(asks)})


def run(argv: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


class PrecisionTests(unittest.TestCase):
    def test_buy_at_tick_001_passes(self) -> None:
        self.assertEqual(hits(build([limit("BUY", "0.52", "10", "5200000", "10000000")])), [])

    def test_sell_at_tick_001_passes(self) -> None:
        self.assertEqual(hits(build([limit("SELL", "0.52", "10", "10000000", "5200000")])), [])

    def test_tick_0001_price_with_four_decimals_passes(self) -> None:
        self.assertEqual(hits(build([limit("BUY", "0.4999", "12.34", "6168766", "12340000")], tick="0.0001")), [])

    def test_tick_001_with_three_decimals_passes(self) -> None:
        self.assertEqual(hits(build([limit("BUY", "0.523", "7.35", "3844050", "7350000")], tick="0.001")), [])

    def test_every_table_row_accepts_its_tick_as_a_price(self) -> None:
        for tick in ("0.1", "0.01", "0.005", "0.0025", "0.001", "0.0001"):
            doc = build([limit("SELL", tick, "10", "10000000", str(int(Decimal(tick) * 10000000)))], tick=tick)
            self.assertEqual(errors(doc), [], tick)

    def test_price_off_the_grid_uses_the_vendor_message(self) -> None:
        doc = build([limit("BUY", "0.525", "10", "5250000", "10000000")])
        self.assertEqual(errors(doc), [("o1", "precision")])
        self.assertEqual(messages(doc), ["Price (0.525) breaks minimum tick size rule: 0.01"])

    def test_price_not_a_multiple_of_tick_with_allowed_decimals(self) -> None:
        doc = build([limit("BUY", "0.503", "10", "5030000", "10000000")], tick="0.005")
        self.assertEqual(errors(doc), [("o1", "precision")])

    def test_price_outside_zero_to_one(self) -> None:
        self.assertEqual(errors(build([limit("BUY", "0", "10", "0", "10000000")])), [("o1", "precision")])
        self.assertEqual(errors(build([limit("BUY", "1", "10", "10000000", "10000000")])), [("o1", "precision")])

    def test_size_below_minimum_uses_the_vendor_message(self) -> None:
        doc = build([limit("SELL", "0.52", "4", "4000000", "2080000")])
        self.assertEqual(errors(doc), [("o1", "precision")])
        self.assertEqual(messages(doc), ["Size (4) lower than the minimum: 5"])

    def test_size_with_three_decimals(self) -> None:
        self.assertEqual(errors(build([limit("SELL", "0.52", "10.005", "10000000", "5200000")])), [("o1", "precision")])

    def test_size_equal_to_minimum_passes(self) -> None:
        self.assertEqual(errors(build([limit("SELL", "0.52", "5", "5000000", "2600000")])), [])

    def test_market_buy_shares_below_minimum_fails(self) -> None:
        doc = build([market("BUY", "1000000", "2000000", amount="1", max_price="0.50")], minimum="5")
        self.assertEqual(errors(doc), [("m1", "precision")])
        self.assertEqual(messages(doc), ["Size (2) lower than the minimum: 5"])

    def test_market_buy_rounded_shares_just_below_minimum_fails(self) -> None:
        doc = build([market("BUY", "2599999", "4999900", amount="2.599999", max_price="0.52")], tick="0.01", minimum="5")
        self.assertEqual(errors(doc), [("m1", "precision")])
        self.assertEqual(messages(doc), ["Size (4.9999) lower than the minimum: 5"])

    def test_market_buy_shares_equal_to_minimum_passes(self) -> None:
        doc = build([market("BUY", "2600000", "5000000", amount="2.60", max_price="0.52")], tick="0.01", minimum="5")
        self.assertEqual(errors(doc), [])

    def test_large_magnitude_market_buy_does_not_overflow_decimal_context(self) -> None:
        doc = build([market("BUY", "1", "1", amount="10000000000000000000", max_price="0.0001")], tick="0.0001", minimum="5")
        self.assertEqual(errors(doc), [("m1", "amounts")])
        self.assertTrue(any("expected %s / %s" % ("1" + "0" * 25, "1" + "0" * 29) in m for m in messages(doc)))

    def test_large_magnitude_limit_and_book_do_not_overflow_decimal_context(self) -> None:
        doc = build(
            [limit("BUY", "0.4999", "999999999999999999999999", "1", "1")],
            tick="0.0001",
            minimum="5",
            book={"declared_order": "as_listed", "bids": [{"price": "999999999999999999999999", "size": "1"}], "asks": []},
        )
        self.assertEqual(errors(doc), [("o1", "amounts")])

    def test_unknown_tick_size(self) -> None:
        self.assertEqual(errors(build([], tick="0.002")), [("-", "precision")])

    def test_missing_tick_and_minimum(self) -> None:
        doc = build([])
        del doc["tick_size"]
        del doc["min_order_size"]
        self.assertEqual(errors(doc), [("-", "precision"), ("-", "precision")])

    def test_numeric_json_price_and_size_are_errors(self) -> None:
        text = '{"tick_size": "0.01", "min_order_size": "5", "orders": [{"id": "n", "kind": "limit", "side": "BUY", "order_type": "GTC", "price": 0.52, "size": 10}]}'
        found = check_orders(load_document(text, "t.json"), "t.json")
        self.assertEqual([(f.order, f.check, f.message) for f in found if f.severity == "error"],
                         [("n", "precision", "price must be a decimal string, not a JSON number"), ("n", "precision", "size must be a decimal string, not a JSON number")])

    def test_non_decimal_strings_are_errors(self) -> None:
        for bad in ("abc", "", "1e-2", "-0.5", "0.5.5", "0x1"):
            self.assertEqual(errors(build([limit("BUY", bad, "10", "1", "1")])), [("o1", "precision")], bad)


class AmountTests(unittest.TestCase):
    def test_claimed_pair_is_recomputed(self) -> None:
        doc = build([limit("BUY", "0.52", "10", "5200001", "10000000")])
        self.assertEqual(errors(doc), [("o1", "amounts")])
        self.assertEqual(messages(doc), ["claimed makerAmount / takerAmount 5200001 / 10000000, expected 5200000 / 10000000"])

    def test_sell_pair_is_reversed(self) -> None:
        self.assertEqual(errors(build([limit("SELL", "0.52", "10", "5200000", "10000000")])), [("o1", "amounts")])

    def test_market_buy_pair_and_effective_price(self) -> None:
        doc = build([market("BUY", "10000000", "19230700", amount="10", max_price="0.52")])
        self.assertEqual(errors(doc), [])
        self.assertEqual(messages(doc), ["effective price makerAmount / takerAmount is 0.5200019 against max_price 0.52"])

    def test_market_sell_pair(self) -> None:
        self.assertEqual(errors(build([market("SELL", "10000000", "5200000", size="10", min_price="0.52")])), [])

    def test_market_buy_wrong_pair_prints_the_expected_pair(self) -> None:
        doc = build([market("BUY", "10000000", "19230769", amount="10", max_price="0.52")])
        self.assertIn("expected 10000000 / 19230700", messages(doc)[0])

    def test_shares_are_rounded_down_to_two_decimals(self) -> None:
        doc = build([limit("BUY", "0.52", "10.005", "5200000", "10000000")])
        self.assertEqual([m for m in messages(doc) if "expected" in m], [])

    def test_missing_claimed_amounts(self) -> None:
        order = limit("BUY", "0.52", "10", "5200000", "10000000")
        del order["taker_amount"]
        order["maker_amount"] = 5200000
        doc = build([order])
        self.assertEqual(errors(doc), [("o1", "amounts")])
        self.assertEqual(messages(doc), ["maker_amount and taker_amount must be integer strings; expected 5200000 / 10000000"])

    def test_no_amount_check_when_precision_fails(self) -> None:
        self.assertEqual({c for _, c in errors(build([limit("BUY", "0.525", "10", "1", "1")]))}, {"precision"})

    def test_round_usd_leaves_short_values_alone(self) -> None:
        self.assertEqual(round_usd(Decimal("5.2"), 4), Decimal("5.2"))

    def test_round_usd_rounds_up_to_four_more_places_then_down(self) -> None:
        self.assertEqual(round_usd(Decimal("0.123456"), 4), Decimal("0.1234"))
        self.assertEqual(round_usd(Decimal("0.12339999999"), 4), Decimal("0.1234"))


class OrderTypeTests(unittest.TestCase):
    def test_post_only_with_fok_and_fak(self) -> None:
        for kind in ("FOK", "FAK"):
            doc = build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type=kind, post_only=True)])
            self.assertEqual(errors(doc), [("o1", "order-type")])

    def test_post_only_with_gtc_passes(self) -> None:
        self.assertEqual(hits(build([limit("BUY", "0.52", "10", "5200000", "10000000", post_only=True)])), [])

    def test_gtd_120_seconds_is_too_soon(self) -> None:
        doc = build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="GTD", expiration=NOW + 120)])
        self.assertEqual(errors(doc), [("o1", "order-type")])

    def test_gtd_240_seconds_passes_with_effective_expiry(self) -> None:
        doc = build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="GTD", expiration=NOW + 240)])
        self.assertEqual(hits(doc), [("o1", "order-type", "info")])
        self.assertEqual(messages(doc), ["effective expiry is expiration - 60, that is %d" % (NOW + 180)])

    def test_gtd_exactly_180_seconds_passes(self) -> None:
        doc = build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="GTD", expiration=NOW + 180)])
        self.assertEqual(errors(doc), [])

    def test_gtd_without_expiration_or_now(self) -> None:
        self.assertEqual(errors(build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="GTD")])), [("o1", "order-type")])
        doc = build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="GTD", expiration=NOW + 240)])
        del doc["now"]
        self.assertEqual(errors(doc), [("o1", "order-type")])

    def test_unknown_order_type(self) -> None:
        self.assertEqual(errors(build([limit("BUY", "0.52", "10", "5200000", "10000000", order_type="IOC")])), [("o1", "order-type")])

    def test_market_order_with_gtc_or_gtd(self) -> None:
        for kind in ("GTC", "GTD"):
            doc = build([market("BUY", "10000000", "19230700", amount="10", max_price="0.52", order_type=kind, expiration=NOW + 240)])
            self.assertEqual(errors(doc), [("m1", "order-type")])

    def test_unknown_kind_and_side(self) -> None:
        self.assertEqual(errors(build([limit("HOLD", "0.52", "10", "1", "1")])), [("o1", "order-type")])
        order = limit("BUY", "0.52", "10", "1", "1", kind="stop")
        self.assertEqual(errors(build([order])), [("o1", "order-type")])

    def test_post_only_must_be_a_boolean(self) -> None:
        self.assertEqual(errors(build([limit("BUY", "0.52", "10", "5200000", "10000000", post_only="yes")])), [("o1", "order-type")])

    def test_unnamed_orders_get_numbers(self) -> None:
        order = limit("BUY", "0.525", "10", "1", "1")
        del order["id"]
        self.assertEqual(errors(build([order])), [("order-1", "precision")])


class BookTests(unittest.TestCase):
    def test_bids_ascending_with_declared_order(self) -> None:
        doc = book("bids_desc_asks_asc", ["0.08", "0.09"], ["0.98", "0.99"])
        self.assertEqual(errors(doc), [("book", "book-and-response")])
        self.assertIn("bids are not strictly descending", messages(doc))

    def test_asks_descending_with_declared_order(self) -> None:
        self.assertIn("asks are not strictly ascending", messages(book("bids_desc_asks_asc", ["0.09", "0.08"], ["0.99", "0.98"])))

    def test_as_listed_warns_and_prints_best_bid(self) -> None:
        doc = book("as_listed", ["0.08", "0.09"], ["0.99", "0.98"])
        self.assertEqual(errors(doc), [])
        self.assertEqual([h[2] for h in hits(doc)], ["warning", "warning", "info"])
        self.assertIn("best_bid 0.09, best_ask 0.98", messages(doc))

    def test_sorted_book_declared_sorted_is_quiet_apart_from_best_prices(self) -> None:
        doc = book("bids_desc_asks_asc", ["0.52", "0.51"], ["0.54", "0.55"])
        self.assertEqual(messages(doc), ["best_bid 0.52, best_ask 0.54"])

    def test_crossed_book(self) -> None:
        doc = book("bids_desc_asks_asc", ["0.55"], ["0.54"])
        self.assertEqual(errors(doc), [("book", "book-and-response")])
        self.assertIn("the book is crossed: best_bid is at or above best_ask", messages(doc))

    def test_touching_book_is_crossed(self) -> None:
        self.assertEqual(errors(book("as_listed", ["0.54"], ["0.54"])), [("book", "book-and-response")])

    def test_duplicate_price_level(self) -> None:
        self.assertIn("bids has a duplicate price level", messages(book("as_listed", ["0.50", "0.50"], ["0.60"])))

    def test_price_off_the_tick_grid(self) -> None:
        self.assertIn("asks has a price off the tick grid", messages(book("as_listed", ["0.50"], ["0.605"])))

    def test_empty_sides_have_no_best_price(self) -> None:
        self.assertEqual(messages(book("as_listed", [], [])), ["best_bid none, best_ask none"])

    def test_declared_order_must_be_known(self) -> None:
        self.assertEqual(errors(book("sorted", ["0.5"], ["0.6"])), [("book", "book-and-response")])

    def test_level_needs_decimal_strings(self) -> None:
        doc = build(book={"declared_order": "as_listed", "bids": [{"price": 0.5, "size": "1"}], "asks": []})
        self.assertEqual(errors(doc), [("book", "book-and-response")])


class ResponseTests(unittest.TestCase):
    def test_success_with_error_message(self) -> None:
        doc = build(responses=[{"success": True, "status": "live", "errorMsg": "post-only mode"}])
        self.assertEqual(hits(doc), [("response-1", "book-and-response", "error")])

    def test_success_with_empty_status(self) -> None:
        doc = build(responses=[{"success": True, "status": "", "errorMsg": ""}])
        self.assertEqual(hits(doc), [("response-1", "book-and-response", "error")])

    def test_post_only_batch_shape_has_two_errors(self) -> None:
        doc = build(responses=[{"success": True, "status": "", "errorMsg": "post-only mode"}])
        self.assertEqual(len(errors(doc)), 2)

    def test_matched_without_trade_ids(self) -> None:
        doc = build(responses=[{"success": True, "status": "matched", "errorMsg": ""}])
        self.assertEqual(hits(doc), [("response-1", "book-and-response", "warning")])

    def test_matched_with_trade_ids_passes(self) -> None:
        doc = build(responses=[{"success": True, "status": "matched", "errorMsg": "", "tradeIDs": ["t1"]}])
        self.assertEqual(hits(doc), [])

    def test_live_and_delayed_pass(self) -> None:
        for status in ("live", "delayed"):
            self.assertEqual(hits(build(responses=[{"success": True, "status": status, "errorMsg": ""}])), [])

    def test_failed_response_with_message_is_not_checked(self) -> None:
        self.assertEqual(hits(build(responses=[{"success": False, "status": "", "errorMsg": "rejected"}])), [])

    def test_success_must_be_boolean(self) -> None:
        self.assertEqual(errors(build(responses=[{"success": "true", "status": "live"}])), [("response-1", "book-and-response")])

    def test_findings_never_repeat_response_text(self) -> None:
        doc = build(responses=[{"success": True, "status": "SECRETWORD", "errorMsg": "SECRETWORD"}])
        self.assertNotIn("SECRETWORD", json.dumps([f._asdict() for f in findings(doc)]))


class LoaderTests(unittest.TestCase):
    def test_wrong_shapes_are_input_errors(self) -> None:
        for text in ("[]", "{", '{"orders": {}}', '{"orders": [1]}', '{"book": []}', '{"book": {"bids": {}}}', '{"responses": [[]]}'):
            with self.assertRaises(InputError):
                load_document(text, "t.json")

    def test_floats_are_read_as_decimals(self) -> None:
        doc = load_document('{"orders": [{"price": 0.52}]}', "t.json")
        self.assertEqual(doc["orders"][0]["price"], Decimal("0.52"))


class CliTests(unittest.TestCase):
    def test_ok_sample_exits_0(self) -> None:
        code, out, _ = run([sample("orders-ok.json")])
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("files: 1, findings: 0 errors, 0 warnings, 3 infos" + chr(10)))
        self.assertIn("effective price makerAmount / takerAmount is 0.5200019", out)

    def test_bad_orders_sample_exits_1(self) -> None:
        code, out, _ = run([sample("orders-bad.json")])
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("files: 1, findings: 7 errors, 0 warnings, 0 infos" + chr(10)))

    def test_book_warning_sample_exits_0(self) -> None:
        code, out, _ = run([sample("book-warn.json")])
        self.assertEqual(code, 0)
        self.assertIn("book book-and-response warning: element 0 of bids is not the top of book [OpenAPI book sorting]", out)

    def test_bad_book_sample_exits_1(self) -> None:
        code, out, _ = run([sample("book-bad.json")])
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("files: 1, findings: 7 errors, 1 warnings, 1 infos" + chr(10)))

    def test_unknown_tick_sample_exits_1(self) -> None:
        code, out, _ = run([sample("tick-bad.json")])
        self.assertEqual(code, 1)
        self.assertIn("tick-bad.json - precision error: tick_size is not one of the six values in the guide table", out)

    def test_several_files_and_json(self) -> None:
        code, out, _ = run(["--json", sample("orders-ok.json"), sample("tick-bad.json")])
        doc = json.loads(out)
        self.assertEqual((code, doc["summary"]), (1, {"errors": 1, "files": 2, "infos": 3, "warnings": 0}))
        self.assertEqual(sorted(doc["findings"][0]), ["check", "file", "message", "order", "severity", "source"])

    def test_malformed_and_missing_files_exit_2(self) -> None:
        code, out, err = run([sample("broken.json")])
        self.assertEqual((code, out, err), (2, "", "error: broken.json: the file is not valid JSON" + chr(10)))
        code, out, err = run([sample("orders-ok.json"), sample("missing.json")])
        self.assertEqual((code, out, err), (2, "", "error: missing.json: cannot read the file" + chr(10)))

    def test_usage_errors(self) -> None:
        for argv in ([], ["--json"], ["--bogus", "x"], [""], ["a.json", "--json", "--json"]):
            code, out, err = run(argv)
            self.assertEqual((code, out, err), (2, "", "error: expected [--json] FILE.json..." + chr(10)))


if __name__ == "__main__":
    unittest.main()
