# 发布流程

接手开发时先查看[开发路线与下一步](ROADMAP.md)，确认候选版本、待验证项和发布范围。

## 当前维护流程

本页记录可重复执行的发布步骤；实际版本、附件和镜像状态以本次发布验证为准。
[2026-10-30 的 v0.6.0 计划](testing/history/release-plan-v060-2026-10-30.md)已归档，
其中的“待发布”“已获授权”等描述只属于当时的任务。

1. 明确本次版本和需要发布的变体；现有发布工作流默认构建四类附件。仅构建 Lite 时，应显式选择对应构建参数并逐项确认更新清单兼容行为。
2. 先通过[日常回归与质量检查](testing/README.md)，再完成对应变体的真实打包、启动和升级验证。
3. 发布前核对版本文件、双语说明和附件 SHA256；缺少的变体不能链接到不存在的文件，也不能用旧文件冒充新版本。
4. 取得本次发布授权后才推送标签、发布或更新官网。日常 CI 不创建 Release、不部署、不推送代码。
5. 从正式固定下载地址回读附件，验证字节数和 SHA256，再同步更新清单、官网五语言页面和 README。
6. GitCode 的完整包仓库仅镜像同一份正式 Lite，独立补丁仓库只同步差异 ZIP。镜像失败时按下文流程补发。
7. 将本次交付结论链接到[历史证据索引](testing/evidence/README.md)；旧验收结果不能替代本次验证。

## 上报通道与正式包凭据

源码、普通本地打包和 Fork 默认用社区入口，遵循客户端现有的基础统计与详细统计授权设置。后台把这部分计入“未知构建”。已经发出的 0.6.2 等旧包继续访问旧入口；匹配已发布版本与包型的记录进入“旧版未验证”。只有通过对应凭据校验的发布组合进入官方指标。

### 首次启用（0.7.0）

1. 取得部署授权后，备份 voxgo-api 数据库，按顺序应用 D1 迁移 `0012_community_builds.sql`、`0013_verified_telemetry.sql`、`0014_release_credentials.sql`、`0015_mobile_view.sql` 并部署配套 Worker。保留旧数据。以后新增正常版本无需再改 Worker 配置。
2. 在官方 GitHub 仓库创建受保护的 Environment `voxgo-release`。限制可用来源为受保护的 `main` 分支和 `v*.*.*` 标签。需要维护旧版本时再允许对应的受保护 `release/X.Y.Z` 分支。限制能修改工作流、这些分支和标签的人员权限，按需启用环境审核。整包的登记和构建是两个独立作业，按环境规则可能需要分别批准。
3. 在该环境只需新增一个统计 Secret `VOXGO_TELEMETRY_MASTER_KEY`，使用密码管理器产生的 32 个随机字节（64 位十六进制）。密钥独立于补丁签名密钥，妥善保管恢复副本。无需在开发机保存文件、逐包上传 Secret、配置统计地址或向 Actions 提供 Cloudflare 令牌。切勿将主密钥写入代码、命令行、日志或附件。
4. 首次联调可从已审核的 `main` 手动运行 **Publish Release**，输入 `0.7.0` 并勾选 `register_only`。**这会写入正式登记表**，须先获得授权。此模式只登记并校验三个包型，不会创建标签、构建或发布。常规发布自带登记，无需提前运行。

### 每次发布

- 完整发布使用与 `APP_VERSION` 一致的 `vX.Y.Z` 标签，或在 `main` 上手动运行并取消勾选 `register_only`。Actions 使用 HMAC-SHA256 按版本、包型、轮换序号派生三份独立凭据。只有登记作业具有 `id-token: write`。它把版本、包型、序号和 SHA-256 摘要绑定到 [GitHub OIDC](https://docs.github.com/en/actions/reference/security/oidc) 的 audience，发送至 `https://api.voxgo.cn/internal/release-credentials`。Worker 校验签名、仓库及所有者 ID、工作流、环境、事件和 Git 引用，再原子登记。CUDA 运行时附件没有凭据。
- 登记和打包前均用三份凭据请求官方配置，逐个核对 `x-voxgo-build`。认证失败、绑定不符或服务不可用都会阻止继续。登记早于构建，登记成功仅表示已授权构建。失败后可用相同版本、主密钥和序号安全重跑。只有对应包型的派生凭据进入其程序。发布后用正式包核对上报和三个通道的统计归类。
- 同一版本的 r1、r2 等修订只派生并校验已有凭据，无登记写权限。跨版本补丁从新版本的实际目标文件生成，沿用目标版本所登记的凭据。旧版本凭据继续有效。若主密钥丢失或意外更换，停止发布并恢复原密钥，避免影响旧版本修订。
- 用户授权与采样开关保持不变。已分发程序的凭据可以被提取，验证仅说明请求方持有该版本、包型的凭据，不能证明程序未经改动。

### 单包撤销与换发

经授权后按 voxgo-api README 的条件更新撤销指定版本、包型和序号。保留历史行。新请求立即停止通过，旧工作流重跑无法恢复已撤销的凭据。需要换发时在环境 Variable `VOXGO_TELEMETRY_GENERATIONS` 中只递增对应条目并保留其他条目，例如 `{"0.7.0/lite":1}`。默认序号为 0，平时无需设置该变量。用该版本的受信任标签或版本匹配的 `main` 运行 `register_only`，再发布含新凭据的修订或新安装包。未升级的旧包仍无法通过认证。

## Windows 文件级修订补丁

首次启用时发布一个版本号高于现网的完整基础版。旧客户端仍从 `update.json` 获取完整包。新客户端使用基础版本号、版本类型和本地修订号选择补丁。在设置的「关于」页可以看到已安装的修订号、关闭自动下载或打开官网获取完整包。

### 基础版的签名与构建

正式基础版工作流读取 GitHub Actions **Variable** `VOXGO_PATCH_PUBLIC_KEY`。补丁工作流的签名步骤读取 **Secret** `VOXGO_PATCH_SIGNING_KEY`。两者分别是同一 Ed25519 密钥对的 32 字节原始公钥和 32 字节私钥种子的标准 Base64 编码。使用发布方保管的密钥，备份私钥。测试用临时密钥仅用于本地验收。更换信任公钥时发布新基础版。

本地构建时，通过进程环境变量传入公钥，照常运行 `scripts/build_portable.ps1`。带公钥的完整包以根目录的 `VoxGo.exe` 为唯一启动入口。主程序位于 `_internal/VoxGoApp.exe`，启动器使用独立的 `_updater` 和根目录的 `patch-base.json`。本地不提供公钥时仍可构建传统预览包。

基础版 Release 向用户提供四个 ZIP。发布工作流先将三个版本类型的 r0 文件清单、Python 版本和依赖锁定文件归档到专用 Git 标签 `patch-base-v<基础版本>`，再上传安装包。补丁工作流按基础版本从该标签还原五个文件。重复发布时归档内容必须逐字节一致。

### 增量更新独立仓库

从 0.7.3 开始，主仓库正式 Release 只上传 Lite、Full、Full-CUDA 和 CUDA 运行时四个 ZIP。GitHub 自动生成的源码链接不计入上传附件。官网更新清单和签名索引继续由主仓库维护。GitCode 的 `zxbb1190/VoxGo` 仍仅同步 Lite 完整包，补丁使用独立仓库。

| 类型 | 附件位置 |
| --- | --- |
| 0.7.0 → 0.7.1 | 保留主仓库 [v0.7.1](https://github.com/zxbb1190/VoxGo_game_voice_trans/releases/tag/v0.7.1) 的所有附件和原有官网签名索引 |
| 0.7.0 / 0.7.1 → 0.7.2 | 独立仓库保存 ZIP 和六份修订清单。仅此一次在主仓库 v0.7.2 额外附上六份签名索引引用的 ZIP，按 SHA256 去重 |
| 后续跨版本增量 | [VoxGo-patches](https://github.com/zxbb1190/VoxGo-patches) 中与目标版本同名的 `vX.Y.Z`，含差异 ZIP 和各基础版本的修订清单 |
| 后续同版本修订 | VoxGo-patches 的 `patch-vX.Y.Z-rN`，含差异 ZIP、修订清单和签名索引 |
| GitCode 增量镜像 | `gitcode.com/zxbb1190/VoxGo-patches` 的同名标签，仅同步以 SHA256 命名的补丁 ZIP |
| r0 基线及工具链 | 主仓库原有的 `patch-base-vX.Y.Z` Git 标签 |

0.7.0 和 0.7.1 的下载器只认 GitHub 主仓库。0.7.2 用[一次性增量过渡](testing/v072-transition-2026-12-18.md)兼容三个包型的三种来源。0.7.0 r0 和 r1 都升到同一基础版的 r2，0.7.1 r0 升到该基础版的 r1。旧启动器和用户数据保留。无法访问 GitHub 主仓库的旧客户端仍需通过可用的完整包渠道升级。不要移动或删除旧附件、重写旧索引或复用旧版本号。

发布 0.7.2 前，工作流必须通过全部九条 Windows 安装、启动与回滚验收。主仓库附件清单由已验签的索引生成，官网同步前还要核对实际附件的文件名、地址、大小与摘要。缺少任何路线、签名错误或出现额外清单文件都会阻止继续。主仓库上的过渡 ZIP 需要长期保留。

主仓库的 `voxgo-release` 环境使用 `VOXGO_PATCH_DEPLOY_KEY` 将公开附件送入 VoxGo-patches。该部署密钥仅对下载仓库有写权限。签名私钥继续由主仓库的签名步骤使用。更新器只根据版本号、修订号和签名内的 SHA256 拼出固定来源的 URL。

传输使用临时分支，单个文件分块后每块至多 48 MiB。下载仓库的接收工作流校验摘要，只有 `incoming/` 分支允许发布，`probe/` 分支只做验证。接收完成会删除该临时分支。主仓库回读线上附件并逐个核对，失败时不推进官网索引。重试时保留已发布内容，若摘要不一致，先查明差异，不直接覆盖。

### GitCode 增量镜像

已于 2026-12-17 建立 [GitCode 独立补丁仓库](https://gitcode.com/zxbb1190/VoxGo-patches)。其中的 `v0.7.1` 是历史镜像验证专用的预发布记录，既有客户端仍使用 GitHub 原地址。见[验证记录](testing/gitcode-patch-mirror-2026-12-17.md)。

1. 跨版本增量和同版本修订均先验证 GitHub 附件。仅在有新补丁时，发布流程使用 `GITCODE_TOKEN` 访问 GitCode 独立补丁仓库。初次同步如果仓库不存在，先确认授权账号为 `zxbb1190`，再创建公开仓库并初始化 README。令牌需有建仓及发布附件权限。也可提前用该账号建好同名公开仓库并初始化 README。客户端无需登录或保存令牌。
2. 发布时只上传经过验证的差异 ZIP，跳过已存在的附件。用客户端同样的下载规则从 GitCode 公开地址回读并核对大小和 SHA256。GitCode 出错会在运行摘要中告警，已经验证过的 GitHub 补丁仍然可用。修复后可仅重跑 `python scripts/publish_gitcode_patches.py --tag <原标签> --assets <已验证的补丁附件目录>`，无需重新签名或覆盖已发布的文件。若同名附件内容不一致，先排查原因。
3. 客户端先验证官网签名索引，再直接下载 GitCode 对应 ZIP。无需 IP 定位或双源测速。GitCode 连接或单次读取超时为 8 秒。传输满 15 秒后平均速度仍低于 32 KiB/s、请求失败、重定向不可信或文件校验失败时，丢弃临时文件并改从 GitHub 下载同一摘要的补丁。取消、退出或本地存储不足时不换源。
4. 首次投用需用真实客户端验证 GitCode 下载和阻断 GitCode 后的 GitHub 回退。核对日志中的下载域名、更新后的版本和保留的用户配置。两处都不可用时，跨版本升级仍提供现有的完整包更新，同版本修订保留原安装并允许重试。

### 发布一个修复

1. 在该基础版的源代码上修复并验证问题，保留 `APP_VERSION`。在 GitHub Actions 手动运行 **Publish a VoxGo revision**，选择含修复的受保护分支 `main` 或 `release/X.Y.Z`，输入已发布的基础版本号和下一个修订号。第一个修订号是 `1`。
2. 工作流只构建用于比较的目标文件。它为每个历史修订生成直达最新修订的 ZIP。文件相同的补丁共用一个以 SHA-256 命名的附件。模型、CUDA 和受保护配置发生变化时，改走完整基础版发布。启动器和它的私有运行时也由基础版交付。
3. VoxGo-patches 的预发布标签为 `patch-v<基础版本>-r<修订号>`。工作流回读附件，验证签名、文件清单和 ZIP 摘要，再更新 `docs/patches/<基础版本>/{lite,full,full-cuda}.json`。官网继续提供基础版完整包。补丁发布没有整包上传或 GitCode 完整包镜像步骤。
4. 官网同步后，用基础版和上一个修订版分别检查一次更新。验证「立即更新」能重启安装，「稍后更新」能保持字幕运行直到自然退出，重新启动后核对修订号。重跑中断的发布时，工作流会验证原标签下已上传的附件，再推进网页清单。

### 跨版本增量更新

客户端查询官网 `patches/<安装基础版>/to-<公开版本>/<包型>.json`。没有匹配路线时提供完整包。主仓库中每个新版本的来源文件位于 `docs/releases/vX.Y.Z.patch-sources.json`，0.7.2 必须提供完整配置，后续版本可省略该文件以仅发布完整包。

以下以 0.7.3 为例。如果 0.7.2 之后没有其他修订，同时支持从完整包和过渡增量包安装的 0.7.2，来源配置如下。

```json
{
  "0.7.0": {
    "lite": ["v0.7.1", "v0.7.2"],
    "full": ["v0.7.1", "v0.7.2"],
    "full-cuda": ["v0.7.1", "v0.7.2"]
  },
  "0.7.1": {
    "lite": ["v0.7.2"],
    "full": ["v0.7.2"],
    "full-cuda": ["v0.7.2"]
  },
  "0.7.2": {
    "lite": [],
    "full": [],
    "full-cuda": []
  }
}
```

每个数组按内部修订号从 1 开始列出已发布的来源标签。r0 清单从基础版归档恢复。若 0.7.3 已作为该基础版的第一次增量更新，后续从同一基础版升级时，来源数组为 `["v0.7.3"]`。同版本修订按顺序填写对应的 `patch-vX.Y.Z-rN`。独立安装的完整包使用自己的基础版清单。

过渡后，0.7.0 基础版从 r2 起、0.7.1 基础版从 r1 起才有新下载器。后续签名索引只给已迁移的修订号提供新路线。跳过 0.7.2 的旧用户通过完整包升级。保护文件变化、差异包超过上限或不小于完整包时，该包型仅提供完整更新。替换根启动器或其私有运行时也需要完整更新。跨版本增量包先在独立仓库完成发布和回读，再发布主仓库附件，最后在同一次官网提交中更新签名索引和完整包清单。

### 验证与恢复

启动器在替换前检查当前程序文件和签名清单，备份受影响的文件并记录事务。新版 Qt 界面就绪后才提交修订号。启动失败或替换中断时恢复旧文件，并跳过该问题修订。发布一个更高的修订号可以恢复分发。问题诊断信息在安装目录的 `.voxgo-patch/last-error.txt`。遇到本地程序文件已被修改的情况，可在设置页打开官网下载完整包修复。

单元回归可运行 `python -m unittest discover -s tests -p test_incremental_update.py -v`。下列 Windows 验收命令操作临时安装副本，使用临时密钥和本地附件验证真实 Qt 启动、跳版、运行中延迟安装和故障回滚。将 `--source` 指向待验收版本的完整目录，依次选择 `lite`、`full` 和 `full-cuda`。

```powershell
.\.venv-win\Scripts\python scripts/windows_acceptance/verify_revision.py --source dist/VoxGo --launcher dist/VoxGoLauncher --edition lite
```

## 写给用户的更新日志

软件更新窗口、官网首页和官网版本页共用 Release 的「更新内容 / What's new」。把用户最能感受到的变化放在第一条，用短句说明他们现在能做什么，必要时给出入口。普通维护和零散修复可以合写「修复已知问题」。需要用户采取行动的兼容问题保留一句提醒。详细操作、文件名和校验信息放在单独的说明段落或下载区。

## 官网静态更新日志

### 五语言官网与SEO维护

官网首页为中文`/`、英文`/en/`、日文`/ja/`、韩文`/ko/`、俄文`/ru/`。中英文首页手工维护，日/韩/俄静态 HTML 由英文首页及 `scripts/website_locales/messages.json` 生成。各语言标题、description、keywords 和分享图说明来自 `metadata.json`。请勿单独编辑生成的三个 HTML 文件。历史详细更新日志和待发布说明仍为中英文。

首页的英文合成对白配有预设译文，中文和英文页面演示英译中，日、韩、俄页面演示英语译为当地语言的在线模式。字幕时间和原文见 `scripts/build_localized_website.py` 中的 `demo_lines`。界面截图放在各语言首页相邻的 `screens/home-*.png`，手机截图共用英中示例。改动首屏文案时同步检查 `docs/assets/home/share-<语言>.jpg`（1200 × 630）。发布脚本仍通过 `hero-version`、镜像链接和版本标签、`CHANGELOG_HOME_START/END` 更新下载区和最近更新。

```powershell
# 仅本地生成/校验，不请求翻译服务，也不部署。
.\.venv-win\Scripts\python.exe -B -X utf8 scripts/build_localized_website.py --write --lastmod 2026-10-29
.\.venv-win\Scripts\python.exe -B -X utf8 scripts/build_localized_website.py --check
.\.venv-win\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -p test_website_localization.py -v
```

`--lastmod`应使用首页实际修改日期；省略时保留已有日期，不改变历史Release日期。更改英文文案后需补齐三语词条；未知文案会使构建报错，不默默生成混合语言页面。版本号和日期参数独立保留，GitCode旧镜像的版本不会随GitHub链接一起被提前提升。

正式发布流程在更新中英文链接后离线生成并检查三语页面，再把五个首页及sitemap一起提交。静态更新日志生成器也会刷新三语首页，并保留五个首页的sitemap入口。新Release正文有新词条时，应在发布前准备翻译；构建失败不会自行调用在线翻译或回退成英文。发布变体须与本次实际构建和校验结果一致。

五个首页均有自指canonical、互相完整的`hreflang`和中文根页`x-default`；保持显式语言链接，不按浏览器语言强制重定向。SEO注重各页自然、准确的正文和独立描述，keywords不做重复堆砌，不将其视为Google排名因素。页面实现通过不代表已收录、排名提升或搜索摘要一定采用description。上站后才可做各URL的真实访问、Search Console和分享卡片验收；本轮没有部署或提交收录。

### 静态更新日志生成

`scripts/build_website_changelog.py` 从已经发布的 GitHub Release 正文读取中英文更新条目、发布日期和附件，生成 `docs/changelog/`、首页最新更新摘要和 `docs/sitemap.xml`。GitHub Release 是唯一的版本内容来源，网页在构建后就是完整静态 HTML，不依赖访客浏览器请求 GitHub API。

本地生成示例：`.\.venv-win\Scripts\python.exe scripts/build_website_changelog.py --tags v0.5.1 v0.5.0`。现有更早版本的 Release 正文缺少双语结构，首次生成应明确指定 `--tags`；不指定时会校验全部正式版本，可能因旧版格式失败。首页只显示最新三个已生成版本。匿名 GitHub API 有速率限制；在 CI 中使用 `GITHUB_TOKEN`。生成后检查版本页与 Release 正文、下载链接和 sitemap，再提交官网文件。

发布工作流现已接入完整双语正文及静态更新日志：`scripts/release_metadata.py notes`从版本文档生成Release正文和四类SHA256；Release成功后，`site`验证四个实际附件与哈希再写更新清单、清理过渡文案并同步README。随后生成当前及既有双语版本日志、五语首页和sitemap，一起提交。GitCode只有回读校验通过才切换新镜像链接。

1. 更新 `voxgo/app_info.py`、`installer/VoxGo.iss` 和 `scripts/build_portable.ps1` 的版本号。
2. 在 `.github/workflows/publish-release.yml` 中同步版本示例和发布说明。
3. 发布说明必须同时填写 `notes_zh` 和 `notes_en`；`docs/update.json` 的下载地址、版本号和 SHA256 必须指向同一个 tag。
4. 运行 Windows 全量测试、`git diff --check`，并用 Windows 便携包验证启动、托盘和更新替换。
5. 提交 `main`，创建并推送 `vX.Y.Z` 标签。GitHub Actions 会构建 Lite、Full、Full-CUDA、CUDA runtime，上传 Release 后再更新 `docs/update.json` 和官网链接。
6. 核对 Release 四个附件、SHA256、双语清单和官网部署状态。当前 Pages 从 `main:/docs` 部署，发布工作流使用 `GITHUB_TOKEN` 推送清单后需要另行触发 Pages 构建。回读线上 `https://voxgo.cn/update.json`，确认版本与四个附件哈希一致。如需精简更新弹窗文案，在 docs/releases 中提供对应版本的 vX.Y.Z.update-notes.json，包含 zh 和 en 两组短文案。更新弹窗按用户设置的语言读取对应的 `notes_zh` 或 `notes_en`，不要在弹窗增加语言切换。

更新器会保留配置、Whisper/离线翻译模型和 CUDA 运行库；首次从不支持应用内更新的旧版本升级仍需手动下载。

## GitCode 国内 Lite 镜像发布规则

### 发布边界

- GitHub 是客户端源码、构建和正式发行版的来源；GitCode 仓库 `zxbb1190/VoxGo` **只发布发行版和 Lite 附件，不上传、推送或同步客户端源码**。
- GitCode 创建版本 tag 时，`target_commitish` 使用该镜像仓库现有 HEAD 的 40 位 SHA，不使用 GitHub 客户端提交，不向 GitCode 执行 `git push`。读取 HEAD 的 `git ls-remote` 不上传代码。
- 每次发版上传 GitHub Release 中的同一份正式 `VoxGo-vX.Y.Z-lite.zip`，不得用 Preview 包替代，也不得为 GitCode 单独重新打包。
- GitHub 正式发布 Lite、Full、Full-CUDA 和独立 CUDA runtime 四个 ZIP；四个主下载地址始终指向 GitHub。自 0.6.1 起，仅 Lite 在同版本镜像通过验证后另提供 GitCode 选项，默认仍为 GitHub。国内用户可取消下载后切换来源，两个来源使用同一个正式 Lite SHA256。
- 0.6.0 的选包逻辑已经发出：Lite 只要已有默认 Whisper 缓存目录，就可能选 Full。务必保留真实 Full 附件，不将 Full URL 指向 Lite。希望保留 Lite 的用户应按[升级说明](releases/v0.6.1.md)手动原地覆盖；即使最初从 GitCode 安装，旧版也不会自动选择该镜像。已通过旧版装入 Full 的用户以后按 Full 更新。
- 国内下载地址固定为：`https://gitcode.com/zxbb1190/VoxGo/releases/download/vX.Y.Z/VoxGo-vX.Y.Z-lite.zip`。

### 凭据配置

- 自动发布：在 GitHub 仓库的 **Settings → Secrets and variables → Actions** 配置 Secret `GITCODE_TOKEN`，使用有权在 `zxbb1190/VoxGo` 创建发行版、上传附件的 GitCode Token。
- 本机补发：脚本从当前进程环境变量 `GITCODE_TOKEN` 读取凭据。可临时从本地 `docs/gitcode-token.txt` 载入，该文件只能包含 Token；确认 `git check-ignore docs/gitcode-token.txt` 命中忽略规则且文件未被跟踪后再使用。
- 本地 Token 文件不等于 GitHub Actions Secret；本机发布成功不能视为 CI 凭据已经配置。
- Token 不得写入源码、发布说明、命令参数、日志或 Git 提交；不得打印文件内容。用完清除当前进程临时环境变量。

### 自动发布链路

1. GitHub Actions 完成测试、正式包构建、双语说明及 SHA256 计算，发布 GitHub Release。
2. `Sync GitCode Lite mirror` 步骤读取 Secret 和镜像仓库现有 HEAD，调用 `scripts/publish_gitcode_release.py`。
3. 脚本先核对本地 Lite ZIP 与 GitHub SHA256，再查询或创建同版本 GitCode Release，取得预签名上传地址并 PUT 上传原文件。
4. 脚本从官网实际使用的固定国内下载 URL 执行完整 GET 下载，核对字节数及 SHA256 一致后，镜像步骤才输出 `verified=true`，清单步骤只读取本次运行的这个结果。生成清单时还会与 GitHub Lite 附件公布的 digest 核对；若 GitHub 未提供 digest，暂不启用国内更新源。
5. 镜像校验成功后，`release_metadata.py site --mirror-verified` 同步官网入口，并在清单写入可选的 `gitcode_lite: {version, url, sha256}`。版本和摘要必须与主清单的 `latest`、`sha256_lite` 一致。失败或无凭据时省略该字段（不继承上次记录），GitHub 照常发布；官网可明确标注上一版国内镜像，但客户端不能用旧包更新。旧客户端忽略新增字段。

已有同名附件仅在下载校验一致时跳过；文件大小或 SHA256 不一致必须报错，不得覆盖不同文件或强行视为成功。重试前先排查失败原因。

### 本机补发步骤

1. 下载本版本 GitHub 正式 Lite 附件，准备该发行版的 UTF-8 双语说明和 GitHub 公布的 SHA256。
2. 在仓库根目录执行下列 PowerShell 示例，替换版本、附件路径、说明路径和预期哈希：

```powershell
$tag = "vX.Y.Z"
$zip = "release/official-$tag/VoxGo-$tag-lite.zip"
$notes = "release-notes.md"
$expectedSha256 = "<GitHub正式Lite附件的64位SHA256>"

$mirrorHead = git ls-remote https://gitcode.com/zxbb1190/VoxGo.git HEAD
if ($LASTEXITCODE -ne 0 -or -not $mirrorHead) { throw "Cannot resolve GitCode mirror HEAD" }
$mirrorCommit = ($mirrorHead -split '\s+')[0]

try {
    $env:GITCODE_TOKEN = (Get-Content -LiteralPath docs/gitcode-token.txt -Raw -Encoding UTF8).Trim()
    .\.venv-win\Scripts\python.exe scripts/publish_gitcode_release.py `
        --tag $tag --zip $zip --notes-file $notes `
        --sha256 $expectedSha256 --target-commitish $mirrorCommit
    if ($LASTEXITCODE -ne 0) { throw "GitCode mirror synchronization failed" }
} finally {
    Remove-Item Env:GITCODE_TOKEN -ErrorAction SilentlyContinue
}
```

3. 仅在上一步验证成功、且此 tag 仍是当前正式版时补登记。将同一正式清单中的四个 SHA256 赋给 `LITE_SHA256`、`FULL_SHA256`、`FULL_CUDA_SHA256`、`CUDA_RUNTIME_SHA256` 环境变量，运行 `scripts/release_metadata.py site --version X.Y.Z --mirror-verified`，再按上文重新生成和校验五语官网。不要把旧 tag 的重试结果写进新版本清单。
4. 核对差异只更新预期镜像信息，保留 GitHub 四个正式下载地址及哈希；按发布授权同步官网。回读线上清单和各语言 Lite 链接，并用带模型缓存的 Lite 验证两种来源均准备相同的安装包，Full/Full-CUDA 不显示国内选项。

### 发版完成检查

- GitCode 同版本发行版及 Lite 附件存在；固定下载 URL 可实际 GET 下载。
- GitCode 下载文件与 GitHub 正式附件的大小、SHA256 完全一致。**不能仅靠 HEAD 判断可用性**：历史验证中曾遇到 GitCode HEAD 返回 401，而有效 URL 的 Range GET 返回 206；最终以完整 GET 和哈希校验为准。
- 中英文官网均已部署正确的国内版本链接和标签；GitHub 更新清单保持正确，不被镜像失败拖住。
- GitCode 仓库源码分支未改变，没有上传客户端源码；Token 文件未被 Git 跟踪或提交。
- 若镜像仍失败，状态必须写明“GitHub 已发布，GitCode 待补发”，不能宣称双源发版全部完成。

### v0.5.1 验证记录

2026-09-23 已使用本机 Token 文件完成 GitCode v0.5.1 Lite 发布，未上传客户端源码；附件大小为 `137456522` 字节，SHA256 为 `5bade5ef1f90c4eb22e17719bbaadc5edf23d2d65e507b4b9e1ef2660b9468c9`，与 GitHub 正式包一致。中英文官网国内入口已更新并部署。此记录不代表后续版本的镜像或 GitHub Actions Secret 已就绪，每次发版仍须执行上述检查。
