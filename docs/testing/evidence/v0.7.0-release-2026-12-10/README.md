# VoxGo 0.7.0 发布验收

2026-12-10 14:25（北京时间），GitHub Actions 从 `v0.7.0` 标签提交 `eb8736bd6a6abd5774211494b8c3cd30dc3a342e` 发布正式版。[GitHub Release](https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/tag/v0.7.0) · [正式发版工作流](https://github.com/zxbb1190/VoxGo_game_voice_trans/actions/runs/48485654950)

| GitHub 附件 | 字节数 | 实际下载 SHA256 |
| --- | ---: | --- |
| Lite | 157,317,319 | `8ba538cb1ec2185e961bb251823788054ba85f1cc99999092fda5194fa952030` |
| Full | 737,116,867 | `542aa5dbfffa2c2e9781b5c054fe4ee6b432d61f7782d8b9cd1a2bb4141570d4` |
| Full-CUDA | 1,327,835,678 | `10ea08daa365e18d7a7958a33ccbfe9c5eace1a01d56a3873bc4d04dfcd9521d` |
| CUDA 运行时 | 590,591,593 | `cb82b51d772f09051346c6954f6820b2c28418098bc191f0a6cd502be077e051` |

- 四个 ZIP 从正式下载地址回读，大小、SHA256 与 GitHub Release 一致，ZIP CRC 校验通过。Full-CUDA 通过 HTTP 分段下载并按顺序重组后核对整包摘要。
- Actions 自动登记三种包型的独立统计凭据。正式发布后从已下载的三个包读取内置配置，以只读配置请求核对生产服务返回的版本和包型。
- Actions 通过 Lite、Full 和 Full-CUDA 的增量更新及回滚验收，归档 `patch-base-v0.7.0` 构建基线。[Code Quality](https://github.com/zxbb1190/VoxGo_game_voice_trans/actions/runs/48485489701) 首次遇到 Windows 日志轮换并发读取错误，同一代码重跑通过。
- GitCode 上传约用 16 分钟，原工作流完成同步并核对公开下载。独立从固定地址回读的 Lite ZIP 与 GitHub 的字节数及摘要一致。[GitCode Lite](https://gitcode.com/zxbb1190/VoxGo/releases/download/v0.7.0/VoxGo-v0.7.0-lite.zip)
- Pages 发布提交为 `fc6044ec1a9bc0d5d73a20aa02c6bf323564624c`。已回读中、英、日、韩、俄首页、版本日志及公开更新清单。用 0.6.2 版本的检查逻辑从正式清单检测到 0.7.0、两份七条短更新说明和各包型完整下载地址。[官网更新日志](https://voxgo.cn/changelog/v0.7.0/) · [客户端更新清单](https://voxgo.cn/update.json)
- 三种包型在 RC10 做过保留设置及模型的整包升级演练。本次上线复验使用 0.6.2 检查逻辑访问线上清单，正式包的安装与回滚验证见 Actions 的 Windows 作业。
