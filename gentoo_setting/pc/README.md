# Gentoo PC：musl／LLVM／OpenRC

这是本仓库默认 PC 配置，已从官方 musl LLVM stage3 安装并真机启动。
“默认”指本仓库的维护选择，不代表 Gentoo 的实验 profile 已转为官方稳定。
WSL 保持独立配置；旧 glibc PC 配置不再并行维护，可从 Git 历史或本地标签
`archive/glibc-pc-before-musl-promotion` 找回。

从 LiveCD 到首次启动见 [Gentoo musl 安装指南](https://kagaranakaki.top/posts/gentoo-musl/gentoo-musl/)。
兼容运行库、迁移与排错见 [Gentoo musl 迁移复盘](https://kagaranakaki.top/posts/gentoo-musl-llvm-pc-migration/gentoo-musl-llvm-pc-migration/)。
本目录只维护可复现配置、脚本、补丁和当前验收边界，不保留逐轮缓存报告。

## 配置入口

| 目录／文件 | 用途 |
| --- | --- |
| `portage/` | profile 说明、国内优先镜像、make.conf、包级规则、仓库基线与私有应用集合 |
| `patchsets/README.md` | 补丁顺序、基线、预检入口；各补丁组只说明适用范围与移除条件 |
| `scripts/` | locale、Flatpak、工具链、桌面、用户资料、编辑器及仓库补丁恢复入口 |
| `kernel/`、`dracut.conf.d/`、`modprobe.d/` | 内核、initramfs、签名与 NVIDIA 策略 |
| `desktop/`、`services/` | 字体及服务模板；不包含真实数据库或身份凭据 |
| `world_packages.txt` | 当前原生直接选择清单；先预演，不能跨 ABI 直接照装 |
| `world-migration.tsv` | 原 glibc world 的逐项迁移去向，属于历史审计证据 |

## 新机安装与 chroot

基础 profile 为 `default/linux/amd64/23.0/musl/llvm`。先按博客完成分区、挂载、
官方 stage3 验签、解压、网络和 chroot，再审核本目录配置，不能整棵覆盖 `/etc`。
不把 glibc JDK／应用库加入宿主搜索路径。所有 JVM 均使用 **Dragonwell Standard 21**，
需要 glibc 的应用使用独立私有运行库或 Flatpak；不回退到捆绑的 JDK 25。

从 LiveCD 将配置仓库放进目标根的 `/root/dotfiles`。进入 chroot、初始化主树后，
先用 stage3 的构建设置引导 Git。2026-12-25 的干净 musl LLVM stage3 预演中，
Git 默认的 `rust` USE 会提前引入 Rust-bin 和 GCC。首次安装可使用独立临时规则：

```sh
install -d /etc/portage/package.use
printf '%s\n' 'dev-vcs/git -rust' > /etc/portage/package.use/newroot-bootstrap
emerge --pretend --verbose --autounmask=n \
  dev-vcs/git app-eselect/eselect-repository app-portage/portage-utils
emerge --ask --oneshot --autounmask=n \
  dev-vcs/git app-eselect/eselect-repository app-portage/portage-utils
```

确认初次引导的依赖图未引入 GCC、Rust-bin 或 systemd 后再安装。在仓库根执行
以下命令。带 `--apply` 才会写入，写入前会备份目标 `/etc/portage`。

```sh
python3 gentoo_setting/scripts/deploy-portage.py musl repos
python3 gentoo_setting/scripts/deploy-portage.py musl repos --apply
LC_ALL=C.UTF-8 emerge --sync
cd gentoo_setting/pc
python3 scripts/restore-repository-patches.py
python3 scripts/restore-repository-patches.py --apply
```

仓库配方补丁预检通过后，先在 stage3 原配置下装好 curl 与当前 Clang 槽的 LTO 插件依赖。
按当前 Clang 主版本选择匹配槽位，避免首次安装提前切换整套 LLVM；mold 已退役（仅保留
显式恢复与离线回退包），Wild 不是引导前提：

```sh
printf '%s\n' 'llvm-core/llvm binutils-plugin' >> /etc/portage/package.use/newroot-bootstrap
clang_major=$(clang -dumpversion | cut -d. -f1)
emerge --pretend --verbose --autounmask=n \
  net-misc/curl "=llvm-core/llvmgold-${clang_major}"
emerge --ask --oneshot --autounmask=n \
  net-misc/curl "=llvm-core/llvmgold-${clang_major}"
```

按硬件检查 `portage/make.conf`、签名路径和包级规则，再执行：

```sh
# 仍在 gentoo_setting/pc 内
python3 ../scripts/deploy-portage.py musl config
python3 ../scripts/deploy-portage.py musl config --apply
rm -f /etc/portage/package.use/newroot-bootstrap
```

`repos` 只登记 overlay，保留目标主树的同步方式。 `config` 部署构建配置与已登记的
Portage 用户补丁；保持补丁的包级或版本边界。配方补丁和源码补丁分别处理。
PC 的 `config` 预览和应用均验证实际链接器。默认 `--linker-policy auto` 先完整验证
Wild：`wild`／`ld.wild` 入口、每个已安装 Clang 槽的实际 LTO 插件路径与槽位匹配、
多编译单元 ThinLTO 探针（Wild 还验证默认 fork 与 `--no-fork`）及产物 `.comment`
中的实际链接器标识。Wild 不可用时验证 LLD 自身槽位驱动与原生 ThinLTO，再选择
LLD；auto 不会回退到 mold。
`--linker-policy wild` 或 `lld` 只接受所选链接器，失败立即停止；`mold` 仅作为显式恢复
选项保留，不再作为 PC 或 WSL 默认。WSL 复用同一套 `auto`／`wild`／`lld` 策略和
Wild 补丁组；选中的链接器统一渲染 `DEFAULT_LINKER`、`LD`、`LDFLAGS`，以及
Clang 22/23（和升级后新安装的槽位）的 `gentoo-linker.cfg`；发现本地配置修改或
槽位不一致时停止。新机可先使用 stage3 自带 LLD 完成引导，之后再安装 Wild
并重新预览；PC 活动系统已于 2027-01-02 切换为 Wild 默认并退役 mold，完整 world
尚未逐包重建验收。独立工具链可通过
`scripts/configure-linker.sh --policy auto|wild|lld --dry-run` 预览，
`--apply` 写入并通过回读/配置探针验证；备份保存在 `/var/backups/linker-setup`，
并可用 `--restore` 回退。
Locale、可选 xmake 入口、Flatpak、签名与最后的软件预演按博客对应小节执行。

2026-12-25 已验证官方 `stage3-amd64-musl-llvm-openrc-20261115T170104Z` 的
归档及 DIGESTS 签名、SHA512 和 BLAKE2B，在隔离 chroot 内使用五仓的只读
核验基线完成 39 项实际引导安装（含 Git 2.56.1、LLVM／LLVMgold 22、mold 2.42.1）
及 PC 配置部署，CHOST、ELIBC、LD 分别为 `x86_64-pc-linux-musl`、`musl`、`ld.mold`
（当时基线；2027-01-02 已切换 Wild 并退役 mold）。

干净根的初次预演确认 GLib／HarfBuzz／Pillow 依赖环；安装基础软件前可临时使用
`dev-python/pillow -truetype`，安装后移除此规则并恢复完整 Pillow。完整清单应使用
`--update --deep --newuse`，以允许 LLVMgold 从引导槽 22 升级至 23。当前仓库已
删除 KPlotting 6.31.0 配方，6.32.0 需要受门控的 ECM；新机若选择 KTorrent，
可暂以 `net-p2p/ktorrent -stats` 关闭可选统计插件，待协调版本可用后恢复。
已有 KPlotting 6.31.0 的工作机继续使用原功能。

以上临时 USE 规则只在新机 VDB、配置的用户级隔离副本中复验。
基础 world、SonicDE/XLibre 桌面和完整 PC manifest 的补充预演均返回 0，
目标根分别计划 365、891、1241 项；替代根解析还分别列出 5、11、14 项宿主
构建依赖。目标没有原生 GCC／systemd，选择 LLVMgold 23、libgcc 23.1.6；
完整清单继续选择 Dragonwell 21、Telegram 7.4.7。更新的 libgcc／libunwind
和 Telegram／Abseil 仍按原门控保留。除上述 39 项引导外，尚未实际合并
完整软件清单或完成新机真实启动、硬件与桌面交互验收。

Flatpak 主包以 `scripts/flatpak-apps.txt` 为唯一清单；不要把 Flatpak runtime
误当作原生 Portage 依赖，两者管理范围不同。Flatpak 下载和系统配置可以在 chroot
准备，桌面登录、密钥环、音视频与硬件功能必须在真实会话中验收。
清单中的 WPS、QQ、微信、腾讯会议与 LocalSend 都是 glibc 预编译应用；
RSCode 使用独立的用户级 Flatpak，不由系统主包清单安装。主仓
`app-editors/vscodium` 同样是预编译 glibc 包并由 musl profile 掩码，
`net-misc/localsend-bin` 也声明 glibc 依赖；因此不能在当前 musl 宿主直接无兼容层
替换。只有像 FlClash 一样建立独立的私有 glibc 运行时并完成真实使用验收，才考虑
原生化，在此之前保留这些 Flatpak 及其必要运行时。VSCodium 已退役并从系统
Flatpak 启动清单移除，旧配置与重装说明保留在 `vscodium/README.md` 和 Git 历史。
Secure Boot 材料在目标机器本地生成，见 `kernel/secureboot/README.md`，不提交私钥。

## 工具链与维护

- Clang／libc++ 与全局 ThinLTO 保持；不默认全局 `~amd64` 或编译缓存。
  用户态链接器统一由 `deploy-portage.py`／`configure-linker.sh` 管理：正式策略为
  `auto`（优先已验证的 Wild，失败回退 LLD）、`wild` 与 `lld`，mold 已从 PC 退役，
  仅作为显式恢复选项保留；WSL 配置也统一为该策略，尚未在 WSL 实机验收。内核、Wild 自身引导与 LLDB 继续使用不带用户态
  LTO 的 `linker-lld`，GNU-EFI／rEFInd 保留 BFD；普通用户态包确认 Wild 不兼容时，
  在 `package.env/desktop` 显式登记 `<包原子> linker-lld-thin` 并清理构建目录后重建，
  不创建全局链接失败自动回退包装器。2027-01-02 Phase 4–7 已把活动系统切换为
  Wild 默认并卸载 mold；完整 world、Qt、Firefox、Thunderbird 尚未逐包重建验收，
  长期稳定性待后续维护周期观察。
- 2027-01-02 Phase 4–7 切换与退役：先保留 `/root/wild-phase4-before-20270102-124755`
  基线备份及 mold／Wild 离线 binpkg（mold `2.42.1-1` SHA256
  `5000684e054dbc319fe2ebde177a9fc1b744b45780ebb0b0571c4a11016d0920`；
  Wild `0.11.0-3` SHA256
  `c4b75fa55c9116da81acf2e361619bf2b9ba4b6f4246e03582a2bf7d81f4295d`）。
  `deploy-portage.py musl config --linker-policy auto --apply` 实际选择
  `auto -> wild`，活动 `DEFAULT_LINKER=wild`、`LD=ld.wild`，Clang 22／23 槽位均为
  `-fuse-ld=wild`；切换前配置备份为 `/root/portage-before-0u4ahiib/portage`。
  Clang 22／23 C／C++ ThinLTO、Cargo ThinLTO、Make／CMake／Ninja／Meson／Xmake
  原生与 `trybuild=make` 转接、共享库 RELR／BIND_NOW 及 96 TU 默认 fork ThinLTO
  链接均运行通过，产物确认为 musl、非执行栈、RELRO、BIND_NOW 与 Wild 链接器标识；
  正常 Portage 沙箱 `--buildpkgonly --usepkg=n --nodeps --select net-misc/curl`
  构建 curl 8.23.0-r1 成功且未覆盖系统安装。随后从 world 移除并限定卸载
  `sys-devel/mold-2.42.1`，还原 Gentoo 仓库 mold 配方补丁，归档
  `mold-musl-stack` 补丁组；mold 卸载后 Wild 与 LLD 的 C／C++／Cargo／Xmake
  构建运行回归通过。Rust 链接时 Wild 0.11.0 提示 `-z text is not yet supported`
  警告但构建运行正常，未关闭 ThinLTO 或安全参数，后续跟踪上游支持。
- 2027-01-02 Phase 8 跨环境统一：WSL 与共享开发清单改用 Wild 目标策略，`auto` 先验证
  Wild、失败后仅验证并回退 LLD；`wild`／`lld` 不再静默回退。WSL 的 `make.conf`、
  Clang 22／23 配置、world 与 `linker-lld-thin` 包级回退由同一策略部署器管理，
  `python3 gentoo_setting/scripts/configure-linker.py --profile wsl ...` 复用同一
  预览／应用／恢复入口，
  `restore-repository-patches.py --shared` 仅恢复共享 Wild 0.11.0 配方与 Manifest，
  不应用 PC 专用补丁；配方内 8MiB 栈修复仍由 `use elibc_musl` 限制，不作用于 WSL
  glibc。仓库活动配置中已无 mold 默认引用，历史记录与离线回退包保留。
  本轮未安装或启动 Gentoo WSL，仅完成静态配置、隔离临时根探针与完整回退验证，
  WSL 运行时仍待实机验收。
- `-z text` 兼容性（2027-01-02）：Clang 直接链接与 Cargo ThinLTO 探针均观察到 Wild
  0.11.0 输出 `wild: -z text is not yet supported` 警告；两台探针均运行成功，
  `readelf -d` 仅见 `BIND_NOW` 与 `FLAGS_1 NOW PIE`，没有 `TEXTREL`，程序头保留
  `GNU_RELRO` 与非执行 `GNU_STACK`，`.comment` 确认为 Wild。该检查只说明探针未产生
  文本重定位，不等于 `-z text` 的强制语义已经生效；若某包明确依赖该强制语义，使用
  显式 `linker-lld-thin` 包级回退并清理构建目录，不删除安全参数、屏蔽警告或关闭
  ThinLTO。完整负向测试及大型软件验收留待考后。
- 2027-01-02 Phase 8–10 验收与安全清理：`verify.sh pc` 与 `verify.sh wsl` 各通过
  54 项回归，`restore-repository-patches.py` 与 `--shared` 只读预检均通过；共享入口
  在补丁已全部包含时直接跳过，不再调用无补丁参数的应用脚本。WSL 仅做静态配置与
  临时根策略／回退／恢复探针，未安装或启动 WSL 实机。清理删除过期升级日志目录
  `/var/log/sonicde-upgrade/20261229-020328-9728` 及可再生成的用户缓存
  （`gitstatus`、`flatpak`、`thunderbird`、`mesa_shader_cache` 等）；`eclean-dist`
  与 `eclean-pkg` 预演均显示已清洁，系统与用户 Flatpak `--unused` 无候选。保留当前
  Btrfs 恢复快照、近期 root 备份、mold／Wild 离线 binpkg、内核／EFI／Secure Boot
  材料与必需离线恢复材料。`emerge --pretend --depclean` 仅列出不在 world 且当前
  无必要反向依赖的 `dev-cpp/tbb` 与 `dev-libs/blake3`，未获明确卸载授权前保留。
- 2027-01-02 Phase 3 链接器策略隔离验收：`verify.sh pc` 49 项回归通过；临时根完成
  Wild 预览／应用／幂等重跑／备份恢复，活动 `/etc` 基线哈希未变；Clang 22 与 23
  的 Wild／LLD／mold 渲染配置均实际编译运行，Xmake 原生项目与 `trybuild=make`
  转接、Cargo ThinLTO 动态 musl 项目均分别用 Wild 与 LLD 构建运行并通过 `.comment`
  核对实际链接器；缺少 Wild 的 auto 场景实际选择并完整探测 LLD。
- 2026-12-25 隔离测试 mimalloc 3.4.5 和 mold 2.42.1 的可选系统分配器：
  以通用 `-march=x86-64`、Clang/musl 和 `MI_OPT_ARCH=OFF` 构建，
  mimalloc 六项测试及 mold 八项共享库、TLS、归档等测试通过；普通 mold、
  mimalloc mold、LLD 的 C/C++ ThinLTO 程序均可运行。相同 697 个对象的三轮
  链接对照未形成可推广的性能结论。现阶段保留默认分配器，仅在明确验收后按包
  启用 `sys-devel/mold mimalloc`；不设置全局 `LD_PRELOAD`。
  实测原生 x86-64 通用指令集构建通过，其他 CPU 架构仍需对应实机验证。
- LLVM／Clang／LLD／LLDB 23.1.6 已作为宿主默认工具链安装，并用 libc++、ThinLTO
  和 mold 完成编译运行检查；LLVM 22 保留兼容槽。Mesa CLC、Eigen、Firefox 与
  uutils 继续显式使用 22；`mesa_clc` 当前只支持 LLVM 18–22，其共享
  `libclc` slot 因此继续留在 22，并把 `libclc-23` 以上版本暂缓到上游扩大范围。
- LLDB 已替换 GDB；原生 musl C++ 的断点、变量、表达式、继续至退出0与 Python
  绑定最小检查通过。其配方过滤 LTO，现有 LLVM 静态库含 ThinLTO，因此使用
  `llvm-core/lldb linker-lld`；上游配方／库构建方式改变时重新验证该例外。
- uutils-coreutils、uutils-findutils、Toybox、Dash 已并行安装并通过最小运行检查。
  uutils 使用 `uu-`／`uutils-` 前缀，Toybox 使用自己的入口；没有覆盖系统核心命令
  或替换 `/bin/sh`。另在无系统 PATH 回退的隔离目录，用 Dash 和 uutils 验证了排序、复制、移动、
  stat、日期、哈希、路径解析及 find/xargs 的空字符传递；仍不等于完整 GNU 行为兼容。
- LLVM 的归档和二进制工具已在登录环境生效；`AS="clang -c"` 不改为处理 LLVM IR
  的 `llvm-as`。Bash、GNU make／autotools、binutils 及私有 SDK 的 GNU ABI 依赖
  仍分别保留；无原生 GCC／glibc 不等于整机零 GNU。
- 日常自有 C/C++ 项目优先使用 xmake；Portage 保留各包上游构建系统，
  可用 `scripts/configure-portage-xmake.py --apply` 部署兼容优先入口；
  不设置 `MAKE=xmake`、不覆盖系统 make/gmake，bootstrap 与核心链保留例外。2026-11-24 定向 depclean 预演中，
  GNU Make、BSD make、CMake、Meson、Ninja 均仍被需要，没有卸载项。
  xmake 的 LLVM 项目模板与 Makefile 转接修复见 [xmake 补丁组](patchsets/xmake-trybuild/)。
  本机兼容策略已启用；QtSerialPort 的真实 Portage 暂存 A/B 与两项上游测试、
  tree 的 Make 暂存构建及运行通过。不等同于整个 world 验收，也未证明提速／省空间。
  XanMod 提供 `configure-portage-xmake.py --kernel --apply` 实验入口；
  安装及升级前先验证工具可用性，工具缺失时在构建前回退原构建器。
  2026-12-22 已在独立目录通过该入口完成 `7.3.10-musl-x64v3` 的完整
  `bzImage`／`vmlinux` 和 6,586 个模块编译；经同一入口隔离执行
  `modules_install` 后，6,586 个候选的 vermagic、模块签名尾标和 depmod
  全部通过。一次性实验包装器把状态写为 `failed` 且错误为空，因此不把它
  记作干净的包装全绿；产物和隔离安装已独立核验，未启用当前系统的内核
  转发选择器，也未做 Secure Boot 签名或真实启动。首次新机安装仍按
  stage3 的原生 Kbuild 配方引导。
- 日常 emerge 优先复用本机 binpkg，并检查 USE／依赖变化；不默认启用 ccache。
  新补丁及工具链／编译参数变更后的重建显式使用 `--usepkg=n`，不能假定旧包
  自动感知源码补丁或编译参数。普通更新先预演 `--update --deep --newuse @world`，
  不把 `emerge -e` 作为日常维护命令。
- `package.*` 按包原子升序，忽略前导版本运算符；同一选择器与注释保持顺序。
  make.conf 保持依赖分组与国内镜像优先顺序，不按字母全局重排。
- 规则优先按包／slot／受影响版本范围；补丁严格预检，已有相同上游修复时跳过，
  不兼容时停止。同步后先运行补丁恢复脚本预检，不新增另一套 overlay。
- Dragonwell Standard 21 是统一宿主 JVM。当前的 musl 与私有 glibc 运行时配方
  由本仓库补丁部署到 `gentoo-zh`，不是该仓库上游原生提供；
  同步后须由统一恢复入口补回。更高 Standard LTS 可择机整体评估，但不为追新
  手工解包替换现用 JDK 或新增一套 overlay；切换时同时调整 JVM mask、Maven／IDE 和
  Flatpak glibc 运行时边界。Maven 3.10 起要求 JDK 27，因此目前暂缓
  `dev-java/maven-bin-3.10` 以上版本，继续使用仍在维护的 Maven 3.9 slot。

## 权限管理（PC）

2026-12-22 已通过 Portage 将 sudo-rs 0.2.16 切换为标准 `sudo`、`visudo`、
`sudoedit`。在 sudo-rs 与独立 `su` 验收后，PC 已移除 OpenDoas、
`/etc/doas.conf` 及相关 PAM 配置，当前仅以 sudo-rs 作为日常提权入口；
util-linux `su` 与 Polkit 保留用于恢复和桌面认证。精确候选版本的局部测试
关键字及 USE 位于 `portage/package.accept_keywords/desktop` 和
`portage/package.use/desktop`。WSL 配置也已统一改用 `app-admin/sudo-rs`，
但尚未在 WSL 实机验收。

新机先建立并实际验证独立 `su` 管理员入口，再安装 sudo-rs。保留配方提供的
`/etc/sudoers-rs` 与 PAM 默认入口，经管理员审阅后用 `visudo` 添加本地策略：

```sudoers
Defaults timestamp_timeout=5
Defaults timestamp_type=ppid
Defaults use_pty
%wheel ALL=(root) ALL
```

`secure_path` 亦应由 root 根据实际系统安全目录及已安装 LLVM 槽生成。
使用 `/etc/sudoers.d/20-local-policy`（root:root、0440），验证完整主文件和
所有包含项，确认 wheel 成员及既有授权相符。通过 `visudo -c -f /etc/sudoers-rs`
检查后再测试 PAM、`sudo -v`、同父进程 `sudo -n`、跨进程拒绝和 `sudo -K`。
不将电源、eix-sync 或任意维护命令迁入免密规则；eix 的 locale 由
`/etc/eix-sync.conf` 的原有 `!! export LC_ALL=C.UTF-8` 钩子处理。

普通 Codex 与桌面进程以用户身份运行。长时间维护可一次本机认证启动已审查的
完整任务，五分钟缓存到期不结束已启动任务；新权限调用需重新认证。
root Doom 从受信且 root 所有的仓库副本运行 `sh gentoo_setting/scripts/deploy-doom.sh --root`。

2026-12-22 联合重启后，实际运行 XanMod `7.3.10-musl-x64v3`，Secure Boot 与
模块签名强制均生效。原生 SonicDE 会话的 securebits 恢复为 0；标准 `sudo`
的 PAM 认证、同父进程非交互 root 命令、`sudoedit`、指定 root 组、拒绝
未授权 RunAs 用户及清除认证缓存再次通过。完整 sudoers 检查通过，sudo-rs
及 Sonic Login Manager 的安装文件检查分别为 26/26 和 207/207。
此前同父进程缓存、跨父进程／TTY 隔离与 310 秒已认证任务均已实测；
移除前，重启后的独立终端也曾分别通过 doas 和 util-linux su 的实际 root 会话认证，
Polkit 本机授权正常。2026-12-22 又以 root 所有的固定测试入口从标准 sudo
一次认证启动实际 Portage 任务，约 325 秒后完成 `app-text/tree-2.2.1`
源码重装，跨越了五分钟认证缓存；任务结束后的新 `sudo -n` 调用被拒绝。
任务内的预演失败、超时子进程、重复锁和空间阈值均按预定条件停止，未放宽
sandbox 或写入全局免密规则。随后按单独批准移除 `app-admin/doas` 与
`/etc/doas.conf`，确认 `/usr/bin/doas`、`/etc/pam.d/doas` 和 world 条目
均已消失，`visudo -c -f /etc/sudoers-rs` 通过，util-linux `su`、Polkit 与
私有回退包保留；原公开模板从当前树移出并保留在 Git 历史。真实损坏源码／
半安装状态的恢复和长期稳定观察仍待后续。

新内核的 NVIDIA 模块、Wi-Fi、蓝牙控制器和 PipeWire 设备正常枚举。私有
CUDA 运行环境中的 cuBLAS、cuFFT、cuSOLVER、cuDNN、cuSPARSE、cuRAND、NVML
及设备结果回读通过。蓝牙鼠标交互、实际声音输出与休眠唤醒仍需日常使用确认。
重启后的 ESP 与模块树只有 7.3.10，不能把已失效的 7.3.8 菜单作为可用回退；
已备份启动配置并移除失效菜单，当前内核和 initramfs 摘要不变。
保留现有 root／HOME 两份快照及独立恢复资料。

## SonicDE 替代与常规更新

桌面核心和主要 Frameworks 已由 SonicDE 提供。保留的 `kde-apps/dolphin`、
`kde-apps/konsole`、`kde-plasma/kwin` 等多数名称是 SonicDE overlay 的无文件
兼容包，依赖实际的 SonicDE 实现；不能按 `kde-*` 前缀批量卸载或全局屏蔽，
否则会破坏仍使用旧依赖名称的应用。判断时同时核对 VDB 的 `repository`、
`CONTENTS` 和依赖，不能仅看包名或应用窗口标题。

2026-11-30 源码核验仍需保留 Ark、Filelight、Gwenview、KWalletManager、Yakuake、
Discover 及少量库／环境数据；当前 overlay 没有对应的完整原生替代。
KWayland 是 Yakuake 的依赖，不代表正在使用 KDE Wayland 会话。
新增的 `sonicde-*-meta` 是应用集合，不能据此认为其所有依赖均已由 SonicDE
重写；不为替换名称安装整套无关程序。Discover 等既有版本门槛继续保留，
firewalld／官方 GUI 的 OpenRC 路线不变。

同步前保全本地仓库差异、未跟踪配方和 `/etc/portage`；Portage 的 Git 同步会
清理这些差异。同步后先运行统一补丁恢复的只读预检，全部通过才 `--apply`，
再预演 world。Manifest 按完整 DIST 记录合并，保留上游新增版本，哈希冲突即停止；
源码和配方不放宽上下文检查。上游已含新 ESR 时不导入旧 Firefox 配方，
musl 宿主构建脚本修复仍独立预检。FlClash 私有运行时和 NVIDIA 配套链
按各自验收门槛处理，不把普通软件更新扩大为未经验证的 ABI 替换。
升级完成再查保留库、配置保护文件和实际入口；长构建保持单个 Portage 写入者
及20GiB根分区余量。当前运行的桌面进程不强制关闭，重新登录验收另行记录。

常规入口 `../scripts/upgrade-sonicde.sh` 默认只执行 `desktop`，不再默认更新图形栈。
只同步和恢复仓库时使用 `sync`，该模式完成快照、备份、补丁恢复、新闻及配置保护
检查后退出，便于单独审核后续安装计划。
它在同步前分别保存 root／home 只读快照、`/etc/portage`、五个仓库的 HEAD、二进制
差异和未跟踪文件，并在无仓库嵌套子卷的根快照之外独立保全仓库差异。日常同步不会
把配置仓库中的 `/etc/portage` 整树复制到活动配置；策略变更仍走
`deploy-portage.py` 的显式审核流程。脚本在每个阶段及下载后检查 20GiB 底线，同步后
严格预检并恢复仓库配方补丁，活动的 `/etc/portage/patches` 保持现有部署；它只列出
新闻而不读取或接受，也不自动更新 Portage 本体。
它始终排除内核、引导、XLibre、NVIDIA、CUDA、musl／glibc、GCC／binutils、Rust、LLVM、
LLDB、PostgreSQL 与 Dragonwell；verbose 计划会逐项核对 `ebuild`／`binary` 记录，出现空计划、
未解析错误、卸载或越过这些范围的目标立即停止。

2026-11-30 本机按已审核清单从源码完成48项普通升级，包含 Firefox ESR 153.8.0、QtBase 6.11.3-r2、Mesa 26.2.7、GLib 2.88.4-r1 和 NetworkManager 1.58.1-r3、Telegram 7.4.7；Telegram 缺失 UAPI 头文件的修复见对应补丁组。旧版先以不含配置的 binpkg 保全。安装版本逐项核对、保留库预演、受限 world 零待安装预演、VDB、Clang 22／libc++／ThinLTO／mold、Qt 离屏窗口、Python 模块和 Firefox 独立配置的无头渲染通过。Konsole／Dolphin 版本入口、既有 FlClash 私有运行库及 Dragonwell Standard 21 入口复查通过；这些检查不代替更新后重新登录及音视频／GPU／网络的人工验收。内核、引导、NVIDIA、PostgreSQL、LLVM／musl／Rust 版本未在本轮替换，不自动移除 KDE 兼容包。仅回收过期 distfiles，保留本轮必要回退包。

2026-12-02 按四项精确白名单从源码完成 `sonic-login-manager-6.8.2-r1`、
`cups-meta-2-r1`、`uutils-coreutils-0.13.0`（固定 LLVM 22）和
`krita-6.0.5.1` 的升级；旧版本均以不含配置的 GPKG 保全。四项 VDB 版本、
`@preserved-rebuild` 零待重建、受限 world 零待安装、配置保护文件、当前启动的
Sonic 登录管理器与 CUPS 服务、Krita／uutils 版本入口，以及 Clang 22＋libc++
ThinLTO 使用 mold 的编译运行均已核验。该白名单只补入已确认的登录器、打印、
uutils 和 Krita 更新，未把任何仍有真实 KDE 实现的保留应用宣称为 SonicDE
替代；图形登录、Krita 窗口、声音、USB、CUPS 和锁屏仍需重新登录后人工验收。
本轮只回收未安装的 LLVM 23 临时下载／GPKG，保留 LLVM 22 源码、日志、快照和
必要回退包。

同日接续批次将宿主默认 LLVM／Clang／LLD／LLDB 更新到 23.1.6，并完成 11 项
构建工具更新：`cargo-c`、两套 `spirv-llvm-translator` slot、`uv-build`、
`dnspython`、`hatchling`、`maturin`、`pydantic`、`securesystemslib`、
`pyqt-builder` 和 Sphinx。最终完整 world 预演为零项，`@preserved-rebuild`
为空；Clang 23 与保留的 Clang 22 均通过 libc++、ThinLTO、mold 编译运行，
更新包的 Python 导入和命令入口通过。Mesa CLC 继续使用 LLVM 22 的共享
`libclc`，Maven 继续停留在仍支持 Dragonwell 21 的 3.9 slot。

同一批次重建并验签了 7.2.14-musl-x64v3 内核及 NVIDIA 620.70.06-r2 仅模块包。
安装后审计发现该次 Portage 内核构建虽启用了强制模块签名，安装树中的 6,494 个
模块却没有签名尾部。已用本机 MOK 为全部模块补签，确认每个 `.ko` 都有
`~Module signature appended~`，并重建 dracut initramfs；其中恰好五个 NVIDIA
视频模块均已从 initramfs 中抽出复核签名。可复用流程见
[`kernel/secureboot/README.md`](kernel/secureboot/README.md) 和
`sign-installed-modules.sh`。由于构建发生在当前启动之后，这些新文件尚需下一次
计划内重启才会实际装载；不能把构建验收混同为本启动的运行时验收。
`emerge --depclean` 审计后只移除了无依赖、且不被 rEFInd 菜单使用的旧
`x11-themes/gentoo-artwork`。SonicDE overlay 仍没有 Ark、Filelight、Gwenview、
KWalletManager、Yakuake、Discover 等完整替代，保留相应真实 KDE 实现。
`revdep-rebuild` 仍把 `whiptail` 的 `libnewt.so` 报为不一致，原因是 musl 下
`libnewt.so.0.52.25` 没有 SONAME；`ldd` 可正常解析且 `whiptail --version` 返回 0，
因此作为已知工具误报记录，不循环重建同一包。

2026-12-04 重启后再次确认 Secure Boot 已开启、内核强制模块验签为 `Y`，
6,494 个已安装模块均有签名尾部，NVIDIA 模块的 CMS 验签与本次实际加载通过。
同步后的严格恢复检查发现上游已移除 `620.70.06` 配方，现仅在该版本完全消失时
保留已验收的原版 `620.70.06-r2` 和原始 DIST 哈希，再应用原模块补丁；新版本
不被改写，详见 NVIDIA 补丁组。统一恢复后的重复检查全部自动跳过相同补丁。
Fontconfig 2.18.4 已从源码安装，中文字符仍匹配 HarmonyOS Sans SC；
Clang／libc++／ThinLTO／mold 编译及 Qt 离屏中文绘制通过。VDB、保留库及普通
更新预演通过，定向排除核心升级后的 world 为零项；完整 world 提示 Libgcc
23.1.7 依赖的 Libunwind 23.1.7-r1 仍受 `~amd64` 限制，因此保留已验证工具链，
不为清空提示自动放开测试关键字。SonicDE 本次只提高 Portal 的依赖下限，
本机 PipeWire 1.6.9 与 Libei 1.6.0-r1 已满足要求，没有新的 KDE 应用替代项。

同轮 Flatpak 图形运行库、SDK、LocalSend 与 QQ 更新完成；QQ 的厂商载荷下载
曾因 CDN 断流失败，改为续传并按远端元数据复核大小与 SHA-256 后，通过
Flatpak 原生 `extra-data/<sha256>/<name>` 本地载荷入口正常部署，随后删除
下载副本。该目录位于调用用户的 Flatpak 数据目录；仍由 Flatpak 再次核验，
不修改远端元数据或跳过校验。仅回收已过期的二进制包文件（逻辑约 270 MiB）
及固定迁移残余，保留两份根快照；快照仍引用的文件以文件系统实际可用空间
为准。没有可移除的原生依赖或未使用 Flatpak 运行库，私有运行时所需的显式
保留项继续保留。

2026-12-08 接续维护完成16项原生更新，包含 OpenRC 0.64.4、Btrfs-progs 7.3、
OpenSSH 10.6_p2-r1、Pixi 0.86.0、Readline 8.3_p6-r1 与 Librime 1.16.1-r1。
安装目标逐项核对、VDB、保留库及受限 world 预演通过，depclean 无候选；
同版 NVIDIA Flatpak 运行库已更新。LLVM 23.1.7 的测试依赖门槛保持，
SonicDE／XLibre 仓库无新提交，不据兼容包名称卸载实际应用。
本轮还修复了私有维护进程的 `umask 077` 影响公开仓库配方权限的问题：
仅应用补丁的子进程使用 `022`，私有备份仍保持原权限；回归见补丁索引。
用户与 root 的 Doom 分别升级、同步并通过 doctor，共享配置与仓库一致，
运行目录及缓存各自独立；普通用户新欢迎页和核心插件 TTY 检查通过。
接续清理16个过期普通二进制包和4个源码缓存，保留内核、NVIDIA、LLVM 等
核心回退包；33个受保护缓存文件的摘要未变。删除最旧根快照后保留12月4日和
12月8日两份，现用根／HOME 不在删除范围内。结束时根可用约32.3GiB。

2026-12-11 完成七项普通更新及 `gocryptfs` 的 Go 子槽源码重建：
Firefox ESR 153.9.0、对应中文语言包、dnsPython 2.9.2、Pydantic 2.14.3、
Cython 3.3.1、fastjsonschema 2.22.3 与 scikit-build-core 1.1.2。
Python 模块的实际导入版本、`firefox --version`、VDB、保留库及排除已知
LLVM／JRE 门控后的 world 预演均通过。Firefox 本体继续使用 Clang/LLD/
LLVM 22、Rust 1.98.1、musl rustc wrapper、ThinLTO 和 mold 从源码构建；
固定 153.7 补丁没有向 153.9 静默重放。独立无头截图测试因软件合成器等待
超时，故本轮只确认构建、安装和版本入口，不宣称新版浏览器的无头渲染、
GPU、输入法或旧 profile 已验收。

2026-12-13 同步后完成两项普通更新：`uv 0.13.8` 与 `kpmcore 26.12.0`。
后者改变了共享库 ABI，按提示源码重建 `sonic-partition-manager 26.08.3`；
该重建由 xmake→Ninja 兼容层驱动，并链接新的 `libkpmcore.so.14`。
三项包的 VDB 文件检查、命令入口及 `@preserved-rebuild` 空计划均通过；
按 `desktop` 范围排除核心组件并暂缓 Telegram 后，world 预演为零项。SonicDE 登录、电源、网络和
蓝牙服务保持 started，NetworkManager 为 `connected:full`。

Telegram 7.5.3 暂缓：它依赖 `abseil-cpp 20260107.1`，而该配方仍为
`~amd64`。没有为清空提示放宽关键字，继续保留已验证的 Telegram 7.4.7 和
Abseil 20250814.1。XLibre 上游已到 25.1.12，但它仍由日常 `desktop` 模式
明确排除，留给图形栈独立预演和重新登录后的硬件验收。SonicDE overlay 本次
没有新提交，也没有新的完整 KDE 应用替代，因此不按兼容包名称卸载 Ark、
Filelight、Gwenview、KWalletManager、Yakuake 或 Discover。

同步时 Git 会清除仓库内的本地配方，统一恢复入口随后严格预检并恢复全部补丁；
第二次只读检查均为 `ALREADY_APPLIED`。本机 `eselect news list` 在输出非空列表后，
末尾“列表是否为空”的条件表达式会返回 1，并不表示未读状态或同步失败。
升级入口先恢复仓库补丁，再列出新闻；仅容许返回 1 且已输出标题与编号的情况，
其他错误仍中止。新闻完整输出并提示审核，不自动标记为已读。

同轮系统与用户 Flatpak 更新已完成，回查两侧均无待更新项；实际部署的 QQ 为
3.2.36-55539、微信为 4.1.13.29、LocalSend 为 1.19.0、Thunderbird ESR 为
153.9.0（同日稍后改回原生 Portage，见下文），NVIDIA 扩展仍使用与宿主匹配的
620.70.06 分支。远端 AppStream
版本字段曾滞后，验收以部署后版本和提交为准，不凭旧显示字段推断降级。
通过 `pkexec` 运行下载工具时，代理变量应在提权之后显式设置；放在
`pkexec` 前面可能被清除。仅影响该维护进程，本地地址继续绕过代理。
原生 `depclean` 无候选，1394 个包均被依赖；`revdep-rebuild` 仍有上述
musl／Newt 已知提示，普通用户扫描另有 cron 私有目录权限限制，不能宣称完整
扫描无误。保留本轮配套 root／HOME 只读快照及两项普通包的回退包。

2026-12-18 五仓已同步并完成仓库补丁严格预检、恢复。SonicDE 上游提交未变，
现有真实 KDE 保留应用与空兼容包继续保留。Qt 6.12.1 的完整预演为 74 项
（32 升级、42 重建），涉及同版本 Qt 模块软阻塞及 SonicDE 私有 Qt ABI 联动；
KPlotting 6.32.0 需要仍受关键字限制的 ECM，Telegram 7.5.3 的 Abseil 门槛未解除。
因此先独立处理普通更新，Qt 联动升级待单独验收。系统与用户 Flatpak 更新均完成，
QQ 3.2.36-55723、LocalSend 1.19.1 已部署，两侧更新查询为空。
Sonic Terminal 26.08.3 新增标签拖动重排和视觉反馈两项源码补丁，正常沙箱重建、
399/399 文件检查通过，用户确认拖动与高亮正常；见 `patchsets/sonic-terminal/`。
独立普通批次已完成九项升级：Snowball 3.2.0、Platformdirs 4.15.1、urllib3 2.8.1、
PAM 1.7.4、Shadow 4.20.5、Pixi 0.87.0、Ghostscript 10.08.1、WirePlumber 0.5.21
和 xmake 3.1.3。对应 VDB 文件检查通过，全部完成后保留库重建预演为空。
xmake 新版继续使用已严格验证的探测补丁，见 `patchsets/xmake-trybuild/`。
保留当前批次的回退包；源码过期缓存预演为空。最终受限 world 和 depclean 预演均为零项，
配置保护无待合并文件。保留本轮配套 root／HOME 两份只读快照，回收上一轮快照后
根分区约 35 GiB 可用。运行中的 PAM 与桌面进程待重新登录验收。

2026-12-19 Qt 6.12.1 联动批次已完成 65 项（23 升级、42 重建）。
沿用现有 ECM／Abseil 门控及图形栈排除规则。VLC 4.0.0_pre20260625
因缺少 `<cstdlib>`、`<iterator>` 构建失败，加入版本限定用户补丁后源码重建通过。
Sonic Workspace 6.8.2 的鼠标主题头文件也需直接包含 `<vector>`；
对应用户补丁已通过严格应用、撤回、Clang 语法检查及整包源码重建。
上述补丁在上游补齐对应头文件并重建通过后移除。
三个构建阶段的完成记录与原计划逐项一致，VDB 及 51,229 个包文件检查全部通过。
保留库与排除既有门控的 world 预演均为零项，配置保护无待合并文件。
Qt 6.12.1 中文离屏绘制、VLC、Konsole、Sonic Win、Dolphin 版本入口通过，
登录服务运行、网络连通正常；实际重新登录、锁屏解锁、影音及输入交互仍待验收。
保留本轮回退包及既有 root／HOME 快照，根可用约 33 GiB。

2026-12-22 五仓同步及补丁恢复通过，SonicDE／XLibre 上游提交未变，
继续保留现有 KDE 实现和兼容包。KPlotting 6.32.0 的 ECM 依赖以及
Telegram 7.5.3 的 Abseil 关键字限制仍未解除，沿用核心组件升级门控。
普通更新全部完成 40 项（33 升级、4 新装、3 重建），包括 Fcitx 5.1.23、
OpenCC 1.4.2、uv 0.13.9、util-linux 2.42.4，以及 librime、NetworkManager、
Krita 的依赖联动重建。管理员 VDB 与 `qcheck -P` 文件检查通过，配置保护无待合并文件；
保留库重建、受限 world 和 depclean 预演均为零项。系统与用户 Flatpak 更新回查为空，
WPS 365 更新至 12.1.2.29183_807310，NVIDIA GL 扩展保持与宿主驱动匹配。
Fcitx、OpenCC、uv、fd、Konsole、KTorrent 和 Dragonwell Standard 21 版本入口通过，
网络连通和登录服务正常；Krita 使用独立临时配置经 XCB 检查版本通过，
offscreen 检查遇到 X11 错误，实际绘图及桌面重新登录仍待使用验收。
保留本轮升级前的一对 root／HOME 只读快照，上一轮快照已完成回收；
源码缓存无过期候选，旧 uv 二进制包留作回退。根可用约 33 GiB，ESP 可用约 883 MiB。

2026-12-25 五仓同步及补丁恢复通过，独立从源码升级 libsecret 0.21.8.2-r2，
`qcheck -P` 的 246 个文件全部通过。配置保护、保留库重建、受限 world 和
depclean 预演均无待处理项。继续保留现有核心组件门控；KPlotting 6.32.0
仍需与 SonicDE ECM 协调，Telegram 7.5.4 仍依赖受关键字限制的 Abseil
20260107.1。本次 SonicDE／XLibre 提交未变，也未出现 Ark、Filelight、
Gwenview、KWalletManager、Yakuake 或 Discover 的完整 SonicDE 替代。
当天后续上游差异审查仍未发现这些门槛的解除；GTK 4.22.5-r2 的变化为
GStreamer 条件依赖，现用 GTK 未启用该 USE，留待下一轮常规同步升级。
当前 world 清单与实机一致，登录服务和 Konsole／Dolphin 版本入口通过。
原 `org.kde.plasma.mediacontroller.so` 由 `sonicde-base/sonic-workspace` 提供，
在 Qt 6.12.1 的独立 `QPluginLoader` 进程中实际加载成功。当天补充验收时，
临时注册无音频输出的 MPRIS 诊断服务，当前真实 `sonicshell` 进程加载该模块，
并实际读取播放器的根对象、Player 对象及 Position 属性；服务随后注销。
未重启桌面，正常面板的鼠标交互、真实音频输出及休眠唤醒仍需使用验收。
WPS 365 通过 Flatpak 更新至同版发行的新提交 `e6fe25bcc653`；
空的用户级 Flatpak 安装已移除重复 Flathub 远端，并回收无引用对象。
已确认本轮回退快照只读且未发现旧快照的挂载或引导引用，回收上一对 root／HOME
快照并等待 Btrfs 完成删除；当前保留本轮回退快照。旧 binpkg 和 distfiles
清理检查无候选，已验收的隔离安装根、临时挂载与构建进程均已退役。

2026-12-26 原生 `sys-apps/pnpm` 12.30.1 已安装并写入 world；context-mode 全局
CLI 已由 Bun 迁移到 pnpm，安装与 Codex 插件缓存一致的 2.2.25，移除 Bun 全局
旧副本并由官方 setup 恢复 hooks 信任，宿主 doctor 通过。博客工具链部署确认后，
`dev-lang/bun-bin` 已通过限定 atom 的 depclean 卸载；仓库与实机移除 Bun PATH、
`dot_bunfig.toml`、VSCodium 的 Bun 运行配置、Portage 门槛与仅供 Bun 使用的
`sys-libs/musl-cxx-runtime`，历史 musl 补丁保留在 Git 记录中。
同日将 Thunderbird ESR 改回原生 Portage：`mail-client/thunderbird` 与
`thunderbird-l10n` 153.9.0 使用 [musl Rust wrapper 补丁组](patchsets/thunderbird-153.9/)
在正常沙箱完成源码构建和安装，22 项配置仓库测试、`qcheck -P`、版本入口及现有
配置档可见性通过；用户级桌面入口和 MIME 关联已迁移到原生
`thunderbird-esr.desktop`，备份保存在
`~/.local/state/thunderbird-native-migration-20261226/`。系统级 Flatpak
`org.mozilla.thunderbird_esr` 已卸载并从 `scripts/flatpak-apps.txt` 移除；
`freedesktop-sdk-25.08` 仍被 Wemeet 使用而保留。GUI、账号登录和实际收发邮件待
使用验收。
系统级 Flatpak 保留 WPS、QQ、微信、腾讯会议与 LocalSend；RSCode 是用户级
Flatpak。VSCodium 卸载后，`org.freedesktop.Sdk/x86_64/26.08` 仍由私有
`cuda-sdk-flatpak` 工作流明确使用，不能按 `--unused` 自动清除。

2026-12-29 五仓同步及补丁恢复通过，精确提交见
`portage/repository-baseline.tsv` 的 2026-12-29 列。Gentoo-Zh 的 Neomacs live
配方已自行启用系统 SQLite 并移除 `rusqlite` 的 bundled 特性，2026-12-31 已删除
当前树中失去作用的两份历史 `repository/` 补丁，只保留两项 `source/` musl 修复；
本项 live 配方结构变化较大，暂缓重建，留待单独完成源码、Doom 和运行验收。
普通更新完成 19 项：`shellcheck-bin 0.12.0`、
`libffi 3.8.3`、`uv 0.13.10`、`pnpm 12.31.0`、`ripgrep 16.0.0`、`bluez 5.88`、
`packaging 26.4`、`charset-normalizer 3.5.3`、`cython 3.3.2`、`wcwidth 0.9.5`、
`polkit 128-r1`、`lxml 6.2.0`、`qtbase 6.12.1-r3`、`fwupd 2.1.10`、
`ffmpeg 8.1.4`、`quazip 1.7.2`、`krita 6.0.5.1` 重装、`libnotify 0.8.9` 与
`gtk 4.22.5-r2`。配置保护无待合并文件，`@preserved-rebuild` 与受限 world
预演均为零项；全量 `qcheck -P` 退出码 0，`emerge --pretend --depclean`
为 0 项。命令版本、Python 模块导入、Krita 6.0.5.1／Qt 6.12.1、Sonic 登录、
NetworkManager、Bluetooth 与 firewalld 服务、原生 Magpie 健康检查、
`context-mode 2.2.25` doctor 与 RTK 1.4.0 均通过。SonicDE／XLibre 上游无新
提交，继续保留 Ark、Filelight、Gwenview、KWalletManager、Yakuake、Discover
及现有 KDE 兼容库；KPlotting 6.31.0、Telegram 7.4.7 与 libgcc 23.1.6 的门控
保持不变。
系统与用户级 Flatpak 更新查询均为空，`--unused` 无候选；RSCode 运行库及私有
CUDA 所需的固定 SDK／GL／VAAPI 运行时保留。清理已完成用户级旧维护备份、
旧日志、Flatpak/AppStream 与主题缓存、`/tmp` 本轮计划文件；当前 Btrfs 只有
本轮升级前创建的 root／home 只读回退快照（268/269）和活动子卷。
`eclean-dist --deep`、`eclean-pkg --deep` 预演分别约 105 MiB、25 MiB，但实际
删除与 `/root/sonicde-before-20261225-011906-8505`（141 MiB）等 root 级旧备份
因休息后无可用 Polkit 认证未执行，留待下次 root 维护；当前
`/root/sonicde-before-20261229-020328-9728` 回退备份保留。
本轮未修改内核、引导、图形栈、数据库、Rust、JDK 或私有 glibc 运行库，也未
重建 Neomacs；安装和命令入口检查不代替重新登录后的桌面、音视频与硬件交互验收。

2026-12-31 FlClash 私有 glibc 运行时已从 0.9.3 升级到 0.9.7。当前树删除旧的
`0000` 配方保留补丁、`0001`／`0002` 适配补丁和过期 xmake 3.1.2 用户补丁目录，
改为单一 `0001-private-runtime-0.9.7` 补丁；`package.mask` 门槛推进到
`>0.9.7`，阻止更高未验收版本静默进入。升级初期曾以不含配置的 `quickpkg`
保存 0.9.3；2026-12-31 深度缓存清理回收了 0.9.3 和旧构建的 0.9.7
二进制包，本地回退不再依赖这些缓存（可采用历史配置重新构建或上游下架前归档），
0.9.7 通过 Manifest、正常 Portage 沙箱、385/385 文件检查及
`FlClash --check-runtime` 的 15 个私有 ELF 依赖检查。运行中的旧进程不强制关闭；
实际设置导入、当前订阅、桌面代理和 TUN 须在用户正常退出并重开新版后验收。
当前树同时移除了未安装且无调用者的 gcompat 草案及对应 unmask／关键词门槛。
Firefox 与 FlClash 保留补丁已从 `0001` 连续编号；NVIDIA 的 `0000` 是仅在
上游删除目标版本时才应用的前置保留步骤，不作无意义改号。

2026-12-31 SonicDE 桌面批次在旧依赖与旧版本已升级的基础上继续完成剩余 82 项：
SonicDE 框架升至 6.33.0、Workspace 等组件升至 6.8.4、Sonic Text Editor／Connect／
Partition Manager／Dolphin／Kate 兼容包升至 26.12.0，`@preserved-rebuild` 复验为 0。
新增的 `sonic-text-editor` 包级补丁只在 musl／Clang 严格 C 模式下把 `libreadtags`
的 `strdup` 改为等价的 `malloc`／`memcpy`；`sonic-workspace-6.8.4` 补丁补齐
`<vector>` 声明，`sonic-login-manager-6.8.4` 的会话 securebits 补丁按新版上下文适配。
82 个目标均通过正常 Portage 沙箱源码构建，VDB 内容校验与 `@preserved-rebuild`
检查通过。真实重新登录后的会话、登录器、拖动高亮、音频、蓝牙、电源档位及
SonicDE 新组件交互仍需人工验收；Ark、Filelight、Gwenview、KWalletManager、
Yakuake、Discover 等尚无完整原生替代的真实 KDE 实现继续保留，不按 `kde-*` 名称
批量删除。旧终端与 Workspace 精确版本 selector 已备份后移除，避免新版本重复应用。

### 系统信息查询工具

系统信息中心的部分页面使用可选命令；安装桌面本体不一定安装这些工具。
`world_packages.txt` 将主动使用的查询工具列为直接选择，避免后续 depclean
移除。新增机器先预演，再安装：

```sh
emerge --ask --verbose app-text/aha x11-apps/mesa-progs \
  media-video/libva-utils sys-apps/usbutils sys-apps/dmidecode \
  app-misc/wayland-utils
```

| 页面／用途 | 命令与软件包 | 验收条件 |
| --- | --- | --- |
| 固件安全报告的彩色文本转换 | `aha`：`app-text/aha`；报告来自已有的 `sys-apps/fwupd` | 缺少硬件安全属性不等于转换工具损坏 |
| OpenGL EGL／GLX | `eglinfo`、`glxinfo`：`x11-apps/mesa-progs` | 在真实图形会话检查；无 Wayland 会话时不要求该平台初始化成功 |
| VA-API | `vainfo`：`media-video/libva-utils[vainfo]` | 查询工具、对应 GPU 的 VA-API 驱动和设备权限均需可用 |
| USB | `lsusb`：`sys-apps/usbutils` | 查询不需要启用 USB reset 功能 |
| 内存／DMI | `dmidecode`：`sys-apps/dmidecode` | 使用桌面已有授权入口；不要给整个信息中心 root 权限 |
| Wayland | `wayland-info`：`app-misc/wayland-utils` | 仅有 Wayland compositor 时可查询，XLibre 会话不适用 |
| EDID | `di-edid-decode`：`media-libs/libdisplay-info` | 当前信息中心脚本使用此入口，不依赖同名旧工具 `edid-decode` |
| OpenCL／Vulkan | `clinfo`、`vulkaninfo`：`dev-util/clinfo`、`dev-util/vulkan-tools` | 命令存在不等于每块 GPU 都有可用计算／图形实现 |
| PCI／CPU／磁盘／传感器／X Server | `lspci`、`lscpu`、`smartctl`、`sensors`、`xdpyinfo` | 分别核对 pciutils、util-linux、smartmontools、lm-sensors、xdpyinfo；不要重复安装已有包 |

可在 chroot 中安装工具和检查文件；EGL／GLX、VA-API、音频及桌面页面留到实际登录
后验证。原生 musl 查询与 NVIDIA 私有 glibc 运行入口仍分开，不能为显示信息将私有
驱动库加入全局库路径。不要把含设备序列号、网络地址或 EDID 原文的报告提交到仓库。

本机 Intel 核显还需 `media-libs/libva-intel-media-driver`；仅安装 `libva` 和
`vainfo` 不会提供 `iHD_drv_video.so`。该驱动的默认 `redistributable` 功能包含
可再分发、无源码的 GPU 内核，因此仅对此包登记 `no-source-code` 许可分类。
这是当前 Intel PC 的选择，其他 GPU／架构应按驱动实际支持调整，不照搬 Intel
驱动，也不把 VA-API 驱动支持与通用内核固件支持混为一谈。

系统监视器“部分进程身份不可访问”的警告与上述缺少命令不是同一问题。
6.8.2 的 `application_process_model.cpp` 在进程身份受限时生成黄色提示；
蓝色提示说明应用汇总包含辅助进程。应核对具体后端和权限，
不以关闭 `/proc` 保护、扩大免密码授权或隐藏警告作为修复。

公开补丁目录的创建显式使用 `umask 022`，创建结束立即恢复调用者的 umask；
回归检查同时确认公开父目录为 `755`、后续私有备份仍为 `700`。这修复了
私有维护进程继承 `077` 后，Portage 构建用户看不到新增用户补丁的问题。
模块签名脚本也在 `022` 下运行 `depmod`，使普通用户可查询生成的模块索引；
不改变私钥权限。独立临时模块树的索引重建检查通过。

2026-12-11 已安装上述六个新增查询工具，并补齐 Intel iHD 26.3.5 和 gmmlib。
Intel 驱动在正常 Portage 沙箱中构建安装通过，所需的单行 `errno` 头文件修复见
[Intel VA-API 补丁组](patchsets/intel-media-driver/)。真实 XLibre 会话中
`glxinfo -B`、`eglinfo -B -p x11`、`vainfo --display x11` 及 Intel Vulkan
查询均成功；VA-API 能力列表不等于所有应用的视频编解码场景验收。
USB／DMI 的版本入口、Wayland 工具帮助入口已检查，Wayland 会话未验收。
原生 `clinfo -l` 未发现平台，当前 NVIDIA 私有目录也没有 OpenCL 库；
这是计算运行时支持缺口，不能以命令退出成功报告 OpenCL 硬件可用。
`fwupd` 的 HSI 页面需要包的 `tpm` USE 功能；仅存在 `/dev/tpm0` 不会让
未启用该功能的构建提供 HSI 数据。启用后仍只做本机只读查询，不上传硬件报告，
也不自动应用固件安全修复。2026-12-11 重建后 HSI 已能读取 TPM 2.0、PCR、
Secure Boot、UEFI 密钥库和 Intel BootGuard 等本机属性；VDB 检查通过，
`@preserved-rebuild` 为空。

同轮同步后，SonicDE 和 XLibre 的上游提交与上一基线相同，未出现新的完整应用
替代；其余仓库基线见 `portage/repository-baseline.tsv`。
实际调整后的 ESP 为 1GiB，根分区与 Btrfs 设备容量一致，GPT 检查及 Btrfs
只读 scrub 通过。ESP 的状态位／卷标差异在完整私有镜像备份后修复，
离线 FAT 复查通过，现用内核、initramfs 与 EFI／菜单文件摘要不变。
保留最近两份根快照与本次 ESP 备份。

### USB 蓝牙固件与启动时序

若蓝牙服务已启动、rfkill 未禁用，但 `bluetoothctl list` 为空，应先检查内核
固件日志和 BlueZ 是否提供适配器，再排查 SonicDE 界面。2026-12-09 本机发现
Intel 控制器在早期启动请求 `intel/ibt-1040-0041.sfi` 失败（`-2`）：
真实根上的压缩固件存在，运行内核也支持 Zstd，但 initramfs 只收录了其他
Intel 型号的固件。重新绑定故障 USB 蓝牙接口后，固件加载成功，
BlueZ 恢复已开启、允许配对的适配器，短时扫描也通过；这不等于鼠标已经完成配对。

`dracut.conf.d/50-musl-migration.conf` 将 `btusb`／`btintel` 从早期添加列表移到
镜像排除列表，让真实根的 OpenRC `udev-trigger` 加载设备与完整固件。
这不是系统级驱动黑名单，也不需要固定某台机器的蓝牙地址或固件版本。
部署前核对本机差异，备份原镜像，重建后检查 NVMe、显卡、无线网卡及模块签名；
内建的文件系统驱动不应误列为必须存在的 `.ko` 文件。
历史镜像重建时已备份原镜像并应用新镜像，674个模块的签名尾部及其与已安装模块的摘要
一致性通过，关键驱动和 NVIDIA 固件齐全，早期镜像不再包含 USB 蓝牙驱动。
该方案不提供早期解锁磁盘时的蓝牙键鼠；需要此功能的机器应改为明确收录相应
驱动和动态固件，并单独验证。用户随后确认鼠标已配对，系统侧同时核验鼠标
已连接、HID 服务解析完成。下一次正常开机的自动恢复仍待验收，不自动重启。

### 内核固件与硬件配方边界

`sys-kernel/linux-firmware` 作为系统级全量固件包保留，覆盖 Intel、AMD、
NVIDIA 及网卡、蓝牙等可按设备动态选择的文件；不把全部固件复制进每个
initramfs。`50-musl-migration.conf` 从当前绑定的 PCI 驱动生成，不是跨机器
固定列表。更换存储、显卡、Wi-Fi 或以太网设备后先生成并审核：

```sh
python3 gentoo_setting/pc/scripts/configure-dracut-hardware.py
python3 gentoo_setting/pc/scripts/configure-dracut-hardware.py --apply
```

生成器允许 Intel i915／xe、AMD amdgpu／radeon、NVIDIA、常见 NVMe／AHCI、
Intel／AMD／Realtek 网络和 USB 控制器，并自动补齐 iwlmvm、nvme-core 和 NVIDIA
模块依赖；未知 PCI 驱动不会被盲目加入。它仍使用 `hostonly="yes"`，因此同一
配方可在新机重新运行，但生成出的镜像不宣称可跨机器直接复制。当前 amd64
Intel＋NVIDIA 实机已验证；AMD 映射和混合显卡在对应硬件上的启动仍未验收。

2026-12-11 已用全量 `linux-firmware-20261124` 和同一硬件配方完成
XanMod 7.3.8-musl-x64v3、配套 NVIDIA 620.70.06-r2 模块、模块补签及
initramfs。6,590 个模块签名尾部、五个 NVIDIA 模块 CMS 签名和 vermagic、
内核 Secure Boot 签名均通过；暂存 initramfs 含 NVMe、Intel 无线、
i915、r8169 与 NVIDIA 驱动及 201 个固件文件，USB 蓝牙仍按设计由真实根
加载。新内核、initramfs、System.map 与 config 已逐字节发布到 1GiB ESP，
rEFInd 同时保留 7.3.8 和 7.2.14 独立入口。当时启动仍为 7.2.14；
只有下一次计划内重启后实际核验 Secure Boot、显卡、Wi-Fi、蓝牙、音频和
CUDA 成功，才可把 7.3.8 记为运行时通过。

2026-12-12 已实际启动 7.3.8：Secure Boot 与强制模块验签开启，NVIDIA、
无线网卡和蓝牙驱动已加载，网络连通性正常；这不代替音视频、蓝牙鼠标交互和
CUDA 应用的完整人工验收。检查时旧内核、模块树和 Portage 缓存已被移除，
但 rEFInd 仍引用不存在的 7.2.14，现已仅清除该失效入口及扫描排除项。
按逐文件清单回收过期、重复 initramfs 和扩容前 ESP 镜像，保留账户配置备份、
签名材料及少量恢复资料。先创建当前根的只读快照并核验，再删除两份旧快照；
等待 Btrfs 后台回收后根分区使用率由 59% 降到 49%，可用约 36.8GiB。
这是文件系统实测结果，不等同于逻辑文件删除量；新快照不包含独立 HOME
子卷和 ESP，不能当作整机备份。

2026-12-31 在五仓同步和严格补丁复核后，已完成剩余的普通安全更新：
`sys-kernel/linux-firmware-20261224` 以全量可再分发固件策略安装，
`x11-base/xlibre-server-25.1.12`、`x11-base/xorg-server-25.1.12` 与
`x11-drivers/xf86-input-libinput-25.0.1` 从正常 Portage 沙箱源码构建并安装。
四项目录内容校验通过，`@preserved-rebuild` 与完整 `depclean` 预演均为 0。
完整 world 暂缓项仅为需要单独协调签名和启动链的 XanMod 7.3.11、
Yazi 所需的 `jemalloc ~amd64`、LLVM 23.1.8 的 `libunwind ~amd64`
以及 Telegram 7.6.0 的 `abseil-cpp ~amd64`；没有擅自 unmask。
更新已在运行中的系统安装，新的 XLibre 代码和固件模块需正常重新登录或重启后
才进入实际运行路径，因此不把安装成功当作已完成的桌面／硬件验收。

同日收尾也已执行 2026-12-29 留待 root 维护的清理：移除 12 月 29 日
`sonicde-root`／`sonicde-home` 两份过时快照，仅保留更新前的
`/.snapshots/gentoo-before-dec31-desktop-lz4lpkkw` 一份只读 root 恢复点；
`eclean-dist --deep` 回收 4 个过期源码文件（105.0 MiB），
`eclean-pkg --deep` 回收 10 个旧二进制包（191.3 MiB），并删除本轮
FlClash 检查副本、更新计划与临时日志。Flatpak 系统／用户级均无未引用运行时。
根分区仍保留当前内核、ESP 启动文件、7.3.8 私有恢复备份和关键工具链资料；
该快照不包含独立 HOME 子卷与 ESP，不能视作整机备份。

发布前运行 `scripts/audit-staged-initramfs.py`，核对镜像与安装树中的模块字节、
模块签名、NVIDIA 五模块、关键固件、Zstd 固件支持以及蓝牙真实根加载策略。
audit 按 `.config` 区分内建与模块驱动，不会要求内建 Btrfs 以 `.ko` 形式出现。
ARM64、LoongArch 等架构需要独立内核 profile、硬件映射、内核配置和实机启动
验收；当前 x86_64 生成器会明确拒绝其他架构，不把“预留接口”报告为已支持。

## Wild 链接器 Phase 2

2027-01-02 以正式版本 `sys-devel/wild-0.11.0` 完成 Phase 2 隔离验证；补丁与
详细数据见 [Wild 0.11.0 补丁组](patchsets/wild-0.11.0/)。配方只导入上游 0.11.0
归档并增量合并 Manifest，使用 LLD 引导构建；未新增 overlay，Wild 不在 world，
全局 `make.conf`、Clang 槽位配置、默认 mold 与现有 Xmake 行为均未改动。

musl 下 Wild 0.11.0 原有产物 `PT_GNU_STACK` 为 0，curl ThinLTO 的 LLVM 插件
工作线程会静默失败或 SIGSEGV；补丁仅在 musl 下追加 8MiB 非可执行默认栈，
重建后同批 252 对象 `--no-fork` 重链接、完整 curl 8.23.0 构建及 111/111
隔离矩阵通过。隔离 Portage 正常沙箱对 tree／curl 的 Wild／mold／LLD 三路构建
成功，并从二进制包 `.comment` 核对实际链接器。性能对照、Clang 22／23 配置差异
及移除条件见补丁组说明；Phase 2／3 当时未切换默认或卸载 mold，后续切换与退役
记录见“工具链与维护”。

## 专项源码重建

`emerge -e` 用于专门的工具链验证，不是日常更新命令。当前配置默认复用本机 binpkg，
专项源构建必须显式关闭复用，并先预演：

```sh
emerge --pretend --emptytree --usepkg=n --getbinpkg=n --with-bdeps=y @world
```

需要验证现有安装而不是顺便升级时，先记录已安装的 CPV、slot、来源仓库和可用配方，
用本轮临时的精确版本／仓库快照约束任务，不把它们写成长期 package.mask 锁。
`@world` 与全部已安装包也不完全相同；缺失配方、上游 mask、旧孤立数据包和二进制
分发包分别处理，不为凑齐计数强行 unmask。虚拟／别名包重装、固件解包以及 Flatpak
运行库不算独立源码编译。

开始前核验 XLibre 实体与兼容虚拟包的 USE 一致性，保留正常 userpriv／沙箱和至少
20GiB 根分区余量。大构建可用独立文件镜像，不能把物理分区直接交给 mkfs。
内核、驱动、签名和实际启动仍执行联合门槛，不混入无人值守的普通包替换。
关键旧工具链可用 quickpkg 备份，显式不含 CONFIG_PROTECT 配置；不把用户凭据或
签名私钥当作可清理缓存。

继续失败任务前先读实际日志，保持同一个任务环境与单个 Portage 写入者；私有挂载
命名空间中的任务不能在普通 shell 随意 `--resume`。`--keep-going` 仅继续独立可构建
项目，不表示会自行修复源码，也不据此宣称已完成。最终分开统计原生 xmake、仅转发
Make／Ninja、无编译阶段和二进制包；源码构建通过不代替运行、硬件和重启验收。

## 当前验收边界

2026-12-22 联合重启后的当前真机基线为 XanMod `7.3.10-musl-x64v3`、
LLVM／Clang／LLD／LLDB 23.1.6、SonicDE 6.8.2／Qt 6.12.1 与
sudo-rs 0.2.16；LLVM 22 只作为兼容槽保留。普通软件更新及保留库重建已通过，
Qt 6.11.3 是 2026-11-30 前期批次的历史验收基线，不再代表当前桌面版本。
字体、Neomacs、RSCode、独立 root Zsh 与 RSCode 宿主 Zsh 入口已验证。
`scripts/configure-root-zsh.py` 默认识别调用者；root／chroot 直接调用时显式传入
`--user` 指定源账户，不假定新机器沿用本机用户名。
CUDA/NVML、NVCC/CMake/CTest 和 GPU 数学回读通过，设备权限保持 root:video 0660。
私有 SDK 内的 Python GPU 环境和专项检查入口见 `patchsets/cuda-13.4/README.md`，
不能在 musl shell 直接激活其中的 glibc 虚拟环境。
RSCode 使用用户级 `rscode` 启动器；Flatpak 会继承调用 shell 的 HTTP(S) 代理
环境，本机 `NO_PROXY` 保留回环地址供 Magpie 网关直连，不硬编码代理或关闭证书
验证。启动环境变化需要完整退出全部 RSCode 窗口后重开。Actions 提交不存在与
本机 API 连接超时应分开诊断，不能为消除误报改用浮动 tag。
2026-12-29 RSCode 已转为主力，VSCodium 已退役。其 WebKitGTK WebView 在 `zh_CN`
下的楷体错配通过应用级 Fontconfig 强绑定修复，sans-serif／system-ui 使用
HarmonyOS Sans SC，monospace 使用 IntoneMono Nerd Font Mono；WebView 中文输入通过禁用
GPUI XIM、改走 GTK/Fcitx Portal 修复。Fcitx 已配置左右 Shift 单击临时切换英文，
但 RSCode 1.151.0.6 的 GPUI 只转发普通按键，不会把单独的 Shift 送入 WebView，
因此 Codex 对话框内暂用 `Ctrl+Space` 切换，Shift 在终端和其他原生应用中仍有效；
Codex 正文字号设为 12 px、代码字号设为 11 px。RSCode 暂无资源管理器独立字号设置，
其 GPUI 窗口缩放也尚未实现；等待上游增加独立字号或修饰键转发；
系统通过 `media-fonts/noto -extra` 精简重复字重，同时保留 `noto-cjk`、`noto-emoji`
以及基础 Noto Serif／Math／Sans／Mono；Emoji 优先 Noto Color Emoji，数学符号优先
Noto Sans Math，韩文和缺字回退到 Noto Sans CJK SC。已用 Fontconfig 字符覆盖检查与
临时 Typst PDF 编译核对中文、日文、韩文、数学、Emoji 和 Nerd Font 嵌入；
任务栏图标由 `scripts/install-rscode-icon.py` 转为标准 8-bit hicolor 图标；
2026-12-31 宿主终端包装器已处理沙箱专属目录导致的启动退出码 1，Zsh/Bash 的
四组隔离 PTY 通过，现有 RSCode 窗口仍需新建终端实测。当前主线源码仍缺少 WebView
独立 Shift 转发。语言、字体、终端与宿主命令桥接配置及重启要求见
[RSCode 说明](../../vscodium/README.md#gentoo-rscode-flatpak)。
可选的 Magpie 使用官方配置流程管理共享 `~/.codex/config.toml`，CLI 与插件共用
模型默认值、登录及历史。插件使用扩展自带后端，不配置 `chatgpt.cliExecutable`，
不额外注入模型目录或路由参数；配置、重载与旧目录的保留边界见
[Magpie 与 Codex 说明](../../vscodium/README.md#gentoo-codex共享配置与可选-magpie-路由)。
Magpie 的原生 musl GUI 采用 [Gentoo-Zh 源码配方](patchsets/magpie-native-0.1.7041/)；
2026-12-21 已完成 WebKitGTK 2.54.3 与 Magpie 0.1.7041 的源码安装、
文件校验和隔离 GUI 启动，原生网关接管 3425 并继续服务 Codex。
RTK 使用原生用户级入口，context-mode 的 CLI 使用 pnpm 全局安装到
`~/.local/bin`，并保留 Codex 自身的插件市场注册与缓存。Bun 已退役，相关 PATH、
Bun 镜像配置、旧 VSCodium 运行任务和 Portage 门槛均已移除。旧 Magpie Flatpak、
应用数据及用户级无人引用运行时已卸载；RSCode、CUDA SDK 与系统级 Flatpak
分别保留所需运行时。
Sonic Terminal 26.12.0 已从源码安装，448/448 文件通过。四份 26.08.3 补丁已从
新机部署归档：上游包含拖动／反馈、最小化及标签行绘制，四组透明 ARGB 隔离回归
未发现整行间隙；见 `patchsets/sonic-terminal/`。旧终端任务不自动关闭，新开独立
窗口可使用 `konsole --separate`；已有进程仍需方便时正常退出后再开。
标签行及页眉／容器边界漏出壁纸的透明间隙也已修复。显示／隐藏标签栏、顶部／
底部与普通／半透明八组 ARGB 检查，以及真实 desktop 启动项和新标签检查通过，
终端内部透明度保留；同样见该补丁组，不全局改为不透明。
不希望开机恢复上次的终端、编辑器和 FlClash 窗口时，以桌面用户运行：

```sh
kwriteconfig6 --file ksmserverrc --group General --key loginMode emptySession
```

`desktop/ksmserverrc` 只给出这一项模板，不整文件覆盖已有会话资料。用户已于
2026-11-23 人工确认开机体验正常；不会关闭当前窗口或禁用用户明确设置的自启动服务。

rEFInd 的 Gentoo 菜单由 `scripts/configure-refind-dual-root.py` 显式引用自带的
Gentoo 图标，内核更新后仍保留该设置。可选 Ventoy 卷标图标与来源见
`kernel/refind-icons/`；使用 rEFInd 原生扫描，不修改 USB、Windows 或固件 BootOrder。
图标和菜单已配置，用户已人工确认本机开机体验正常；不将其泛化为任意外接介质
或未知卷标的识别保证。

新系统 PostgreSQL 18.6 的只读元数据核验仅见默认三个数据库，postgres 库用户关系、
自定义函数与大对象计数为零；不能据此代替其他数据库逐库审计或原库恢复验收。

用户已确认 Codium 开发、Java Hello World、音视频日常使用、WPS／微信、PostgreSQL
和 FlClash TUN 暂无异常。本轮还完成 Maven 项目生成／JUnit、完整 Doom／Neomacs GUI 与
插件加载检查；会议共享、休眠唤醒和具体 CUDA 生产负载等按需要单独验收。
2026-11-23 用户另行确认 Windows 配置同步已完成，可选应用日常使用大致正常。
这些属于人工使用反馈，不代替逐项专项测试、归档恢复演练或长期负载验收。
不会自动登录账号、发消息或授予 OAuth 权限。

power-profiles-daemon 已通过官方 OpenRC 脚本启动并加入 default，当前 balanced，
performance／power-saver 可用，SonicDE PowerDevil 的会话服务正常。新机先确认没有
TLP／tuned 等冲突服务，再运行 `rc-service power-profiles-daemon start` 和
`rc-update add power-profiles-daemon default`；不强制切换电源档位。

`services/NetworkManager/30-connectivity.conf` 使用实际可达、不会被常见 Fake-IP
规则替换的标准探测域，保留正文和门户检查。部署前创建 `/etc/NetworkManager/conf.d`，
复制后执行 `nmcli general reload conf`，再用 `nmcli networking connectivity check`
核验。本机已由 limited 恢复 full，不关闭检测、不重启 Wi-Fi，也未放宽防火墙。

Neomacs 使用完整 Doom Emacs 框架，与 Windows 共用 `../../dot_config/doom/` 的
模块和自有配置，配置入口只保留这一处。以目标用户运行
`sh gentoo_setting/scripts/deploy-doom.sh`；root 使用独立、root 所有的框架和插件，
不执行普通用户可写的配置。安装脚本先补齐上游记录的模块子仓库，再同步插件，
不单独追踪模块仓库的新分支。日常更改模块后运行 `doom sync`。

本机完整 `doom sync`、普通用户 GUI／TTY 开始页、SPC／Evil、Corfu／Vertico／
Magit／Org 加载及 root 独立 TTY 验收通过。两边使用相同模块配置，各自生成缓存；
不迁入旧 Doom 字节码或原生缓存，不引入 GCC。Discount 提供 Markdown 预览编译，
ShellCheck 使用官方静态包，两者已实际运行；doctor 仅保留可选 Symbola 字体提示，
现有 Noto／Nerd／中文字体回退保持。详细源码基线和边界见 Neomacs 补丁组 README。
Spacemacs 已不启用，可重新下载的发行版与缓存已清理；少量旧配置与回退资料仅在
本机私有状态目录保留，不进入仓库。安装通过不代表全部可选语言模块或旧插件兼容。

旧系统三份加密归档已完整校验，并于2026-11-23在数据盘的独立 Btrfs 文件镜像中
实际恢复：旧 root／home 接收为只读子卷，boot 解包，恢复文件系统的只读 scrub
通过。测试镜像已卸载、解除 loop 并删除。这验证归档可恢复，没有切换到旧系统启动，
也没有启动恢复出的数据库。用户随后明确决定退役旧恢复来源；三份旧密文及专用恢复
凭据、旧配置备份、旧编辑器副本、历史测试和构建缓存已按逐文件清单清理。
ESP 仅清理旧碎片和过时菜单备份，现用引导文件摘要保持不变。不再安排旧系统回退启动。
当前根／HOME 已为 `@`／`@home`；旧根及旧 HOME 已加密归档退役，旧 Linux 启动入口
已移除。当前数据、签名材料、运行环境和软件包不属于旧迁移缓存。

本机接续先核对私有检查点指定的活进程、启动 ID、任务状态和日志；不从 README
推断仍有授权或构建。保持单个 Portage 写入者和至少20GiB根分区余量，不自动关机。
当前已统一到 main；保留远端已有正文及 Windows 配置。完整报错复盘、退役决定及
新线程接续方法集中在博客正文；这里不维护逐轮日志。博客部署必须得到明确授权。
隐私匿名化已改写历史；其他机器（含 Windows）的旧克隆先保存自有改动和未推送提交，
优先在新目录重新克隆 main 后迁入自有变化，不直接合并新旧历史或重置未保存的工作。
