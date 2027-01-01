# Capability Mapper

A free site that lists the latest software engineering jobs worldwide, shows the skills each one asks for, and links each skill to training searches on YouTube, Udemy and Coursera.

## How it works

1. `collector/` reads the public job boards of about 9,300 companies on Greenhouse, Lever and Ashby, plus Himalayas.
2. It keeps software roles, works out each job's countries, finds skills by keyword and merges repeats.
3. It writes small JSON files to `site/data/`, which the static site in `site/` reads. There is no server or database.

GitHub Actions runs this daily and publishes to Cloudflare Pages. If a provider fails or too few jobs come back, nothing is published and the live site keeps its last data.

## Run it

```bash
pip install -r requirements.txt
python -m unittest
python -m collector --sample 30            # 30 boards per provider, about 30 seconds
python -m http.server -d site 8000
```

A full run (`python -m collector`) takes about 95 minutes, because it sends each provider at most one request a second.

## Configuration

| File | Purpose |
|---|---|
| `config/capabilities.json` | Skills. `aliases` ignore case; `exact` is for names that are also everyday words, such as Go. `search` is the training search text. |
| `config/boards.csv` | Company boards, refreshed monthly from the open directory. Don't edit it. |
| `config/extra_boards.csv` | Boards the directory misses. |
| `config/excluded_boards.csv` | Boards to skip, such as sites that repost other companies' jobs. |

## Publish

1. Create a Cloudflare Pages project named `capability-mapper` (direct upload).
2. Add the repository secrets `CLOUDFLARE_API_TOKEN` (Pages edit permission), `CLOUDFLARE_ACCOUNT_ID` and `HIMALAYAS_API_KEY`. Without the Himalayas key, that provider is skipped.
3. Set the repository variable `PUBLISH` to `true`. Until then the daily job does nothing.

## Credits and limits

- Board list: [storesignalhq/ats-job-boards](https://github.com/storesignalhq/ats-job-boards), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), filtered to three providers.
- Himalayas jobs keep their credit and original apply link, and [must not be passed to other job boards](https://himalayas.app/docs/remote-jobs-api). Collected jobs are never committed.
