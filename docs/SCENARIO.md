# 社区多语公告的分语种可读稿的操作演示

在工程根目录对新库运行 `python3 -m service --db state/demo.sqlite3 demo`。输出逐步列出结构化响应。使用 `python3 -m service actions` 获取其余操作，`balance-newsletter-editions` 是一个可单独调用的业务入口。按下表准备前置状态后，再执行该动作。

| 步骤 | 动作 | 核对字段或状态 |
| --- | --- | --- |
| 1 | `stage-community-news` | `accepted` |
| 2 | `publish-newsletter-input` | `version` |
| 3 | `record-translation-clearance` | `event` |
| 4 | `balance-newsletter-editions` | `status`、`version` |
| 5 | `open-newsletter-layout` | `state`、`sequence` |
| 6 | `record-translation-clearance` | `event` |
| 7 | `recheck-proposal` | `validity` |
| 8 | `review-newsletter-layout` | HTTP 409 |
| 9 | `balance-newsletter-editions` | `status` |
| 10 | `record-translation-clearance` | `event` |
| 11 | `balance-newsletter-editions` | `status` |
| 12 | `open-newsletter-layout` | `state` |
| 13 | `review-newsletter-layout` | `state`、`sequence` |
| 14 | `review-newsletter-layout` | `state`、`sequence` |

## 六十词下期与单版面候补

`fixtures/fallback.json` 用同一套动作复演六十词预算的期号：来源只有交通和服务两类主题，索马里语与英语各出一块版面，两份可行版面先进入复核清单，再模拟一份版面因晚到撤回记录失效、另一份按原词数和原依据顶上。运行 `python3 -m service --db state/fallback.sqlite3 demo --scenario fixtures/fallback.json`。

| 步骤 | 动作 | 核对字段或状态 |
| --- | --- | --- |
| 1 | `stage-community-news` | `accepted` |
| 2 | `publish-newsletter-input` | `version` |
| 3 | `balance-newsletter-editions` | `status` |
| 4 | `open-newsletter-layout` | `state`（英语交通版面先开） |
| 5 | `open-newsletter-layout` | `state`（索马里语版面后开，复核清单仍按计划排序） |
| 6 | `list-pending-handoffs` | `state` |
| 7 | `recheck-proposal` | `validity`（候补仍为 `current`） |
| 8 | `record-translation-clearance` | `event`（晚到撤回记录） |
| 9 | `recheck-proposal` | `validity`（受影响版面为 `no_longer_recommended`） |
| 10 | `review-newsletter-layout` | HTTP 409（失效版面不能签发） |
| 11 | `review-newsletter-layout` | `state`（失效版面拒绝） |
| 12 | `review-newsletter-layout` | `state`、`sequence`（候补顶上一个版位） |
| 13 | `inspect-proposal` | `status`（原计划回看不变） |
| 14 | `review-newsletter-layout` | `state`、`sequence`（完结） |

两份版面都失效时期号停下等待人工补稿，已保存的计划仍可用 `inspect-proposal` 回看。
