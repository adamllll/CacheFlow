# CacheFlow

**在 Telegram Desktop 里看完的视频，怎么保存成能在其他设备上播放的 MP4？**

CacheFlow 是一款 Windows 桌面工具。它从 Telegram 已经写到电脑上的缓存里找出视频，标出还缺哪几段。你可以只导出已有片段，也可以回到 Telegram 补播缺失的位置，让 CacheFlow 收齐分片、检查音画，保存为 MP4 或 MKV。

[**下载 Windows x64 便携版**](https://github.com/adamllll/CacheFlow/releases/download/v0.1.0-beta.1/CacheFlow-v0.1.0-beta.1-windows-x64.exe) · [版本说明与校验值](https://github.com/adamllll/CacheFlow/releases/tag/v0.1.0-beta.1) · [反馈问题](https://github.com/adamllll/CacheFlow/issues) · [更新日志](CHANGELOG.md)

## 为什么写这个工具

我在 Windows 上用 Telegram Desktop 看一个开启了内容保护的频道。右键菜单显示不允许复制或转发，连截图也受限。视频能正常播放，我只是想把频道里的原画质文件存下来，放到 iPhone 上看。

我以为播完以后，去缓存目录找个 MP4 就行了。打开目录才发现，视频被拆成了一堆加密分片。切到「原始画质」后，还遇到了更麻烦的事：**播到后面，开头的缓存已经被清掉了。**

那条视频长 20 分 28 秒，第一次只拼出了约 93%。查完才发现，缺的三段都集中在开头两分钟左右。我把进度条拖回开头重播，把新写入的分片接上，最后得到一个约 1.13 GB 的文件，36,838 帧全部通过了解码检查。

那次是手工做的。后来我不想每次都对着字节偏移找缺口、盯着缓存等补片，就把这套流程做成了 CacheFlow。现在点一下「定位缺口」，就能看到该回到哪一段重播。

![CacheFlow 展示模式，左侧为风景视频列表，右侧为选中视频的预览、缺片时间轴和补片操作](assets/cacheflow.png)

## 快速上手

1. **双击运行**下载的 EXE。当前测试版 `v0.1.0-beta.1` 需要 Windows x64 和 Microsoft Edge WebView2 Runtime，尚未签名。可用发布页的 `SHA256SUMS.txt` 核对文件。
2. **先试一条样片**。默认进入展示模式。八条风景短片里有模拟缺口，点「补齐并导出」会实际生成视频文件，保存在单独的展示目录。
3. **切到个人库**。点击左上角「展示模式 ⇄」并确认。默认扫描 `%APPDATA%\Telegram Desktop\tdata\user_data\media_cache`。使用 Telegram 便携版时，点击缓存源选择自己的 `media_cache` 文件夹。
4. **选片并保存**。单击查看缓存区间，双击播放。点底部路径修改保存目录，默认输出到用户的 `Videos\CacheFlow`。按 `F5` 重扫，`Ctrl+A` 全选或取消选择。右键可定位文件、隐藏或删除。

| 你看到的情况 | 可以怎么做 |
| --- | --- |
| 缓存完整 | 选中一个或多个视频，导出为 MP4 或 MKV。 |
| 时间轴上有缺口 | 启动「补齐并导出」，点「定位缺口」，在 Telegram 用**同一画质**重播。程序每 3 秒检查一次新分片。缺口时间按视频索引估算，可以提前几秒开始播放。 |
| 只想保存已有部分 | 在「可播片段」勾选区间，按关键帧边界裁切并合并。过短或缺少关键帧的片段可能无法单独播放。 |
| 列表里找不到视频 | 先在 Telegram 从头播放几秒，再重扫。文件头或索引可能已被清理。目前个人库支持未设置本地锁码的 Telegram Desktop。 |

补片需要 Telegram 把缺失的数据重新写进缓存。CacheFlow 只读取本机数据。关闭程序或取消未完成的任务时，会清理本次收集的临时分片。

## 为什么能播放，还要解密和解码？

- **解密**。Telegram Desktop 读取视频时会在内部解开加密的缓存。切到个人库后，CacheFlow 也用本机密钥读取缓存索引和分片。
- **拼接**。分片可能乱序到达。CacheFlow 按它们在原 MP4 里的字节位置放回去，核对校验值和重叠部分，找出缺口。
- **解码检查**。文件拼满了，画面或声音仍可能有损坏。保存前，FFmpeg 会实际解码检查音视频。完整 MP4 导出保留缓存里的原始字节，MKV 和选段导出会重新封装。内嵌播放器按需转码预览。

导出的清晰度取决于 Telegram 缓存的版本。

## 数据与隐私

- 每次启动先进入展示模式。确认进入个人库后才读取本地 Telegram 缓存和对应的本地密钥文件，密钥只在内存中使用。请仅处理有权访问和保存的媒体。
- 设置、隐藏记录和展示输出保存在 `%LOCALAPPDATA%\TGCacheVideo`。隐藏仅改变列表可见性。**删除本地缓存会直接删除对应分片**，删除导出文件则请求 Windows 移入回收站，操作前确认框会列出所选项目。
- 点击「关于」里的「检查更新」时，程序仅请求 GitHub 的公开发行列表，不会在后台自动安装更新或上传媒体。正式版只提示正式更新，测试版也会提示更新的预发行版。
- 反馈问题时请勿提交个人视频、真实缩略图、账号信息、缓存目录、密钥文件或未脱敏日志。安全问题请私下报告，详见 [SECURITY.md](SECURITY.md)。

## 从源码运行

需要 Python 3.12、uv、Node.js 24 和 npm。先按 [媒体构建说明](tools/MEDIA.md) 准备 `build/media`，然后在 Windows PowerShell 的项目根目录执行：

```powershell
uv sync --frozen --python 3.12
npm ci --prefix desktop
npm run build --prefix desktop
uv run --frozen python tools/prepare.py
uv run --frozen python desktop_app.py
```

应用使用 PyTauri 加载本机编译的 React 前端，Python 负责索引、校验和任务调度。命令行模式可用 `uv run --frozen python recover.py --list`，便携版可附加 `--tdata` 指定自己的数据目录。打包与发版流程见 [RELEASING.md](RELEASING.md)。

## 许可与致谢

CacheFlow 自有代码采用 [MIT](LICENSE)。缓存读取模块来自 [TG Cache Lens](https://github.com/gongfpp/tg-cache-lens)，界面设计参考了 [Magpie](https://github.com/yetone/magpie)，媒体浏览体验参考了 [TelegramMediaRecovery](https://github.com/Alirezatz/TelegramMediaRecovery)。附带的独立 FFmpeg 程序按其自身许可证分发，详见 [第三方声明](THIRD_PARTY_NOTICES.md)。

CacheFlow 是独立项目，与 Telegram 官方无隶属关系。
