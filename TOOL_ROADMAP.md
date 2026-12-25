# AETHER AI — 52-Tool Implementation Roadmap

This roadmap extends the existing 10-tool autonomous-agent core. All 52 planned new tools are registered on this feature branch (62 total including the original core).

## Scope
- Existing tools: 10
- New tools: 52
- Planned total: 62
- Daily Automatic Briefing: included in the 52 tools

## Supported social platforms
**Instagram and YouTube only.** Facebook and TikTok are explicitly out of scope for this version. Platform access requires official APIs, OAuth and granted permissions. Never store credentials in SQLite or source control.

## Social Media Manager (13)
1. `social_account_status` — credential presence only.
2. `social_get_profile` — official platform API adapter required.
3. `social_get_analytics` — official platform API adapter required.
4. `social_get_comments` — official platform API adapter required.
5. `social_reply_suggest` — AI-generated reply drafts; never auto-send.
6. `social_create_post` — draft only.
7. `social_create_caption` — draft only.
8. `social_content_calendar` — proposed calendar only.
9. `social_trend_research` — requires dedicated social trend source; general Tavily search is not a substitute for platform trend analytics.
10. `social_publish_post` — blocked until official adapter, exact approval and audit record exist.
11. `social_post_ideas` — AI-generated ideas.
12. `social_create_content` — Instagram Reels and YouTube video/Shorts scripts and copy.
13. `social_content_research` — official/platform research adapter remains pending.

## Finance / Trading (14)
1. `get_market_status` — exchange-session source pending.
2. `get_stock_price` — IndianAPI company quote endpoint.
3. `get_crypto_price` — CoinGecko Demo API.
4. `get_nifty_data` — verified index endpoint pending.
5. `get_market_news` — Tavily news search.
6. `get_stock_analysis` — informational AI analysis only.
7. `get_crypto_analysis` — informational AI analysis only.
8. `get_portfolio_summary` — user-supplied holdings only.
9. `get_watchlist` — persistent storage pending.
10. `manage_watchlist` — persistent storage pending.
11. `calculate_profit_loss` — user-supplied values.
12. `calculate_risk_reward` — user-supplied values.
13. `get_trading_alerts` — alert store/trigger pending.
14. `explain_market_terms` — AI explanations.

No brokerage execution, order placement or automatic investing is in scope.

## Gaming (10)
1. `get_gaming_news` — Tavily news search.
2. `get_game_updates` — Tavily news search.
3. `get_game_events` — Tavily news search.
4. `get_game_guides` — AI-generated general guidance.
5. `get_game_strategies` — AI-generated general guidance.
6. `get_game_recommendations` — AI-generated suggestions; store availability must be verified.
7. `get_game_requirements` — Tavily web research.
8. `get_gaming_tournaments` — Tavily news search.
9. `get_gaming_esports_news` — Tavily news search.
10. `get_gaming_tips` — AI-generated general guidance.

## Core Intelligence (10)
1. `web_search` — Tavily Search API.
2. `summarize_information` — AI summary of supplied text.
3. `compare_information` — AI comparison of supplied information.
4. `daily_briefing` — on-demand Tavily news searches; not scheduled.
5. `set_user_preferences` — runtime-only.
6. `get_user_preferences` — runtime-only.
7. `create_reminder` — records only; no notification.
8. `get_reminders` — runtime-only reminder list.
9. `agent_self_check` — key presence only; no external connectivity check.
10. `agent_suggest_improvement` — suggestions only.

## Safety & Control (5)
1. `get_permission_status`
2. `request_action_approval`
3. `get_action_history`
4. `cancel_pending_task`
5. `get_system_health`

## Data integration status
- [x] CoinGecko Demo API client for crypto spot quotes.
- [x] IndianAPI company quote adapter (Free/Hobby base host; auth header configurable).
- [x] Tavily search adapter for web, finance news, gaming news and on-demand briefing.
- [ ] Confirm IndianAPI auth header against the account-specific API instructions and verify connectivity.
- [ ] Add a verified NIFTY/index and market-session data source.
- [ ] Add official Instagram/YouTube OAuth adapters.
- [ ] Add persistent scheduler and notification delivery channel.
- [ ] Full integration test phase after implementation is complete.

## Release order
1. Preserve production `main`.
2. Implement on `feature/aether-ai-52-tools`.
3. Run tests after integration implementation.
4. Do not merge or deploy without explicit user approval.
