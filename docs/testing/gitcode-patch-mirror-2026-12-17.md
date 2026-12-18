# GitCode 增量镜像验证 · 2026-12-17

使用 [GitHub v0.7.1 原始附件](https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/tag/v0.7.1) 和官网签名清单，在 [GitCode 独立仓库](https://gitcode.com/zxbb1190/VoxGo-patches/releases/tag/v0.7.1) 建立同名历史镜像，状态为预发布。仅上传下表三个 ZIP，共 25,870,558 字节。未上传客户端源码、安装包或密钥。

| 包型 | 字节数 | ZIP SHA256 |
| --- | ---: | --- |
| Lite | 8,537,322 | `57f89dcd68d53fd1215313e926a325c2b4ffb1ad9bceb33ba66d733f0abd8cef` |
| Full | 8,537,351 | `23f140820c6e482c383d5af8786631daab5450b059c87dbd806150d025671922` |
| Full-CUDA | 8,795,885 | `22daa6170ade97d4551b43be54900bc7358c4cd94c444d3395fd0550e11e3399` |

## 真实下载与切换

隔离验证程序仅为这三个已知摘要临时增加 GitCode 历史镜像地址，保留 GitHub 原地址作为备用。使用本地新下载器的实际下载、重定向、校验和暂存逻辑。三组均读取线上签名索引并实际请求公网，无模拟响应。表内为本机单轮每条路线的下载与校验用时，含失败请求，不含索引获取与安装。三种包型并行测试，网络及缓存状态可能变化。

| 包型 | 仓库创建前 | 仅 Full 就绪时 | 全部上传后 |
| --- | --- | --- | --- |
| Lite | GitCode 403 → GitHub 4.719 秒 | GitCode 404 → GitHub 16.875 秒 | GitCode 1.484 秒 |
| Full | GitCode 403 → GitHub 6.109 秒 | GitCode 2.422 秒 | GitCode 0.515 秒 |
| Full-CUDA | GitCode 403 → GitHub 18.953 秒 | GitCode 404 → GitHub 30.234 秒 | GitCode 1.328 秒 |

三个包型在两端下载的 ZIP 均与原件逐字节一致。核对 0.7.0 基线、签名、目标文件清单及 ZIP 内各文件摘要。分别使用回退下载和 GitCode 直接下载的文件，在六份临时 Windows 安装中验证运行中延后更新、退出后安装、再次启动、配置与模型缓存保留。验证程序向临时目录提供已下载的文件，未改动用户安装。

## 发布范围与后续检查

[首次任务](https://github.com/zxbb1190/VoxGo_game_voice_trans/actions/runs/50024201709) 完成建仓及 Full 回读，随后在上传 Full-CUDA 时超时。[Windows 续传任务](https://github.com/zxbb1190/VoxGo_game_voice_trans/actions/runs/50026541024) 跳过已存在的 Full，补齐其余附件并回读全部三个文件。临时分支已删除。主分支仍为 `85b1343e`，GitHub 最新正式版本仍为 v0.7.1，官网更新清单和三份签名索引与原件一致。

0.7.0 和 0.7.1 已分发的程序仍使用原地址。后续真实新补丁需验证更新后的打包客户端和 GitHub 独立补丁仓库的组合。此次未向 GitHub 独立仓库创建任何 Release。
