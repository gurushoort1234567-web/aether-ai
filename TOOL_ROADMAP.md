# AETHER AI — 52-Tool Implementation Roadmap

This roadmap extends the existing 10-tool autonomous-agent core. It is implementation scope, not a claim that third-party integrations are already connected.

## Scope

- Existing tools: 10
- New tools: 52
- Planned total after implementation: 62
- Daily Automatic Briefing: included

## Social Media Manager (13)

| Tool | Purpose | Safety / integration |
|---|---|---|
| `social_account_status` | Show connected social accounts and connection health | Requires platform OAuth connection; never expose tokens |
| `social_get_profile` | Read account profile information | Read-only platform API |
| `social_get_analytics` | Read views, likes, followers and related metrics | Read-only platform analytics; include source and timestamp |
| `social_get_comments` | Read comments | Read-only platform API |
| `social_reply_suggest` | Draft suggested comment replies | Draft only; never auto-send |
| `social_create_post` | Prepare a post draft | Draft only |
| `social_create_caption` | Generate caption and hashtags | Draft only |
| `social_content_calendar` | Create/read posting schedule | Calendar data; no publishing by itself |
| `social_trend_research` | Research current trending topics | Must use a configured live research source and cite freshness |
| `social_publish_post` | Publish an approved post | Must verify explicit approval for the exact content, account and time |
| `social_post_ideas` | Generate post ideas | AI-assisted drafts |
| `social_create_content` | Generate content such as scripts, reels and short-form copy | AI-assisted drafts |
| `social_content_research` | Research topics and competitors | Must use configured research sources; distinguish facts from suggestions |

Supported platforms will be enabled only when their official API/OAuth credentials and permissions are configured. No passwords or OAuth tokens may be stored in SQLite memory or committed to Git.

## Finance / Trading (14)

1. `get_market_status` — market session status and source timestamp.
2. `get_stock_price` — stock quote with source and timestamp.
3. `get_crypto_price` — cryptocurrency quote with source and timestamp.
4. `get_nifty_data` — Nifty index data with source and timestamp.
5. `get_market_news` — finance news with source links and publication times.
6. `get_stock_analysis` — informational stock analysis, not an execution instruction.
7. `get_crypto_analysis` — informational crypto analysis, not an execution instruction.
8. `get_portfolio_summary` — summarize user-supplied/connected portfolio data.
9. `get_watchlist` — read watchlist.
10. `manage_watchlist` — add/remove watchlist entries; confirm destructive changes.
11. `calculate_profit_loss` — calculate profit/loss from supplied values.
12. `calculate_risk_reward` — calculate risk/reward from supplied values.
13. `get_trading_alerts` — read configured alerts; no trade execution.
14. `explain_market_terms` — explain finance and market terms.

All finance tools are informational. No live order placement, brokerage execution or automatic investing is in scope.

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

Live/current claims require a configured reliable source and must include freshness information.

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

The daily briefing should combine available finance/market updates, gaming news, social-media trends and important news. It must identify unavailable sources rather than fabricate updates, attach source timestamps, and save a dated briefing record. Scheduling and delivery require a real scheduler plus a user-selected delivery channel; do not claim that notifications are active until configured.

## Implementation and release order

1. Preserve the current production `main` branch.
2. Implement the planned tools on a separate feature branch.
3. Finish adding all 52 new tools before the full new-tool testing phase.
4. Run the full tests after implementation is complete.
5. Do not merge or deploy without explicit user approval.
