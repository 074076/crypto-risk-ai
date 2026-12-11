# Phase 03 local runbook

1. Install the repository's pinned dependencies with `uv sync --locked`.
2. Launch `uv run --locked streamlit run app.py --server.address 127.0.0.1`.
3. Open **Technical Analysis** from **Data mode**. The synthetic demonstration works offline and labels every result as synthetic.
4. For approved CoinLore history, start the application with `CRYPTORISK_COINLORE_LOCAL=1`. Use the existing shared quota location and select BTC or ETH. If the provider status reports a cooldown, wait for the applicable shared interval and click **Read provider cache**. The research view requests the existing 365-day history and uses the same cache as the earlier phases.
5. Select the chart window, overlays and indicator panels. The display window is a zoom and does not alter the earlier contiguous warm-up. Open **Indicator and pattern settings** to apply parameter changes together. The signal table distinguishes pivot observation time, logical confirmation and actual data acquisition.
6. Inspect **Timeframe evidence** for the distinct daily, weekly and separately scoped intraday results. Exact trade VWAP and volume profile remain unavailable. Test deterministic logic with `uv run --locked pytest -q tests/test_technical.py`.

Phase 03 uses localhost, no API key, subscription, new dependency or exchange trading credential. Portfolio mode and previous market views remain available. The application uses read-only research operations.


For permitted local noncommercial Binance Vision evaluation, launch with `CRYPTORISK_BINANCE_VISION_LOCAL=1`. Use **Technical Analysis → Binance Vision noncommercial research**, read the linked terms and acknowledge the scoped use. Choose BTC or ETH and one of the three intraday intervals, then select **Load 90-day exchange history**. This route uses Spot USDT pairs, the latest 90 complete UTC calendar days, and an in-memory cache. CoinLore remains a separate aggregate USD reference. Enable `CRYPTORISK_COINLORE_LOCAL=1` for the independently derived daily/weekly comparison. Keep the server loopback-bound.
