# Daily Intelligence vision

This supplement leaves [the original product vision](../PRODUCT_VISION.md) and [phase dependencies](../ROADMAP.md) in place.

Build a publicly shareable daily financial intelligence centre for free personal and small-group use. Intended workflows include daily market briefings, cryptocurrency monitoring, watchlists, portfolio monitoring, government and economic events, investor psychology, institutional intelligence, risk alerts, and evidence-based AI research. The public dashboard should fit mobile browsers and share provider caches. Research and private portfolios should remain local by default, with explicit permissions and isolation before any hosted portfolio storage.

## Zero-cost deployment strategy

Keep local development and operator verification loopback-only. Evaluate [Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud) as a future free hosting candidate after data and security approvals. Check current account, app, runtime, memory, startup, bandwidth, sleep and concurrency limits at that time. Sleeping instances can stop refreshes, restart empty and lose local/cache state. The free plan does not promise around-the-clock service. Show restart, stale and unavailable states, and coalesce requests across sessions. Do not move a single-writer DuckDB file or deployment credentials into a public repo. Validate cache rights, privacy, separate service configuration, sustained rates and egress before public deployment. No public service is deployed by this phase.
