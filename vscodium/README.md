# VSCodium 多端同步

插件与可迁移设置由 Git 管理；账号令牌、钱包、运行状态、工作区历史、machine ID、
本机 JDK 路径不进入仓库。共用设置在 `../dot_config/private_VSCodium/User/settings.json`，
Windows 设置在 `../windows_setting/AppData/Roaming/VSCodium/User/settings.json`。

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

供 Linux Codium 和编辑器内 Codex 线程执行的固定规则：

- `clice-io.clice` 是唯一的 C/C++／CUDA 语言服务。
- `jeff-hykin.better-cpp-syntax` 只负责 TextMate 语法着色。
- CMake Tools、xmake 与 Makefile Tools 分别负责对应构建系统，Code Runner
  仅提供显式运行入口。
- `aminer.codegeex`、独立 clangd、ccls 与 `twxs.cmake` 不重新启用。

## 执行同步

Linux 默认仅预览：

```sh
gentoo_setting/scripts/sync-vscodium.sh
gentoo_setting/scripts/sync-vscodium.sh --apply
```

Windows 在更新本仓库后，用 PowerShell 执行；不需要运行完整系统 bootstrap：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\vscodium\sync-extensions.ps1 -Apply
```

上述命令仅为该进程允许执行仓库脚本，适用于未签名脚本被 RemoteSigned 拦截的情况，
不会修改系统执行策略。Windows 的 `extensions.autoUpdate` 使用当前编辑器要求的
字符串 `"on"`，而不是旧版布尔值。

同步先处理已排除项，再补回期望功能。卸载一个包可能连带卸载成员，因此脚本会
重新读取有效索引，不用过时列表判断“已经安装”。安装只依照明确清单，禁止包
自动带回其他成员／依赖，最后核验清单完整且排除项未回流。新增组件前仍需检查
硬依赖与运行时，不能靠强制卸载压过依赖错误。默认预览不修改编辑器。

Windows 的 `bootstrap.ps1 -InstallEditorExtensions` 调用同一入口，`-DryRun`
在该扩展步骤只预览。用户已于2026-11-23人工确认 Windows 配置同步完成；以后新机
仍需在 Windows 执行和验收，Linux 不离线改写 Windows 系统盘。共享清单不包含
账号、授权或插件内部状态，不据此声称每个扩展的全部功能均已测试。

Windows 已在 VSCodium 1.143.17232 上执行安装同步并通过清单复核，用户设置的
chezmoi 差异为空；Oracle Java 27.0.1 已安装，`JAVA_HOME` 对应的 Dragonwell
Standard 21 已核验。此项仅确认安装与配置，重载后的 Java 编译、调试、测试及
其他语言 GUI 功能仍需分别验收。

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

Flatpak 的原生 Zsh 终端也使用包内 `/app/bin/host-spawn`，保持 PTY／作业控制与
宿主登录环境；原有 SDK sh 会话不强制关闭。代理由 `codium` 启动器按调用环境同时
传给 Chromium 和 Node；已有实例需完整退出后重开才继承新环境，不关闭 TLS 校验。

保留工作区信任、关闭遥测，不新增自动上传源代码的 AI 插件。模板生成器可能在
用户主动调用时向服务提交项目选项，不自动提交真实项目、身份或私有源码。

## Gentoo Codex：共享配置与可选 Magpie 路由

Magpie 的 Linux 图形版在 musl PC 上正由用户级 Flatpak 迁移到 Portage 原生
源码包 `app-misc/magpie`。使用时保持 Magpie 在运行，网关仅监听
`127.0.0.1:3425`。Magpie 的出站代理在 Settings 中选自动，配置见下文；VSCodium 按
现有 `proxy` → `codium` 流程启动。启动器将回环地址补入
`NO_PROXY`／`no_proxy`，同时保留原有排除项，让编辑器直连本机网关。

### 使用官方配置与原装后端

CLI 与 VSCodium Codex 共用 `~/.codex`，包括配置、登录、会话、插件和 skills。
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
**Agents → Codex** 选择模型。日常从终端启动同一个 VSCodium：

```sh
proxy
codium
```

`codium` 调用 [Linux 启动器](../gentoo_setting/pc/scripts/launch-codium.py)，只处理
Flatpak、共享目录与 shell 代理，不选择模型。不需要专用菜单项。
更改模型接入配置后，先结束当前任务，再执行 **Developer: Reload Window**；
启动环境改变时需要正常退出全部编辑器窗口后重开。正在生成的请求不在中途切换。

### 重建本机配置

以下仅适用于 Gentoo musl PC 的两个 Flatpak，不用于 Windows／WSL。
Magpie 的 **Codex** 行对应 OpenAI 扩展；开放共享 Codex 目录，并撤回旧的隔离
`CODEX_HOME` 覆盖，让官方默认路径生效：

```sh
install -d -m 0700 "$HOME/.codex"
flatpak override --user --filesystem="$HOME/.codex" \
  --filesystem="$HOME/.vscode-oss/extensions:ro" \
  --filesystem="$HOME/.local/bin/codex:ro" \
  --env=PATH="/app/bin:/usr/bin:$HOME/.local/bin:$HOME/.var/app/local.yetone.Magpie/data/git/bin" \
  --unset-env=CODEX_HOME --env=MAGPIE_ADDR=127.0.0.1:3425 \
  local.yetone.Magpie
```

待活动请求结束后正常重启 Magpie，再从 **Agents → Codex** 选择模型。
不另行安装路由器或复制登录文件。需要更新用户级代理启动器时，从 dotfiles 根目录
以桌面用户执行：

```sh
install -d -m 0755 "$HOME/.local/bin"
install -m 0755 gentoo_setting/pc/scripts/launch-codium.py "$HOME/.local/bin/codium"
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

本机 Magpie 是用户级 Flatpak `local.yetone.Magpie`，当前来源为本地 bundle
`magpie1-origin`（没有远程 URL，不在 Flathub），最初版本为 0.1.4984；2026-12-21
改用上游 v0.1.7038 的 `magpie-linux-amd64` 重新打包安装。宿主机是 musl，上游
不提供原生 Flatpak 包，不能直接运行其 glibc 桌面二进制，因此继续以 GNOME 49
运行时提供 GTK／WebKitGTK。

`gentoo-zh` 的 `app-misc/magpie-bin` 是同一上游 GUI 的预编译包（本机 overlay
为 0.1.6649），但下载的 `magpie-linux-amd64` 解释器为 glibc
`/lib64/ld-linux-x86-64.so.2`，并依赖 GTK3／WebKitGTK 4.1。本机是 musl 宿主，
没有该 glibc loader；直接安装还会引入 musl WebKitGTK，却不能让 glibc 主程序加载
这些 musl 库。采用[源码配方](../gentoo_setting/pc/patchsets/magpie-native-0.1.7041/)，
使用原生 WebKitGTK 4.1、GTK3 和 Go 构建 v0.1.7041；标签源码及离线依赖检查
已通过，整包安装与图形验收尚待完成。原生安装后运行 `magpie update auto off`，
通过同步 Portage 仓库、更新源码配方和 `emerge --update app-misc/magpie`
管理更新。切换网关前保持现用 Flatpak 进程，结束活动请求、验证原生网关及已有
Codex 配置后再卸载旧应用和无引用运行时。

本地包在 `/app/share/magpie/magpie` 放官方种子二进制，入口脚本
[`gentoo_setting/pc/scripts/magpie-flatpak-entrypoint.sh`](../gentoo_setting/pc/scripts/magpie-flatpak-entrypoint.sh)
首次启动时复制到 `~/.var/app/local.yetone.Magpie/data/magpie/magpie` 并执行。
Magpie 自带更新因此能替换可写副本，自动更新可在 Flatpak 内工作；种子版本记录在
`/app/share/magpie/seed-version`，以后手动更新本地包时据此刷新副本。包内还带有
`/app/bin/node` 24.24.0，满足新版 context-mode 对 Node.js >= 24.15.0 的要求，
不再需要宿主 shell 或 Flatpak 环境变量中的 Node／Bun 路径。已开启 6 小时间隔的
自动更新（保留 stable 通道）；检查与切换方式：

```sh
flatpak run --command=magpie local.yetone.Magpie update auto
flatpak run --command=magpie local.yetone.Magpie update check --proxy http://127.0.0.1:7890
# 如需每个版本立即跟进，可切换为 every；默认 stable 会延迟数日
flatpak run --command=magpie local.yetone.Magpie update channel every
```

Linux 的 `private_dot_local/bin/executable_codex` 对应 Windows 的
`windows_setting/private_dot_local/bin/executable_codex.cmd`，部署到
`~/.local/bin/codex`。它按修改时间选择
`~/.vscode-oss/extensions/openai.chatgpt-*/bin/linux-x86_64/codex`
（保留 `linux-aarch64` 分支，并回退到 `~/.vscode/extensions`），不固定扩展版本。
Magpie Flatpak 只读挂载该文件及扩展目录后，沙箱内的 `codex --version` 与
`codex plugin --help` 已验证可用。原装扩展、共享 `~/.codex` 与
`chatgpt.cliExecutable` 不设置的约束保持不变。

### context-mode、Bun 与 VSCodium Node

Magpie 的 Codex context-mode 开关首次启用时会调用 Codex 自己的
`codex plugin marketplace add mksglu/context-mode` 与
`codex plugin add context-mode@context-mode`，并通过解析 `~/.codex/config.toml`
中的 `[plugins."context-mode@context-mode"]` 判断启用状态。原生 Magpie 使用
宿主 Git、Node 和 RTK。当前 Flatpak 安装市场时缺少 Git，临时在应用数据内
部署的 musl Git 副本只保留到迁移验收；其随旧应用数据清理。

用户级 CLI 统一使用 Bun 安装和更新。`dot_zshrc`、`dot_bashrc` 在 Bun
全局命令目录存在时将其加入 PATH，重复加载不会新增相同目录。

```sh
bun install -g context-mode
context-mode setup --agents codex
context-mode doctor --agents codex
```

Codex 官方插件市场缓存仍提供 MCP、hooks 和 skills，Magpie 也据此识别
启用状态。全局 CLI 负责安装、修复及诊断，保留 Codex 管理的插件注册和缓存。
2026-12-21 全局 CLI 及 Codex 插件均为 2.2.23；用户完成官方 setup 的信任步骤，
doctor 通过配置解析、插件列表、MCP 握手、hooks 注册和试运行、skills 检查。
实际会话中的 hook-seen 尚待新会话触发。`billion-context` 已卸载。

VSCodium 的 Flatpak 启动包装器会把 `$XDG_DATA_HOME/node/bin` 加入 PATH。
context-mode 的 MCP 与四个 hooks（SessionStart、UserPromptSubmit、PreToolUse、
PostToolUse）直接调用 `node`，因此
[`gentoo_setting/pc/scripts/install-codium-node-wrapper.sh`](../gentoo_setting/pc/scripts/install-codium-node-wrapper.sh)
在该目录放置 `node` 包装器，以 `ELECTRON_RUN_AS_NODE=1` 复用 VSCodium 自带
Electron，不固定 VSCodium 版本、不复制 Node 运行时。本机验证 `node --version`
为 v24.21.0，`node:sqlite` 可用。重新建立沙箱数据时从仓库根执行：

```sh
gentoo_setting/pc/scripts/install-codium-node-wrapper.sh
```

安装前配置备份集中在 `~/.local/state/magpie-context-mode-backup/`。关闭插件
时在 Magpie 中关闭开关，或执行 `codex plugin remove context-mode@context-mode`；
VSCodium 改用原生安装或具备满足要求的沙箱内 Node 后，运行 Node 包装器脚本
的 `--cleanup` 退役。

### Magpie 同步自动选代理

在 Magpie 的代理设置中选 **自动**。本机在
`~/.var/app/local.yetone.Magpie/config/kioslaverc` 记录 FlClash 的 HTTP/mixed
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
该配置只影响 Magpie Flatpak 内的代理发现。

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
