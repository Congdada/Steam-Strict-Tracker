# 隐私政策 / Privacy policy

Steam Strict Tracker (SST) is maintained by Congdada. It runs on your Windows computer. It does not operate a project-owned backend or require a Microsoft account.

## Data and purpose / 数据与用途
- When you request synchronization, the program reads your Steam profile/SteamID, game list, achievement definitions, unlock status and global achievement statistics from Steam Web API. Local collection refresh reads the selected account's Steam collection, application metadata and cached account information. It does not modify Steam files or achievements.
- Your API key is supplied by you for requests to Steam and kept in memory during scans, not intentionally stored in the SST database or logs. Never disclose it to the project.
- Game data, SteamID, collection membership, preferences, paths and scan history are stored on your own device, in the country or region where you keep the portable folder or installed data directory (including China when used there). No project server receives these records. Your backup location is your choice. CSV exports are local files.
- If you configure an HTTPS update manifest, the program requests that address when you check for updates or enable startup checks. Steam and that service receive normal network connection information. External browser links, Microsoft WebView2 and Windows may have separate privacy behavior. See https://store.steampowered.com/privacy_agreement/ and https://privacy.microsoft.com/privacystatement .
- Users must decide whether to make Steam profile/game details public. The tool does not bypass Steam privacy settings.

## Control / 数据控制
Stop the program and remove its data folder to delete local history. Remove exported copies separately. Uninstall offers a choice to retain or remove SST data. Never upload real account data, logs containing personal information, or keys to GitHub Issues. Disable automatic update checks in settings at any time.

Steam API terms: https://steamcommunity.com/dev/apiterms . Data and software are provided as is, without guarantees of availability, accuracy or completeness, to the extent permitted by law. Valve, game publishers and their suppliers disclaim liability for damages arising from use of their API and data to the extent permitted by applicable law.

Questions: https://github.com/Congdada/Steam-Strict-Tracker/issues (do not include confidential information).
