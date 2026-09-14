# Integration service logos

Brand icons for the services listed in Settings > Tools & Integrations.

**Source:** [Icons8](https://icons8.com) — "Color" icon set, 96px PNG.

Vendored here rather than hotlinked from `img.icons8.com`, for the same
reason the fonts in `public/fonts/` are self-hosted: the app is a desktop
build and must render correctly with no network access. Nothing here is
fetched at runtime.

**License:** Icons8's free tier permits use with a visible link back to
icons8.com. That attribution is rendered in the app under
Settings > About — do not remove it while these files are in use. If the
project takes a paid Icons8 plan, the attribution can be dropped; if these
files are removed, remove the attribution too.

Note that `public/filetypes/` is also Icons8 and relies on the same single
attribution, so it has to go before the attribution can.

| File                   | Service         |
| ---------------------- | --------------- |
| `google-drive.png`     | Google Drive    |
| `github.png`           | GitHub          |
| `gmail.png`            | Gmail           |
| `google-calendar.png`  | Google Calendar |
| `notion.png`           | Notion          |
| `slack.png`            | Slack           |

To add a service: download `https://img.icons8.com/color/96/<name>.png`,
drop it here, and map it in `MOCK_INTEGRATIONS` (`src/app/mock-data.ts`).
