# clob-order-check

Recheck a synthetic prediction-market order, book, and response offline.

[![Checks](https://github.com/bde-labs/clob-order-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/clob-order-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own file
uvx --from git+https://github.com/bde-labs/clob-order-check clob-order-check path/to/order.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/clob-order-check
clob-order-check path/to/order.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/clob-order-check.git && cd clob-order-check
python3 -B -m clob_order_check samples/orders-ok.json
```

The bundled sample exits 0:

```
orders-ok.json gtd-1 order-type info: effective expiry is expiration - 60, that is 1800000180 [place-orders guide]
orders-ok.json market-1 amounts info: effective price makerAmount / takerAmount is 0.5200019 against max_price 0.52 [place-orders guide]
orders-ok.json book book-and-response info: best_bid 0.52, best_ask 0.54 [OpenAPI book sorting]
files: 1, findings: 0 errors, 0 warnings, 3 infos
```

An offline check of a saved, made-up order body, book snapshot and order response for a public prediction-market order book (the Polymarket CLOB API). It recomputes the integer amounts the API wants from price, size and side, checks the tick-size, size and order-type rules, checks that a saved book is in the order it says it is, and checks the success flags of saved responses. It only reads files: it never signs, never connects to anything, and says nothing about any market or price. Python 3.9 or later, standard library only, exact decimals (no floats).

This is an engineering demo on made-up data. It is not trading, investment or legal advice, makes no claim about any market and promotes no project or token. It does not check signatures. Nothing was sent to the live service, so whether it rounds, rejects or accepts each case exactly as its guide says was not checked.

## Use

Run from this folder:

    python3 -B -m clob_order_check samples/orders-ok.json
    python3 -B -m clob_order_check --json samples/orders-bad.json
    bash check

Output: one line per finding, `FILE ORDER-ID CHECK-ID SEVERITY: message [source]`, then `files: N, findings: E errors, W warnings, I infos`. The order id is `-` for a file-level finding, `book` for the book and `response-N` for the Nth response. With `--json`, one document with `findings` and `summary`, keys sorted. Exit 1 if any finding is an `error`, else 0; 2 for bad usage or a file that is unreadable, too large, not valid JSON or not shaped as below.

## Input

One JSON object per file. Prices and sizes are decimal strings; a JSON number there is an `error` (the API uses strings). Other numbers are read as exact decimals.

- `tick_size`, `min_order_size`: decimal strings. Optional `now` (Unix seconds, made up).
- `orders`: objects with `id`, `kind` (`limit` or `market`), `side` (`BUY` or `SELL`), `order_type` (`GTC`, `GTD`, `FOK`, `FAK`), optional `post_only` and `expiration`, the claimed `maker_amount` and `taker_amount` (integer strings), and `price` and `size` (limit), `amount` and `max_price` (market BUY) or `size` and `min_price` (market SELL).
- `book`: `declared_order` (`bids_desc_asks_asc` or `as_listed`), `bids` and `asks` (lists of `{price, size}` strings).
- `responses`: objects shaped like the OpenAPI `SendOrderResponse` (`success`, `orderID`, `status`, `errorMsg`, `tradeIDs`).

## Checks

- `precision`: the tick size must be one of 0.1, 0.01, 0.005, 0.0025, 0.001, 0.0001 (price decimals 1, 2, 3, 4, 3, 4; size decimals 2; amount decimals 3, 4, 5, 6, 5, 6 in the guide table). The price needs no more decimals than the table allows and must be a multiple of the tick (the guide gives no other grid rule for 0.005 and 0.0025, so this tool uses "multiple of the tick"); the size at most 2 decimals and, rounded down, not below the minimum (for market BUY orders, the USD `amount` has at most 6 decimals and the computed `amount / max_price` share quantity rounded down to the amount decimals must also meet `min_order_size`). Messages use the vendor's form, for example `Price (0.525) breaks minimum tick size rule: 0.01`.
- `amounts`: the expected integer pair is recomputed with the guide's rules and compared with the claimed pair. BUY: maker is price times size in USD, taker is shares; SELL the reverse; six-decimal integers; shares rounded down to 2 decimals; a USD value with more than the amount decimals is rounded up to the amount decimals plus 4 and then down to the amount decimals. Market BUY: maker is the USD `amount`, taker is `amount / max_price` rounded down to the amount decimals, and an `info` shows the effective price (for 10 at 0.52: `0.5200019`). Market SELL: maker is the shares, taker is shares times `min_price`.
- `order-type`: `post_only` with FOK or FAK is an error (only GTC and GTD); a GTD `expiration` less than 180 seconds after `now` is an error, otherwise an `info` says the effective expiry is `expiration - 60`; an unknown order type, or a market order with GTC or GTD, is an error.
- `book-and-response`: a book that does not match `declared_order` is an error (bids strictly descending, asks strictly ascending); with `as_listed` a first element that is not the top is a warning. `best_bid` (the highest bid) and `best_ask` (the lowest ask) are always printed as an `info`, never element 0. A duplicate level, a price off the tick grid or a crossed book is an error. A response with `success` true and a non-empty `errorMsg`, or with a status other than `live`, `matched` or `delayed`, is an error; `matched` without `tradeIDs` is a warning. Response text is never repeated in a finding.

Sources named in each finding: the Place Orders guide, the Error codes page and the CLOB OpenAPI file at docs.polymarket.com, as re-read on Dec 1, 2026 (rules implemented from the text, no code copied). The vendor's pages disagree on small things (the OpenAPI file says bids are sorted descending and asks ascending, but the guide's example lists asks as 0.54 then 0.52); this tool checks only against the convention a file declares.

## Facts not checked

- Whether the live service rounds, rejects or accepts each case as documented; whether a body without `metadata` is accepted; what `deferExec` does.
- Protocol V2 versus older books (signing domain), signing and signatures, wallets, allowances, fees, negative-risk contracts, WebSocket frames and heartbeats, rate limits, balances and any market data. The `neg_risk` field is read and ignored.
- The sort order the WebSocket book event actually uses (the docs state none).

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/clob-order-check/issues) or start a [discussion](https://github.com/bde-labs/clob-order-check/discussions). Run `bash check` from the repository root to verify all tests offline.
