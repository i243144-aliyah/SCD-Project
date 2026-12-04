# Public source APIs

Probed on 2026-12-04 with an explicit project User-Agent and without credentials.
These are excerpts of the observed response shapes.

| Source | Verified request | Result and example |
|---|---|---|
| Hacker News Firebase | `GET https://hacker-news.firebaseio.com/v0/item/8863.json` | 200, object with `id: 8863`, `type: "story"`, `title: "My YC app: Dropbox - Throw away your USB drive"`, and `url` |
| HN Algolia | `GET https://hn.algolia.com/api/v1/search_by_date?query=python&tags=story&hitsPerPage=1` | 200, `hits: [{objectID: "50762625", title: ..., url: ...}]` and `nbHits` |
| GitHub repositories | `GET https://api.github.com/search/repositories?q=python&per_page=1` | 200, `items: [{id: 63476337, name: "Python", html_url: "https://github.com/TheAlgorithms/Python"}]` |
| GitHub issues | `GET https://api.github.com/search/issues?q=python+type%3Aissue&per_page=1` | 200, `items: [{id: 6795219068, title: "Python", html_url: ...}]` |
| dev.to | `GET https://dev.to/api/articles?tag=python&per_page=1` | 200, array of articles with `id`, `title`, `description`, and `url` |
| Reddit | `GET https://oauth.reddit.com/r/programming/new?limit=1`; `POST https://www.reddit.com/api/v1/access_token` | 403 for the anonymous listing and 401 for the anonymous token request. Authenticated live access remains unverified. |
| Product Hunt | `POST https://api.producthunt.com/v2/api/graphql` with a public posts query | 401, `{"data":null,"errors":[{"error":"invalid_oauth_token", ...}]}`. Authenticated live access remains unverified. |

The tool layer uses official API operations and leaves source terms, credentials,
and rate limits in effect. It retains public names, text, links, and source credit.
Reddit uses application-only OAuth. Product Hunt needs a token with public read
access. GitHub searches require a public visibility qualifier and omit any
repository marked private. Both optional sources return `source_disabled` without the necessary credentials.

API requests use these documented interfaces without a robots lookup. The
transport checks robots before an explicitly configured HTML page request. The
current connector catalog exposes only APIs and rejects unexpected HTML.

- [Hacker News Firebase API](https://github.com/HackerNews/API)
- [HN Algolia API](https://hn.algolia.com/api)
- [GitHub REST search](https://docs.github.com/en/rest/search/search)
- [Forem API](https://developers.forem.com/api/v1)
- [Reddit API](https://www.reddit.com/dev/api/)
- [Product Hunt API](https://api.producthunt.com/v2/docs)

## Tool Layer request

Send `POST /fetch` with a source, operation, operation-specific params, and run ID.
For example, `{"source":"hn","operation":"item","params":{"id":8863},"run_id":"run_example"}`.
The operation also accepts the source prefix, as in `hn.item`.

| Source | Operations |
|---|---|
| `hn` | `item` with `id`, or `search_by_date` with optional `query`, `tags`, `hits_per_page`, and `page` |
| `github` | `search_repos` and `search_issues` with `q` and optional `per_page` and `page` |
| `devto` | `articles` with optional `tag`, `per_page`, and `page` |
| `reddit` | `new` with `subreddit` and optional `limit` |
| `producthunt` | `posts` with optional `first` |

The Redis page budget counts a logical fetch before cache lookup, including a
cache hit. Retries and OAuth calls also consume tokens from the relevant API
host's bucket. Set `HTTP_USER_AGENT` for local runs. Kubernetes supplies
the project identifier through the Tool Layer ConfigMap.
