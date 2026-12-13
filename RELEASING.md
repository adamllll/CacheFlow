# CacheFlow 发版

## 版本和分支

日常开发用 main。版本的唯一来源是 `pyproject.toml` 的 `project.version`，例如 `0.1.0-beta.1`。Tag 和更新地址使用前缀 v。Windows 属性、关于窗口、文件名和版本检查均从这里取值。每次发版在 CHANGELOG.md 新增同名二级标题，例如 `## v0.1.0-beta.1`。

## 在 Windows 本地构建

1. 准备 Windows x64、WebView2、Node.js 24、Python 3.12、uv。使用 [媒体构建脚本](tools/MEDIA.md) 在 Ubuntu 24.04 或 WSL 中构建 Windows FFmpeg。也可在已成功运行的 Actions 工作流中下载对应 media artifact，解压到 `build/media/`。
2. 在项目根目录执行 `./tools/build.ps1`。该脚本按锁文件安装依赖，构建 React，渲染展示视频，生成版本资源和许可证，运行测试，打包并检查 EXE。已有同一版本的输出时，请先将旧的本地测试输出移到别处。
3. 核对 `release/v版本号/` 中的 EXE、SHA256SUMS.txt、THIRD-PARTY-NOTICES.txt、RELEASE.md 和 media-source.zip。保留对应媒体源码包与第三方声明。发布包只允许包含八个指定样片。
4. 用独立目录运行 EXE，检查默认展示模式、缩略图、预览和样片导出。在设备上确认版本与更新入口。测试删除只使用可丢弃的数据。公开前检查源码和附件中的私人信息。

## 在 GitHub 发布

首次建仓使用 `adamllll/CacheFlow`，默认分支 main。启用 Issues、Actions 和私密漏洞报告。若发布位置变更，先同步 `project.urls.Repository`、第三方声明和 README 中的链接。

- PR 和手动触发 Actions 只生成可下载的测试产物。首次建议先在 Actions 选「Build CacheFlow → Run workflow」。
- 发版提交准备就绪、版本和更新日志一致后，为该提交创建并推送对应标签。例如：

```sh
git tag -a v0.1.0-beta.1 -m "CacheFlow v0.1.0-beta.1"
git push origin v0.1.0-beta.1
```

- 标签触发媒体构建、Windows 构建和校验。独立的最后一步拥有写权限，仅创建 Release **草稿**。带预发行后缀的版本自动标记为 Pre-release。
- 在 Releases 打开草稿，核对下载文件、版本、校验值、说明和预发布标记，确认后点击 Publish release。已发布附件保持原样，修复问题时递增版本。
- 重跑遇到已有草稿时，先核实该标签对应的草稿与附件，再决定是否清理未发布的旧草稿。不要把一个版本的校验文件配给另一次构建。

## 当前边界

默认生成未签名 EXE。将来加入 Windows 代码签名时，应在生成 SHA256SUMS.txt 前完成签名。不要向仓库提交证书和密钥。更新检查只打开项目发布页，由用户自行选择下载。
