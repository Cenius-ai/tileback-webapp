# TileBack — complete Full-stack app command-line tool example app

Need a self-hosted command-line tool? **TileBack** is the open-source answer: a Full-stack app project you can clone, run, and own. TileBack is a single-file, standard-library-only Python command-line tool with three tools: a mosaic tessera color inventory that adds, lists, updates and removes colors with quantities and persists them to a local JS…. Every TileBack line of code is here — no stripped demo, no paywalled features. Apache-2.0-licensed; [remix TileBack on cenius.ai](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp) for a bespoke custom version.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![TileBack demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[Watch the full demo video](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp)** — the complete walkthrough, playing on the project's cenius.ai page · [MP4 file](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="TileBack command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="TileBack command-line tool screenshot 2"/>

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Features

- Tessera color inventory
- Grout mix ratio reference
- Pattern area estimator

## Architecture

Run `./install.sh` once to install packages and populate demo data — the app is ready to use immediately after. The Full-stack app codebase (23 files) is self-contained — no external services needed to evaluate it. Top-level layout: `tests/`. Step-by-step setup guide: [`INSTALL.md`](INSTALL.md).

## Usage guide

TileBack has three capabilities and two ways to reach them: the numbered
interactive menu and the direct subcommands. Both print the same thing - the menu is
just a front end for the same command functions, so anything you can click through you
can also script.

```
tileback                      # interactive menu
tileback <group> <action>     # scriptable, same output
```

Results go to stdout, warnings and errors to stderr, one plain line each.

### 1. The interactive menu

```bash
$ tileback
TileBack - mosaic tesserae, grout mixes and area estimates
==============================================================
20 tesserae stored, 3855 pieces - data file: tileback_data.json

  1. Inventory        List, add, update and remove tessera colors
  2. Grout ratio      Built-in grout mixes with ratio, working time and consistency
  3. Area estimator   Tile and grout needs from a surface or a tessera count
  4. Quit             Leave TileBack

Direct commands: tileback --help  |  tileback inventory list  |  tileback grout list  |  tileback area estimate --help

Choose 1-4: _
```

_Full guide: [`USAGE.md`](USAGE.md)_

## FAQ

### How do I self-host TileBack?

Pull the repo, run `./install.sh`, and you are up — the script installs packages and pre-seeds the database. [`INSTALL.md`](INSTALL.md) covers any platform-specific tweaks.

### How can I customize TileBack without editing code?

The easiest route: [visit the project on cenius.ai](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp), tell the platform what to change, and collect the updated build. No source-editing needed.

### How do I customise TileBack's branding?

Rebranding is straightforward under the MIT license — change what you want in the source. Or [open it on cenius.ai](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp): the platform handles the changes and grants full rebrand rights on the result.

### Which technology stack does TileBack use?

TileBack runs on Full-stack app. This repo holds the full production source: you can inspect every part of it before deploying. Highlights include pattern area estimator.

### Can I build a business on TileBack?

Confirmed free for commercial use — MIT terms let you incorporate, resell, or ship it in any product. [LICENSE](LICENSE).

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix TileBack on the marketplace](https://cenius.ai/marketplace/p/tileback?ref=gh&utm_campaign=tileback-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
