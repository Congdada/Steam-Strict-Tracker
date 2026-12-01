# V1.8.1 — Maintenance Preview / 实际验证记录

- 43 Python unittest tests passed, including the external real collection fixture, duplicate service handling, HTTP version rendering in Chinese and English, complete release history, favicon/PNG/manifest response tests, and existing data/scanning regression tests.
- 8 Go tests passed on Linux, including isolated Edge guest command-line options and version consistency.
- Both dashboard JavaScript files passed Node syntax checks.
- Windows x64 GUI launcher cross-compiled; PE resource directory verified to contain seven icon images and a group icon. The EXE, tray and web favicon use the same existing icon source.
- Preview still uses Edge app mode if native host binaries are absent. New isolated guest profile and disable-sync / no-first-run flags do not write global Edge policies or use the user's normal profile. Actual Edge version/policy behavior, taskbar grouping, guest app-mode compatibility and prompts are NOT tested on Windows; no guarantee of prompt elimination in the preview.
- Native WinForms/WebView2 source specifies private user data directory and disables OS primary-account SSO. Full offline developer build script and GitHub Actions included, not executed. The SDK could not be downloaded here (DNS failure); native host, SDK DLLs and Windows Python runtime NOT included. Normal launch never downloads the SDK or compiles code.
- No Windows EXE execution or code-signing performed; real-device Steam, notifications, tray, install/uninstall and native window tests remain pending.
- No personal collection file, API key or account history packaged. Previous V1.8 portable data and runtime may be copied into the new folder after exiting old program. Do not copy cache.
