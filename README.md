<p align="center"><img src="app/2.0.0/logo.png" width="96" alt="SST logo"></p>

# Steam Strict Tracker (SST) · Steam 严格成就追踪器

**Every Achievement Counts. 每一项成就，都算数。**

Windows x64 · 简体中文 / English · MIT project source license · 独立非官方项目

**V2.0.0 — Open Source Edition（发行候选版）**：待最终 Windows 构建及实机复验，尚未签名。

[English](README.en.md) · [中文使用手册](docs/USER_GUIDE.zh-CN.md) · [版本日志](CHANGELOG.md) · [构建说明](docs/BUILD.md) · [发行版](https://github.com/Congdada/Steam-Strict-Tracker/releases)

## 为什么开发 SST？

Steam 个人成就统计、全部成就定义和第三方统计可能存在差异。SST 以可获得的 Steam 官方个人记录和成就定义/全球统计为依据，独立计算严格完成率，找出剩余成就、新增缺口和一步之遥的游戏。未扫描、数据异常或来源不一致的项目单列，不能保证覆盖官方接口未提供的成就。

## 功能

- 本地运行，读取 Steam 数据，不修改成就、游戏文件或收藏。
- 严格完成率、剩余数量、新增缺口、历史记录和 CSV 导出。
- 本地收藏自动同步、应用类型过滤、分组交叉筛选、排除原因明细和类型纠错。
- 多账号独立历史、中英文界面、原生 WebView2 独立窗口、托盘和后台扫描。
- 便携运行，正常启动无需联网下载 SDK 或编译。兼容的 WebView2 Runtime 为系统前提。

## 下载与使用

正式发行候选构建完成并审核后，下载 Releases 中的完整 Windows ZIP 及 SHA-256。解压整个 ZIP，双击 SteamStrictTracker.exe。旧版用户先退出托盘并备份 data，只迁移 data。扫描需要你自己的 Steam API Key；查看已保存历史可离线。详见使用手册。

当前没有代码签名证书；Windows 可能显示未知发布者。不要关闭系统安全防护。

## 项目信息

项目发起人：**Congdada** · AI 协作开发：**ChatGPT**。原创源码：[MIT](LICENSE)。第三方声明：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。[隐私政策](PRIVACY.md) · [安全说明](SECURITY.md) · [贡献指南](CONTRIBUTING.md)。

Steam is a trademark of Valve Corporation. SST is not affiliated with or endorsed by Valve.
