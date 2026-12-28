# Neomacs：已验收源码基线的 musl 兼容修复

源码基线：`aacf29294ab30aed5736e1eabcb3b83122593fce`；Gentoo-Zh 配方基线见
`../../portage/repository-baseline.tsv`。这是验收记录，不是永久提交锁。
日常配置已取消 EGIT_OVERRIDE_COMMIT，live 包可跟随上游；更新前用补丁索引的
检查入口逐份复核，已包含相同修复则跳过，不兼容则停止。后续实际安装版本以 Portage 登记与 `neomacs --version` 为准。

## 补丁内容

- `source/0001-musl-fault-diagnostics-and-libc-types.patch`：修复七处编译错误。
  musl 不提供 glibc 的 `backtrace` / `backtrace_symbols_fd`，因此仅输出提示，保留
  原有默认信号处理及重新抛出流程；不在信号处理器中加入分配内存的回溯。
  同时修正 `TAB3` 的 `tcflag_t` 转换及两项 ioctl 请求号类型。
- `source/0002-reset-stack-probe-across-segments.patch`：在进入、离开栈段时重置
  `last_remaining`，包括展开恢复路径。避免把较大栈段返回调用者时的剩余空间差
  当作消耗量，导致后续申请的栈段不断增大。生产补丁没有诊断用的大小上限。
- `repository/0001-preserve-upstream-sqlite.patch`：保留 SQLite Cargo 特性，使用
  Gentoo 系统 SQLite，配方显式提供对应 USE 和依赖。
- `repository/0002-install-pinned-source-assets.patch`：安装固定源码实际提供的
  hicolor 图标、README 和 COPYING，修复配方引用不存在的图标与文档造成的安装失败。

## 验证状态

实际 musl 下以 UID250、真实 stacker 运行原版与修复版小型对照：原版申请从
32MiB 增长到约 160MiB、670MiB，由测试夹具在分配前的 256MiB 上限终止；
修复版完成 64 次调用及一次故意触发的展开恢复，保持 32MiB。

保留已准备源码和编译缓存进行增量重建，正常 Portage 沙箱和 UID250 下，Rust
release、Unicode 数据、127 个预载及 1,516 个 Lisp 文件的完整引导、安装通过。
`keepwork` 仅供本次重用缓存，未写入持久配置；临时编译钩子已撤除。
这不是空缓存、全新解包重建的证明，后续新机仍需复验。

安装版本 0.0.20，目标 `x86_64-unknown-linux-musl`，未安装 GCC 或 glibc。
普通用户 SQLite 内存库中文增删查、私有 X11 GUI 中文绘制通过；实际 Fcitx5/Rime
输入 `nihao<space>` 并保存得到“你好”。实验根已通过 `eselect editor set neomacs`
选为默认编辑器；原 glibc 系统编辑器未更改。2026-11-19 新 musl 宿主已再次核验
全局 `EDITOR=neomacs`、原生 UTF-8 批处理及真实 X11 窗口。当前编辑器配置统一为
完整 [Doom Emacs](https://github.com/doomemacs/core)，唯一私有配置源为
`../../../../dot_config/doom/`，Windows 与 Gentoo 共用模块及自有偏好。
部署入口为 `../../../scripts/deploy-doom.sh`，不再维护另一份 PC 最小 init。

2026-11-22 验收：Doom core `eab52d2fe5e58303696e129717553ec5bf031bb0`，
其记录的 modules 子仓库 `f054be8fcdd2a0446eb8259d76dd4f6f76acc0b7`。
这些是测试基线，不是日常版本锁。普通用户完整 sync、正式目录 GUI 与 TTY 的
Doom 开始页／主题、SPC 文件与缓冲区命令、Evil 编辑、Corfu／Vertico／Magit／Org
加载通过；root 的独立配置、框架、插件和 TTY 同样通过，不执行普通用户可写的代码。
doctor 识别33个模块与106个包；已补齐 Discount、静态 ShellCheck，仅留可选
Symbola 提示。没有关闭检查、安装 GCC 或运行原生编译来消除提示。

使用干净包状态，旧 Doom 的构建缓存不复用。少量旧配置保存在本机私有状态目录；
未复制身份、笔记或历史进仓库。此前 Spacemacs 也通过基本验证，但已按用户最终
选择退役其发行版与可再生缓存。Neomacs 上游仍为 WIP，本次不能代表全部 Doom
语言模块、原生插件、emacsclient、所有输入法或未来更新的完整兼容。

## 应用与移除

确认上述基线后，先在 Gentoo-Zh 仓库根按编号应用 `repository/` 两个补丁，使用
`patch --fuzz=0 -p1`；再将 `source/` 两个补丁放入目标根
`/etc/portage/patches/app-editors/neomacs-9999/`。配方 `src_prepare` 调用 `default`，
由 Portage 应用源码补丁。chroot 与已启动系统使用相同位置，无需复制本地 overlay。
失败构建需要重新准备源码，不能只继续旧 compile 而漏补丁。

源码与配方补丁均已核对精确应用／撤回。上游更新后逐项确认是否已覆盖，再在
全新源码重建与运行验收后移除对应补丁；不要重复应用或随意漂移 live 提交。


2026-11-19 仓库复查：上游配方已将 DOCS 改为现有 README，并使用
`crates/neomacs-display-runtime/assets/window-icon.svg`。因此当前新基线上不再重放
历史 `repository/0002`；旧文件保留作原源码基线的重现记录。统一恢复入口在发现上述
精确上游布局时跳过它，否则仍做严格补丁预检。SQLite0001 仍适用；这不是新 live
源码重新编译的证明，后续升级须再验源码补丁及插件兼容性。

2026-11-21 真机提供系统级兼容入口 `/usr/local/bin/emacs -> /usr/bin/neomacs`，
不覆盖 Portage 的 `/usr/bin` 文件；普通用户 `emacs --batch -Q --eval` 中文输出通过。
在已安装 Neomacs 且两个位置均无其他 emacs 的新机／chroot 中，可使用
`ln -s /usr/bin/neomacs /usr/local/bin/emacs`。已有不同入口时先审查，不强制覆盖。
这只复用命令名，不代表 GNU Emacs 全部 Lisp API、Doom 插件或 emacsclient 兼容；
没有创建 emacsclient 替代。以后安装 GNU Emacs 时，须先移除这条本地链接，避免 PATH
优先级使 GNU 入口被遮蔽。默认 EDITOR 仍为 Neomacs。

2026-12-08 双账户配置同步：现用 Neomacs 0.0.21（运行时报告源码
`8471a2c0d179920675da4b43e04b80c1aca6fe47`）保留，本轮未重编 live 包。
普通用户和 root 各自通过官方 Doom upgrade／sync 更新，core 为
`8f3d0d4b99f0002595f0e99dea68933834c62660`；这是验收记录，不是版本锁。
两账户部署同一套仓库配置，跟随 Windows 端恢复主题默认不透明背景，框架、插件
和环境快照仍各自独立。两账户 doctor 通过，保留可选 Symbola 提示；普通用户
独立 TTY 的 Evil／Corfu／Vertico／Magit／Org 加载及新 `+dashboard/open` 欢迎页
模式、非空内容检查通过。未把 root 的 doctor 结果宣称为完整交互或 GUI 验收。

2026-12-29 同步复核：Gentoo-Zh 的 `neomacs-9999.ebuild` 已自行在
`src_configure` 中无条件启用 `sqlite`，依赖系统 `dev-db/sqlite`，并在
`src_prepare` 精确移除 `rusqlite` 的 `"bundled"`；同时已改用新运行时图标和
文档布局。统一恢复入口据此跳过历史 `repository/0001` 与 `0002`，其余新配方
变化仍需在重建 live 包和真实运行验收后再决定是否退役本补丁组。
