# Steam Strict Tracker 1.8.1

**Every Achievement Counts.** A privacy-first, unofficial personal Steam library and achievement manager for Windows x64. [中文使用手册](README.md) · [Release history](CHANGELOG.en.md)

## Features

- Read-only Steam Web API achievement tracking with a strict denominator based on available game definitions and global statistics.
- Collection discovery and automatic local collection refresh; app-type filters, manual overrides, exclusion audits and multi-account history.
- Portable storage, CSV export, historical achievement gaps, and near-completion filtering.
- Chinese and English interface; a preview launcher using an isolated Edge application window when a native host is unavailable.

## Developer build

This is source code, not a finished offline binary distribution. Windows CI tests Python and Go, verifies downloaded runtime/SDK packages, and attempts to precompile the WinForms/WebView2 host. The resulting native package still needs a compatible Microsoft WebView2 Runtime on the target computer. See [build guide](docs/BUILD.md). Real Windows GUI, Steam API and notification behavior require manual validation. Do not publish artifacts before review.

## Privacy and security

Use your own Steam Web API key locally; never commit it, a collection JSON file, personal data, cache or logs. The project is unofficial and not affiliated with Valve. No license has been selected yet; do not treat this private development repository as a licensed public open-source release.
