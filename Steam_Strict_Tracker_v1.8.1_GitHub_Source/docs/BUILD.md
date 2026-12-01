# Windows build / Windows 自动构建

## Repository layout

- `app/1.8.1/`: unchanged V1.8.1 Python service, dashboards, C# host, tests, and icons.
- `launcher/`: unchanged Go Windows launcher, tests, icon source generator and generated COFF icon resource.
- `VERSION`: original version marker.
- `Build_Full_Offline_Windows.ps1`: original developer build script.
- `.github/workflows/windows-build.yml`: already configured on the private `develop` branch; runs on source pushes and supports manual dispatch after the workflow exists on the default branch.

## CI process

1. Commit all source files together to `develop`.
2. Open GitHub Actions and select **Windows offline build**. The push to `develop` triggers it when the source paths change.
3. CI uses a Windows runner with Python 3.13, Go 1.24 and .NET 8, checks the source layout, then runs Python and Go unit tests.
4. The build script downloads the pinned Python embeddable ZIP, checks SHA-256, obtains the WebView2 SDK from NuGet and verifies its signature, then compiles the C# native host and Go Windows launcher.
5. On success, download **SST-Windows-offline-build** in the run's Artifacts section. The artifact contains the generated distribution ZIP and its SHA-256 file.

## Validation and limitations

The original V1.8.1 archive SHA-256 was verified against its supplied checksum. In the current Linux environment 42 of 43 Python tests passed, one optional private collection fixture was skipped, and all eight Go tests passed. No private fixture is included. Windows CI has not run yet; SDK restore, pinned runtime download, compiler availability, native GUI and installer behavior are not yet verified. CI artifacts are test builds, not approved releases. The built package includes Python and WebView2 SDK DLLs, not the entire WebView2 browser runtime; Windows must already have a compatible Runtime for the native window. Do not label it fully self-contained until that requirement has been addressed.

## Security / release discipline

Keep `main` and repository visibility unchanged until the project owner approves a release. Do not upload or share personal Steam IDs, API keys, real collection files, data folders, runtime caches, or logs. Use build artifacts for internal tests; no publishing or signing step is configured. A license and public-release security review are still pending.
