# VSCodium／RSCode 扩展同步

插件与可迁移设置由 Git 管理；账号令牌、钱包、运行状态、工作区历史、machine ID、
本机 JDK 路径不进入仓库。共用设置在 `../dot_config/private_VSCodium/User/settings.json`，
Gentoo Linux RSCode 设置在 `../dot_rscode/User/settings.json`，
Windows VSCodium 紧急回退设置在 `../windows_setting/AppData/Roaming/VSCodium/User/settings.json`，
Windows RSCode 主设置在 `../windows_setting/private_dot_rscode/User/settings.json`。
Gentoo PC 已于 2026-12-29 退役 VSCodium，当前主编辑器是用户级 Flatpak RSCode；
本目录名和清单名继续保留，以兼容 Windows 回退与历史配置。

## 唯一插件清单

- `extensions-common.txt`：两端共用的有效插件 ID，不锁发布版本。
- `extensions-linux.txt`、`extensions-windows.txt`：平台专属功能；Remote WSL 仅在 Windows。
- `extensions-excluded.txt`：已替换的旧组合、重复后端及与 Java21 策略冲突的插件。

保留 IDE 功能，按语言整理实际组件，避免通过大包反复装回冲突依赖：

| 功能 | 当前组合与边界 |
| --- | --- |
| Java／JVM 项目 | Oracle Java + Maven for Java + Gradle for Java + Spring Initializr；所有 JVM 保持 Dragonwell Standard21 |
| 项目模板 | `Maven: Generate from Maven Archetype`、`Gradle: Create a Gradle Java Project...`／Advanced、`Spring Initializr: Create a Spring Boot Project...`，不局限于 Oracle 自带模板 |
| Python | Python、Pyright、Ruff、Black、debugpy、原生环境管理与 Jupyter；保留 Django/Jinja、docstring 与缩进功能 |
| Rust | rust-analyzer 原生测试视图、补全与运行入口，保留 TOML 支持；移除旧测试适配器／转换器组合 |
| C/C++、构建与文档 | Clice 接管 C/C++／CUDA 语言服务；排除功能完全重合的独立 clangd／ccls 与重复 CMake 插件，保留 C/C++ 语法着色、CMake Tools／xmake、Typst、Markdown、Office 等独立组件 |

Red Hat Java 1.58 语言服务器要求并自带 JDK25，与本机策略冲突，因此排除其 Java
大包及 JDT 专用调试／测试后端，使用 Oracle 的编译、调试、测试功能。Kotlin 本轮暂缓。
Python 的独立 Flake8／isort 功能由 Ruff 覆盖；格式化继续使用 Black。
Jupyter 子组件和各语言必要依赖仍保留，不将扩展包成员简单视为重复插件。
`jeff-hykin.better-cpp-syntax` 提供 Clice 未贡献的 C/C++ TextMate 语法，
构建工具负责配置、构建与运行，因此三者不构成完全重合。
[Clice 官方编辑器说明](https://docs.clice.io/clice/guide/editors)指出，
clangd、ccls 与 Clice 同时运行会重复补全和诊断；cpptools 可保留调试器，
但必须关闭其 IntelliSense。因此清单排除独立 clangd／ccls，并通过
`C_Cpp.intelliSenseEngine: disabled` 为将来安装 cpptools 保留调试能力。

`twxs.cmake` 与 `ms-vscode.cmake-tools` 都声明 `cmake`／`cmake-cache`
语言和语法；前者只额外提供“在线帮助”命令，因此由功能完整的 CMake Tools
取代并从清单移除。`aminer.codegeex` 使用 `activationEvents: ["*"]` 常驻启动，
同时提供补全与聊天，和 CLICE 的编辑体验及现有 Codex 扩展职责重叠；它没有
仓库设置或反向依赖，因此也一并移除。两者加入排除清单，防止扩展包或依赖
重新带回。

CLICE 会读取项目根目录及一级子目录中的 `compile_commands.json`。xmake
扩展现在将编译数据库直接生成到 `build/compile_commands.json`，并在
`xmake.lua` 变化时更新；CMake Tools 继续按现有设置在项目构建目录导出。
CLICE 本身不提供 DAP 调试器。以后若确需 C/C++ 调试，可以安装 cpptools
并保持 `C_Cpp.intelliSenseEngine: disabled`，只使用其调试能力；不得在未经
配置隔离时重新加入 clangd 或 ccls。

供 Gentoo RSCode 和编辑器内 Codex 线程执行的固定规则：

- `clice-io.clice` 是唯一的 C/C++／CUDA 语言服务。
- `jeff-hykin.better-cpp-syntax` 只负责 TextMate 语法着色。
- CMake Tools、xmake 与 Makefile Tools 分别负责对应构建系统，Code Runner
  仅提供显式运行入口。
- `aminer.codegeex`、独立 clangd、ccls 与 `twxs.cmake` 不重新启用。

`oven.bun-vscode` 随 Bun 退役从清单移除并加入排除清单，避免扩展包同步重新安装。
VS Code 内置 npm 扩展的 `npm.packageManager` 与 `npm.scriptRunner` 已支持 pnpm，
当前设置为 `pnpm`，无需另装 pnpm 专用扩展。

## 执行同步

Gentoo Linux 当前只同步 RSCode；默认仅预览：

```sh
gentoo_setting/scripts/sync-rscode.sh
gentoo_setting/scripts/sync-rscode.sh --apply
```

`gentoo_setting/scripts/sync-vscodium.sh` 仅作为手工重装 VSCodium 后的回退工具保留，
不会自动安装 VSCodium；`gentoo_setting/pc/scripts/flatpak-apps.txt` 已移除
`com.vscodium.codium`，正常的新机 Flatpak 部署不会恢复它。

Windows 在更新本仓库后，用 PowerShell 执行；不需要运行完整系统 bootstrap。
Windows 主编辑器使用 `-Editor RSCode`；默认目标保留为 VSCodium 紧急回退入口，
仅在重新安装 VSCodium 时使用：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Apply
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Editor RSCode
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Editor RSCode -Apply
```

上述命令仅为该进程允许执行仓库脚本，适用于未签名脚本被 RemoteSigned 拦截的情况，
不会修改系统执行策略。Windows 的 `extensions.autoUpdate` 使用当前编辑器要求的
字符串 `"on"`，而不是旧版布尔值。

同步先处理已排除项，再补回期望功能。卸载一个包可能连带卸载成员，因此脚本会
重新读取有效索引，不用过时列表判断“已经安装”。安装只依照明确清单，禁止包
自动带回其他成员／依赖，最后核验清单完整且排除项未回流。新增组件前仍需检查
硬依赖与运行时，不能靠强制卸载压过依赖错误。默认预览不修改编辑器。

Windows 的 `bootstrap.ps1 -InstallEditorExtensions` 调用 RSCode 入口，
`-DryRun` 在该扩展步骤只预览。带 `-LegacyVSCodium` 时才调用 VSCodium 回退入口。
Windows VSCodium 已于 Phase V 退役，仅保留紧急重装配置；以后新机
仍需在 Windows 执行和验收，Linux 不离线改写 Windows 系统盘。共享清单不包含
账号、授权或插件内部状态，不据此声称每个扩展的全部功能均已测试。

RSCode 模式将已确认不兼容的 Naily ETS、Remote WSL、Remote SSH 和旧版官方 PR
扩展列为 RSCode 专属排除项；`GitHub Pull Requests` 使用轻量
`nickcernis.github-cli-ui@0.4.0`，保留 `github.vscode-github-actions`。
该选择来自 Phase III 安全审查，默认不会自动安装候选中的 GitLens、Git Graph
或其他 GitHub 认证依赖扩展。

Windows 已在 VSCodium 1.143.17232 上执行安装同步并通过清单复核，用户设置的
chezmoi 差异为空；Oracle Java 27.0.1 已安装，`JAVA_HOME` 对应的 Dragonwell
Standard 21 已核验。此项仅确认安装与配置，重载后的 Java 编译、调试、测试及
其他语言 GUI 功能仍需分别验收。

## Gentoo RSCode Flatpak

Gentoo 实机使用官方用户级 Flatpak `io.github.rokartur.rscode` 作为主力编辑器；
VSCodium 已退役，手工复装和回退资料集中在本节与 Git 历史。RSCode 使用 WebKitGTK；在 `zh_CN` 环境下，
从 RSCode 官方 GitHub Release 下载对应的 `linux-x64.flatpak` 单文件包，按发布页
核对 SHA-256 后执行 `flatpak install --user` 安装；不要从非官方镜像获取二进制。
WebView 的 `sans-serif` 曾回退到文鼎楷体，导致 Project Manager 欢迎页等
WebView 页面出现楷体与标题重叠。chezmoi 会把
`../dot_var/app/io.github.rokartur.rscode/config/fontconfig/conf.d/60-cjk-readable.conf`
部署到该 Flatpak 的用户配置目录，以强绑定优先选择 HarmonyOS Sans SC，
并为 `-apple-system`、`BlinkMacSystemFont`、`system-ui` 设置同一回退顺序。
系统字体策略同时保留 IntoneMono Nerd Font Mono 作为等宽首选、Noto Serif 作为衬线
首选，并通过 `media-fonts/noto -extra` 移除重复字重；`noto-cjk`、`noto-emoji`、
Noto Color Emoji、Noto Sans Math 及基础 Noto 字体继续用于韩文、生僻字、Emoji 和
数学回退，不按 Noto 名称整包删除。
`../dot_rscode/argv.json` 将界面固定为 `zh-cn`，`../dot_rscode/User/settings.json`
保存 Linux 设置，Maven 通过 `../private_dot_local/bin/executable_rscode-host-mvn` 调用
宿主 `/usr/bin/mvn`。修改字体或语言配置后需完整退出 RSCode 再打开；
已有 WebView 和运行中的进程不会热更新配置。
Flatpak 的宿主机命令通过已有的 host-spawn 入口执行，不为此扩大沙箱权限。
该上游单文件包自身声明 `filesystems=host`、`features=devel` 和
`org.freedesktop.Flatpak=talk`，因此能够访问宿主机用户文件并调用宿主命令；
本仓库的用户 override 只设置 `SHELL` 与 GTK/Fcitx 环境变量。这个信任边界
必须保留，安装和升级前应核对官方来源与摘要。
`../private_dot_local/bin/executable_rscode` 提供用户级 `rscode` 命令；
`../private_dot_local/share/rscode-host/bin/executable_zsh` 与
`../private_dot_local/share/rscode-host/bin/executable_bash` 只通过
`flatpak-spawn --host` 调用对应宿主登录 Shell。chezmoi 会生成 Flatpak 用户
覆盖 `~/.local/share/flatpak/overrides/io.github.rokartur.rscode`，把
`SHELL` 指向 `zsh` 包装器，使扩展的 Shell 检测和终端 profile 都能使用宿主
环境；不增加沙箱权限。工作区信任保持启用；Restricted Mode 会忽略终端
profile，需在提示条点击 **Manage** 信任工作区后重载 RSCode。
RSCode 的 Flatpak 调用会继承 shell 已设置的 HTTP(S) 代理环境；需要 Magpie 本机
网关时保持 `127.0.0.1` 在 `NO_PROXY` 中，日常使用 `proxy` 后执行 `rscode` 即可。
RSCode 1.151.0.6 的 Linux 终端移植仍读取
`terminal.integrated.profiles.osx`／`defaultProfile.osx`，沙箱内又没有
`/etc/shells` 中的宿主 Zsh；因此设置同时保留 `.linux` 与 `.osx` 两套
宿主 Zsh/Bash profile，由 `/bin/sh` 展开 HOME 后调用上述包装器。上游改用 `.linux`
后删除 `.osx` 兼容项即可。2026-12-31 复现直接调用 `flatpak-spawn` 时，沙箱专属
工作目录（如 `/app`）在宿主不存在会导致退出码 1。包装器现以 `/.flatpak-info` 判断
沙箱，先从宿主 HOME 启动，再切入有效的项目目录，找不到则回退 HOME。使用移除
`FLATPAK_ID` 的隔离 PTY 测试两个 Shell 和两种目录，四组均成功进入 musl 宿主。

RSCode 1.151.0.6 在 WebView（例如 Codex 对话框）接管键盘时会主动 blur GPUI，
但 WebView 尚未桥接 GPUI 的输入法提交，导致 Fcitx 的 XIM 提交丢失。当前通过
Flatpak 用户覆盖设置 `XMODIFIERS=@im=none` 和 `GTK_IM_MODULE=fcitx`，让
WebKitGTK 改用 GTK/Fcitx Portal；隔离测试已确认 WebView 输入框能收到中文。
该折中使 GPUI 原生搜索框不再走 XIM，可在需要时粘贴中文。上游补齐 WebView
IME 桥接后移除 `XMODIFIERS=@im=none`。配置变更后必须完整退出并重新打开 RSCode。
Fcitx 配置同时将左右 Shift 单击设为中英文切换，保留 `Ctrl+Space`。RSCode
1.151.0.6 的 Linux GPUI 在 WebView 接管键盘时不转发单独修饰键，所以 Codex
对话框内 Shift 不会到达 Fcitx；暂用 `Ctrl+Space` 切换，Shift 在终端和其他
GTK/Qt 应用仍有效。2026-12-31 复查发布标签及上游 main，`webview/linux.rs` 的
`takes_key()` 仍明确排除单独修饰键。完整修复需上游正确转发修饰键按下与释放，
并验证 Shift 组合键不触发误切换。
`../dot_rscode/User/settings.json` 将 `chat.fontSize` 设为 12、
`chat.editor.fontSize` 设为 11，使 Codex 对话框和代码块略小；当前 RSCode
不提供资源管理器独立字号，GPUI 窗口缩放也尚未实现，不能靠设置放大侧栏。

Flatpak 自带的 16-bit PNG 在部分 Qt/KDE 图标查找路径下显示为空白。安装或更新
RSCode 后由普通用户运行
`python3 gentoo_setting/pc/scripts/install-rscode-icon.py`，脚本会从 Flatpak
导出图标生成标准 8-bit RGBA 的用户 hicolor 图标并刷新缓存。

## Gentoo VSCodium 退役与回退

2026-12-29 起，Gentoo PC 不再安装系统级 Flatpak `com.vscodium.codium`，
`~/.vscode-oss`、`~/.var/app/com.vscodium.codium`、`~/.config/VSCodium` 和
系统启动器已清理；系统级旧 `codium`、`vscodium`、`musl-codium-resume` 入口也已移除，
`codex` shim 优先且仅从 RSCode 或官方 VS Code 扩展目录查找后端。当前编辑器入口是
用户级 `rscode`；扩展清单、通用回退设置、
`sync-vscodium.sh`、`launch-codium.py` 与 Node 包装器保留在本仓库历史中，
正常 bootstrap 不会重新部署它们。

仅在需要紧急回退且已单独核对数据与依赖时，才手工恢复 VSCodium：

```sh
flatpak install --system flathub com.vscodium.codium
```

随后从 Git 历史恢复对应的 `~/.local/bin/codium` 与 `~/.local/bin/vscodium`
入口，并仅在确认后运行 `gentoo_setting/scripts/sync-vscodium.sh --apply`。
不要把 `com.vscodium.codium` 加回 `flatpak-apps.txt`；VSCodium 与 RSCode
扩展目录不同，回退前需确认 Codex 扩展和用户数据目录没有被混用。

## Java21 与 Flatpak 边界

Windows 可安装 Scoop 的 `dragonwell21-jdk` 与 `maven`，然后核验 `java -version`
与 `mvn -version`；不跟随 Maven 的通用 OpenJDK 建议安装另一套 JVM。
Maven／Gradle 优先使用项目自己的 wrapper，升级由项目管理。

Gentoo 原生 Maven 由 Portage 管理。Flatpak 专用设置由
`../gentoo_setting/pc/scripts/configure-postboot-user.py` 合并：Maven 桥接脚本只在
SDK 中通过包内 `host-spawn` 调用宿主 `/usr/bin/mvn`，在宿主终端直接调用原生
Maven，不固定扩展版本路径，不混用 SDK 与宿主库。不要将该本机路径复制到 Windows。
本机已通过 Maven archetype 项目生成及 SDK→宿主的 Java21 编译／JUnit 测试。
Maven 不自动读取 shell 的 HTTP_PROXY；需要下载依赖时，在本机私有
`~/.m2/settings.xml` 配置 Maven 标准代理。国内镜像可放入激活 profile 的
repositories／pluginRepositories，保留 Central 回退；本机已核对阿里云 Central
镜像的样本 POM 与官方一致，并以默认 settings、独立空缓存通过合成项目测试。
实际代理地址、凭据和用户 settings 不进入仓库，也不直接复制到 Windows。

Flatpak 的 RSCode 宿主终端通过用户级 Zsh 包装器保持 PTY／作业控制与宿主登录环境；
已有终端进程不会热更新，需新开终端或完整退出 RSCode 后重开。

保留工作区信任、关闭遥测，不新增自动上传源代码的 AI 插件。模板生成器可能在
用户主动调用时向服务提交项目选项，不自动提交真实项目、身份或私有源码。

## Gentoo Codex：共享配置与可选 Magpie 路由

Magpie 的 Linux 图形版在 musl PC 上使用 Portage 原生源码包
`app-misc/magpie`。使用时保持 Magpie 在运行，网关仅监听
`127.0.0.1:3425`。Magpie 的出站代理在 Settings 中选自动，配置见下文；RSCode 按
现有 `proxy` → `rscode` 流程启动。Flatpak 会继承调用环境的代理变量，并保持
`127.0.0.1` 在 `NO_PROXY` 中，让编辑器直连本机网关。

### 使用官方配置与原装后端

CLI 与 RSCode Codex 共用 `~/.codex`，包括配置、登录、会话、插件和 skills。
Magpie 按官方方式修改这份 `config.toml`；因此在 Magpie 中改变 Codex 的模型，
也会改变 CLI 的默认模型，不再维持一份仅供编辑器使用的独立路由配置。

Codex 插件保留扩展自带后端，`chatgpt.cliExecutable` 不设置。先前的
`codex-runtime`、部署器、内存模型目录及逐进程 `-c` 路由注入已撤回，不修改扩展文件，
不固定扩展版本。标准 `openai_base_url`／`model_providers` 等字段由 Magpie 管理，
不再自行拼接模型列表或读取认证令牌。

ChatGPT 登录下，Magpie 使用 `openai_base_url` 接入，Codex 自身模型和 Magpie 模型
可出现在同一列表；API key 模式的 provider 和 `magpie-models.json` 也由 Magpie
按需生成，不人工删除其必要配置。经本机网关处理的请求可能携带现有 ChatGPT 授权；
仅在信任本机 Magpie 时启用，供应商密钥和账号文件不进入仓库。

网关退出不会自动把请求重发给其他供应商。改变 provider 后，已有会话的兼容性仍需
分别核验；不要为恢复列表可见性而批量改写历史数据库，也不要同时写同一个活动会话。

### 日常启动

先打开 FlClash 和 Magpie。在 Magpie 的 Providers 添加供应商，随后从
**Agents → Codex** 选择模型。日常从终端启动 RSCode：

```sh
proxy
rscode
```

`rscode` 由 [用户级启动器](../private_dot_local/bin/executable_rscode) 调用 Flatpak，
不选择模型，也不需要专用菜单项。Flatpak 会继承代理环境；VSCodium 的方案已不再
作为当前流程。
更改模型接入配置后，先结束当前任务，再执行 **Developer: Reload Window**；
启动环境改变时需要正常退出全部编辑器窗口后重开。正在生成的请求不在中途切换。

### 重建本机配置

以下适用于 Gentoo musl PC。原生 Magpie 的 **Codex** 行对应 OpenAI 扩展，
直接读取共享的 `~/.codex`；RSCode 的 Flatpak 环境也使用该目录：

```sh
install -d -m 0700 "$HOME/.codex"
magpie update auto off
MAGPIE_ADDR=127.0.0.1:3425 magpie
```

待活动请求结束后正常重启 Magpie，再从 **Agents → Codex** 选择模型。
不另行安装路由器或复制登录文件。需要更新用户级命令时，从 dotfiles 根目录
以桌面用户执行：

```sh
install -d -m 0755 "$HOME/.local/bin"
install -m 0755 private_dot_local/bin/executable_rscode "$HOME/.local/bin/rscode"
install -m 0755 private_dot_local/bin/executable_codex "$HOME/.local/bin/codex"
```

从旧适配器升级时，在用户设置中仅删除指向 `~/.local/bin/codex-runtime` 的
`chatgpt.cliExecutable`，随后移除该启动脚本，不覆盖整份编辑器设置。
本机撤回前的备份集中保存在 `~/.local/state/codex-runtime-backup/`。
本机旧 `codex-staging` 的三份会话及必要历史索引已合入主目录，原装后端回读共42轮
历史通过。两份会话依赖 `thread_history` 数据库，仅复制 JSONL 会漏显示；此次在同结构
副本验收后，仅追加缺失会话的记录，不覆盖现有行、不改变 provider，原始数据库另有备份。
新机不需要执行历史合并，也不要将本机数据库直接复制过去。
历史合并不能只看 JSONL 摘要：原装后端会补充记录序号、合并重复会话元数据，
并将旧格式内容物化到历史数据库。应以同一原装后端对照回读正文和工具内容，
不把规范化后的文件覆盖回旧格式。本机已于2026-11-29完成对照核验，并在 Magpie
重开、确认无旧路径占用及现用配置引用后，删除旧 `codex-staging`。必要的原始会话、
配置和数据库备份仍集中保留，现用主目录不受影响。

### Magpie 原生安装与更新

`gentoo-zh/app-misc/magpie-bin` 提供 glibc 预编译 GUI。本机采用
[源码配方](../gentoo_setting/pc/patchsets/magpie-native-0.1.7041/)，
由原生 WebKitGTK 4.1、GTK3 和 Go 构建。2026-12-21 已安装 v0.1.7041，
在隔离显示环境中验证图形窗口和网关，并迁移实际配置至 `~/.config/magpie`。
原生程序接管原端口，现有 Codex 继续工作；旧 Magpie Flatpak、便携 Git、
内置 Node、override 与无人引用的用户级运行时已清理。迁移前配置留在本机私有
状态备份中。

更新由 Portage 管理，更新配方或上游合入后先预演。保持 Magpie 内置更新关闭：

```sh
magpie update auto off
emerge -pv --update app-misc/magpie
# 由拥有 Portage 权限的用户执行
emerge --update app-misc/magpie
```

Linux 的 `private_dot_local/bin/executable_codex` 对应 Windows 的
`windows_setting/private_dot_local/bin/executable_codex.cmd`，部署到
`~/.local/bin/codex`。它按修改时间选择
`~/.rscode/extensions/openai.chatgpt-*/bin/linux-x86_64/codex`
（保留 `linux-aarch64` 分支，并保留 `~/.vscode-oss/extensions` 与
`~/.vscode/extensions` 作为手工回退路径），不固定扩展版本。
原生 Magpie 已识别宿主 Codex 扩展路径；使用共享 `~/.codex`，
保留扩展自带后端。

### context-mode、pnpm 与 RSCode

Magpie 的 Codex context-mode 开关首次启用时会调用 Codex 自己的
`codex plugin marketplace add mksglu/context-mode` 与
`codex plugin add context-mode@context-mode`，并通过解析 `~/.codex/config.toml`
中的 `[plugins."context-mode@context-mode"]` 判断启用状态。原生 Magpie 使用
宿主 Git、Node 和 RTK。原生 RTK 的统计目录为 `~/.local/share/rtk`，
共享 Codex 的 `writable_roots` 与 Magpie 的所有权记录均已迁移至此目录。
RSCode 复用宿主工具链和共享 `~/.codex`，不再依赖 VSCodium 的 Flatpak 启动器。
历史回退启动器 `gentoo_setting/pc/scripts/launch-codium.py` 只在手动重装
VSCodium 后使用；正常 Gentoo 部署不会安装它。

用户级 CLI 统一使用 pnpm 安装和更新。`dot_config/pnpm/config.yaml.tmpl`
将 `globalBinDir` 指向 `~/.local/bin`；`dot_zshrc`、`dot_bashrc` 已在目录存在时
将其加入 PATH，也提供 RTK 与 Codex 扩展入口，重复加载不会新增相同目录。
Bun 已于 2026-12-26 退役，`.bun/bin` PATH、`dot_bunfig.toml` 与旧 Bun 全局副本
已移除，仅保留 pnpm 管理的用户级 CLI。

```sh
pnpm add --global context-mode
context-mode setup --yes --agents codex
context-mode doctor --agents codex
```

Codex 官方插件市场缓存仍提供 MCP、hooks 和 skills，Magpie 也据此识别
启用状态。全局 CLI 负责安装、修复及诊断，保留 Codex 管理的插件注册和缓存。
2026-12-21 全局 CLI 及 Codex 插件均为 2.2.23；用户完成官方 setup 的信任步骤，
宿主及 VSCodium 沙箱中的 doctor 均通过配置解析、插件列表、MCP 握手、
hooks 注册和试运行、skills 检查；实际会话的 hook-seen 复查也已通过。
原生 Magpie 官方 Web 界面的
`GET /api/library/ctxmode` 返回 Codex 已启用、版本 2.2.23、Node 26.13.1
满足最低版本要求。`billion-context` 已卸载，当时全局 CLI 由 Bun 管理。
2026-12-25 原生 Magpie 0.1.7041 网关及 RTK 1.4.0 复查通过；
Codex 插件和当时的 Bun 全局 CLI 均更新至 context-mode 2.2.24。
插件更新后 Codex 会重新要求信任改动的 hooks，官方 `context-mode setup --agents codex`
可重新确认四项 hook 的状态。本次 setup、doctor、MCP、hook-runs 与 hook-seen 均通过；
MCP 版本联网检查超时，已另经本机代理核对 npm registry 与官方 Git 标签。
2026-12-26 在原生 Portage 安装 `sys-apps/pnpm`（12.30.1）后，将全局 CLI 从
Bun 迁移到 pnpm：`pnpm add --global context-mode` 安装与 Codex 插件缓存一致的
2.2.25，移除 Bun 全局旧副本，并由官方 setup 恢复四项 hooks 信任。
`context-mode doctor --agents codex` 的配置、插件、MCP、hooks 与 skills 检查通过。
Bun 本体、`.bun/bin` PATH、`~/.bun`、`~/.bunfig.toml` 与 Bun 编辑器扩展均已
随后退役清理，当前仅由 pnpm 管理全局 CLI。
2026-12-27 Windows 实机也完成迁移：Scoop 安装 pnpm 12.31.0，Node.js 为
26.15.1，pnpm 全局 context-mode 2.2.25 与 Codex 插件一致；官方 setup 恢复
四项 hooks 信任，doctor 通过。VSCodium 扩展清单同步通过，Code Runner 和
npm 包管理器设置已应用，旧独立 Bun 与其全局目录、PATH、配置和缓存已清理。
Windows 具体恢复命令见 [Windows 配置说明](../windows_setting/README.md#magpie-and-context-mode)。

旧 VSCodium 回退环境曾把 `$XDG_DATA_HOME/node/bin` 加入 PATH，供 context-mode
的 MCP 与四个 hooks（SessionStart、UserPromptSubmit、PreToolUse、PostToolUse）
直接调用 `node`。该包装器现已退役；只有手工恢复 VSCodium 回退环境时才参考
[`gentoo_setting/pc/scripts/install-codium-node-wrapper.sh`](../gentoo_setting/pc/scripts/install-codium-node-wrapper.sh)
的 Git 历史。此前验证过 `node --version` 为 v24.21.0，`node:sqlite` 可用。
重新建立旧回退数据时曾执行：

```sh
gentoo_setting/pc/scripts/install-codium-node-wrapper.sh
```

安装前配置备份集中在 `~/.local/state/magpie-context-mode-backup/`。关闭插件
时在 Magpie 中关闭开关，或执行 `codex plugin remove context-mode@context-mode`；
当前 RSCode 流程不依赖该 VSCodium Node 包装器；手工恢复回退环境时仍可运行
包装器脚本的 `--cleanup` 退役。

### Magpie 同步自动选代理

在 Magpie 的代理设置中选 **自动**。本机在
`~/.config/kioslaverc` 记录 FlClash 的 HTTP/mixed
监听地址，供 Magpie 的 Linux 系统代理探测读取。新建文件时可用下例；已有文件则
只编辑 `[Proxy Settings]` 段，端口按本机设置填写。

```ini
[Proxy Settings]
ProxyType=1
httpProxy=http://127.0.0.1 7890
httpsProxy=http://127.0.0.1 7890
NoProxyFor=localhost,127.0.0.1,::1
```

Magpie 从菜单正常启动即可。启动进程里若显式继承了 `HTTP_PROXY`、
`HTTPS_PROXY` 或 `ALL_PROXY`，这些变量会优先于上述探测。自动模式会跳过
未监听的回环代理并尝试直连；直连仍取决于 WebDAV 服务器是否能从当前网络访问。
原生 Magpie 与宿主 KDE 共用该自动代理配置。
迁移后网关及插件检测已通过；本机日志曾报告 WebDAV 备份口令不匹配，
需在 Magpie 同步设置中核对原备份口令。

真实供应商的密钥、模型元数据和会话都留在本机，不提交仓库。

### 验证边界

2026-11-29 使用 `openai.chatgpt` 26.1120.50957 自带的
`codex-cli 0.171.0-alpha.13.2`，在临时私有目录中测试 Magpie 官方配置命令与原装
app-server 的 `model/list`：44 个模型可见，所选模型与路由组均存在，不使用自定义后端
或注入的模型目录。原有推理等级保持，既有审批、沙箱及项目配置没有变化。
测试只查询配置、模型列表及历史，没有发送付费推理请求。重开后已确认活动插件后端
使用共享主目录，未携带额外路由或模型目录参数；所有供应商的实际续聊仍需分别验收。
共享主目录的三份导入历史也已由 Flatpak 内的原装后端逐份读取验证；读取历史不等于
已经向供应商发起续聊。旧副本与主目录回读的正文、工具及回合内容一致，仅一份历史
原本为空的完成时间由后端补全。临时测试后端均已退出。
WebDAV 自动代理的实际预览通过；测试时同一服务器的代理请求可达、直连超时，
自动选择不代表当前网络已经具备直连能力。

参考：[Magpie 的 Codex 模型配置](https://usemagpie.ai/docs/codex-models)、
[Codex App Server](https://developers.openai.com/codex/app-server)、
[配置优先级与进程参数](https://developers.openai.com/codex/config-advanced)、
[IDE 设置与自定义后端限制](https://developers.openai.com/codex/ide/settings)。
