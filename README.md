# CacheFlow

**Windows 上的 Telegram Desktop 本地视频缓存查看与恢复工具。**

选中一条视频，时间轴会标出已缓存和缺失的区间。你可以先导出已有片段，也可以回到 Telegram 播放缺失的位置，让 CacheFlow 持续收集新分片，补齐后自动校验并保存。

[下载 Windows 版](https://github.com/adamllll/CacheFlow/releases) · [更新日志](CHANGELOG.md) · [反馈问题](https://github.com/adamllll/CacheFlow/issues) · [构建与发版](RELEASING.md)

![CacheFlow 展示模式，左侧为风景视频列表，右侧为选中视频的预览、缺片时间轴和补片操作](assets/cacheflow.png)

## 第一次使用

1. 在 Releases 里下载文件名以 `windows-x64.exe` 结尾的版本，双击运行。需要 Windows x64 和 Microsoft Edge WebView2 Runtime。测试版尚未签名。
2. 默认进入展示模式。八条风景短片可直接预览，缺口为模拟数据。选择「补齐并导出」会实际写出文件。展示目录和个人库分开。
3. 点击左上角「展示模式 ⇄」并确认，切换到个人库。默认寻找 `%APPDATA%\Telegram Desktop\tdata\user_data\media_cache`。便携版可点击缓存源，选择自己的 `media_cache` 文件夹。
4. 单击查看区间，双击播放。点击底部路径更改保存目录，默认输出到用户的 `Videos\CacheFlow`。按 F5 重扫，Ctrl+A 全选或取消选择。右键可定位文件、隐藏或删除。

## 视频不完整时怎么办？

- **有缺口**：点击「定位缺口」，在 Telegram 以同一画质播放对应位置。启动补片任务后，CacheFlow 每三秒检查一次新分片。时间来自 MP4 块索引估算，必要时提前几秒播放。
- **只需要其中一段**：在「可播片段」中勾选区间，按关键帧边界裁切并合并。过短或缺少关键帧的片段可能无法单独导出。
- **找不到视频**：先从头播放并重新扫描。文件头已被淘汰、缺少可解析索引、使用本地锁码或不支持的缓存布局都会影响识别。
- **停止任务**：关闭应用或取消任务会清理未完成任务的临时分片。已完成的文件保留。

完整 MP4 直接恢复已有字节，MKV 和选段导出会重新封装。播放器的内嵌预览按需转码。导出前执行分片和解码检查。成功导出仅代表恢复了缓存里的版本，清晰度取决于缓存来源。

## 数据与隐私

- 每次启动先进入展示模式。确认进入个人库后才读取本地 Telegram 缓存和对应的本地密钥文件。密钥只在内存中使用。请仅处理有权访问和保存的媒体。
- 设置、隐藏记录、展示输出保存在 `%LOCALAPPDATA%\TGCacheVideo`。隐藏仅改变列表可见性。**删除本地缓存会直接删除对应分片**，导出文件删除则请求 Windows 移入回收站。确认框会显示目标。
- 点击「关于」里的「检查更新」时，程序请求 GitHub 的公开发行列表。不会在后台自动安装更新或上传媒体。正式版只提示正式更新，测试版也会提示更新的预发行版。
- 反馈问题时请勿提交个人视频、真实缩略图、账号信息、缓存目录、密钥文件或未脱敏日志。安全问题见 [SECURITY.md](SECURITY.md)。

## 从源码运行

使用 Python 3.12、uv、Node.js 24 和 npm。先按 [媒体构建说明](tools/MEDIA.md) 准备 `build/media`，然后在 Windows PowerShell 的项目根目录执行：

```powershell
uv sync --frozen --python 3.12
npm ci --prefix desktop
npm run build --prefix desktop
uv run --frozen python tools/prepare.py
uv run --frozen python desktop_app.py
```

应用使用 PyTauri 加载本机编译的 React 前端，Python 负责索引、校验和任务调度。命令行可用 `uv run --frozen python recover.py --list`，便携版可附加 `--tdata` 指定自己的数据目录。

## 许可与致谢

CacheFlow 自有代码采用 [MIT](LICENSE)。缓存读取模块来自 [TG Cache Lens](https://github.com/gongfpp/tg-cache-lens)，界面设计参考了 [Magpie](https://github.com/yetone/magpie)，媒体浏览体验参考了 [TelegramMediaRecovery](https://github.com/Alirezatz/TelegramMediaRecovery)。附带的独立 FFmpeg 程序按其自身许可证分发。详见 [第三方声明](THIRD_PARTY_NOTICES.md)。

CacheFlow 是独立项目，与 Telegram 官方无隶属关系。
