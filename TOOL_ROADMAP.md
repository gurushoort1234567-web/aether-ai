# AETHER AI — 52-Tool Implementation Roadmap

This roadmap extends the existing 10-tool autonomous-agent core. All 52 planned new tools are now registered on the feature branch (62 total including the original core). Registration does not mean third-party data/API integrations are connected.

## Scope
- Existing tools: 10
- New tools: 52
- Planned total: 62
- Daily Automatic Briefing: included in the 52 tools

## Supported social platforms
**Instagram and YouTube only.** Facebook and TikTok are explicitly out of scope for this version. Platform access requires official APIs, OAuth and granted permissions. Never store credentials in SQLite or source control.

## Social Media Manager (13)
1. `social_account_status` — report credential presence without exposing secrets; do not imply connection verification.
2. `social_get_profile` — read profile through official API.
3. `social_get_analytics` — read views, likes, followers and other permitted metrics with source/time.
4. `social_get_comments` — read comments.
5. `social_reply_suggest` — generate reply drafts; never auto-send.
6. `social_create_post` — generate post drafts.
7. `social_create_caption` — generate captions and hashtags.
8. `social_content_calendar` — propose a calendar; no live scheduling.
9. `social_trend_research` — current trend research via configured live source.
10. `social_publish_post` — publish only after exact approval, official adapter and audit record.
11. `social_post_ideas` — generate ideas.
12. `social_create_content` — Instagram Reels and YouTube video/Shorts scripts and copy.
13. `social_content_research` — research topics and competitors through configured sources.

Read/research/publishing tools must report unavailable until their adapters are actually configured. Never fabricate account metrics, trends or competitor findings.

## Finance / Trading (14)
1. `get_market_status` — market session status and source timestamp.
2. `get_stock_price` — stock quote with source and timestamp.
3. `get_crypto_price` — crypto quote with source and timestamp.
4. `get_nifty_data` — Nifty index data with source and timestamp.
5. `get_market_news` — finance news with links and publication times.
6. `get_stock_analysis` — informational analysis, not an execution instruction.
7. `get_crypto_analysis` — informational analysis, not an execution instruction.
8. `get_portfolio_summary` — summarize supplied/connected portfolio data.
9. `get_watchlist` — read watchlist.
10. `manage_watchlist` — add/remove entries; confirm destructive changes.
11. `calculate_profit_loss` — calculate from supplied values.
12. `calculate_risk_reward` — calculate from supplied values.
13. `get_trading_alerts` — read configured alerts; no trade execution.
14. `explain_market_terms` — explain finance terms.

Finance tools are informational only. No brokerage execution, order placement or automatic investing is in scope.

## Gaming (10)
1. `get_gaming_news`
2. `get_game_updates`
3. `get_game_events`
4. `get_game_guides`
5. `get_game_strategies`
6. `get_game_recommendations`
7. `get_game_requirements`
8. `get_gaming_tournaments`
9. `get_gaming_esports_news`
10. `get_gaming_tips`

Live/current claims require a configured reliable source and freshness metadata. AI-generated guides must be labeled as guidance, not live facts.

## Core Intelligence (10)
1. `web_search`
2. `summarize_information`
3. `compare_information`
4. `daily_briefing`
5. `set_user_preferences`
6. `get_user_preferences`
7. `create_reminder`
8. `get_reminders`
9. `agent_self_check`
10. `agent_suggest_improvement`

## Safety & Control (5)
1. `get_permission_status`
2. `request_action_approval`
3. `get_action_history`
4. `cancel_pending_task`
5. `get_system_health`

## Daily Automatic Briefing
The briefing combines available finance/market updates, gaming news, Instagram/YouTube trends and important news. Missing sources must be disclosed, not fabricated. Scheduling and delivery require a real scheduler and user-selected delivery channel; do not claim notifications are active until configured.

## Implementation status

- [x] All 52 planned new tools registered across the five tool groups.
- [x] Instagram and YouTube platform scope applied.
- [ ] Full testing phase (starts only after all tools have been added).
- [ ] Configure verified live data/API integrations and persistent scheduling where required.

## Implementation and release order
1. Preserve production `main`.
2. Add all 52 tools on the feature branch.
3. Only after all tools exist, run the full test phase.
4. Do not merge or deploy without explicit user approval.
