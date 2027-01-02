# xmake：Portage 兼容优先入口与日常开发

初次验证基线为 GURU `dev-build/xmake-3.1.2`。现用 `3.1.3`，仍需同一探测补丁。源码归档由现有 Manifest 的大小、
SHA512 校验；Makefile 探测源文件 SHA256 为
`0be2dae53c0b398be6986cfd3c741ee898f6e20c66086154f48549e2d112908b`。
xmake 已在 world 中，无须通过上游
安装脚本或 xmake 自更新覆盖 Portage 管理的文件。

2027-01-02 PC 正式把用户态默认链接器切换为 Wild 0.11.0，并保留 LLD 回退；
xmake 兼容优先入口与 `--trybuild=make` 转接保持不变，已随最终编译矩阵用 Wild 复验。
mold 已从 PC 退役；下文的 mold 及内核链接试验记录保留为历史证据，不代表当前默认。

## 系统构建边界

xmake 是使用 `xmake.lua` 的构建系统，不是 Makefile 解释器，不能替换
`/usr/bin/make`、`gmake`，也不能直接把 Portage 的 `MAKE` 设为 xmake。
下文策略通过显式适配器保留 `emake` 的原行为；`MAKEOPTS` 仍按 GNU Make
语义使用。官方 [try-build 文档](https://xmake.io/guide/extras/trybuild-3rd-sourcecode.html)
说明第三方项目通过原来的构建工具执行；统一入口不等于移除后端。

2026-11-24 本机 `emerge --pretend --depclean dev-build/make dev-build/bmake
 dev-build/ninja dev-build/cmake dev-build/meson` 无卸载项。GNU Make 属于 profile
system，CMake 本体也使用它构建；BSD make 被 lowdown 构建依赖。Ninja、CMake、
Meson 由现有软件和 eclass 的构建链需要，均保留。不能只按运行时反向依赖判断
构建依赖，也不通过 `emerge --unmerge` 强制越过依赖检查。

不批量改写 CMake／Meson／autotools 项目的构建系统；如上游提供正式 xmake 支持，
可逐包验证配置、功能开关、生成代码、测试、安装清单及沙箱后切换。自行重写这些
行为会成为长期维护的另一套构建系统，不能作为通用兼容补丁自动推广。

## 自有项目模板

新项目的 `xmake.lua` 可从以下最小模板开始，另放置 `main.cpp`：

```lua
set_project("example")
set_languages("c++20")
set_toolchains("clang")
add_rules("mode.debug", "mode.release")
target("example")
    set_kind("binary")
    add_files("main.cpp")
    add_cxxflags("-stdlib=libc++", "-flto=thin")
    add_ldflags("-stdlib=libc++", "-flto=thin", "-fuse-ld=wild", "-Wl,--plugin-opt=jobs=2")
```

```sh
xmake f -c -m release --ccache=n
xmake -v
xmake run
xmake project -k compile_commands
```

最小 C++ 模板的初次验收基线为 Clang 22／libc++／musl，C++20 vector/accumulate
编译、ThinLTO＋mold 链接、执行结果和编译数据库生成通过；当前默认工具链已升到
LLVM 23.1.6，后续专项应重新确认所用编译器，不能把早期模板结果自动外推到全部项目。
Phase 3 后新项目模板使用 Wild；若目标机尚未安装 Wild 或显式选择 LLD 策略，把
`-fuse-ld=wild` 改为 `-fuse-ld=lld`。xmake 不会自动回退或静默切换链接器。
xmake 不自动等价继承 `/etc/portage/make.conf`，
故模板显式选择工具链和链接选项；不默认启用编译缓存，不为新机器硬编码本机 CPU。
这只是最小 C++ 项目验证，不代表 Qt、CUDA、全部 Portage 包已改用原生 xmake。

## Qt、CMake 与内核的实际边界

专项验收基线为 Qt 6.11.3，原生 xmake 控制台项目通过：`add_rules("qt.console")`、
`add_frameworks("QtCore")`，把含 `Q_OBJECT` 的头文件也加入 `add_files`，
xmake 直接调用 moc，编译生成代码并链接 QtCore；元对象类名与 QString 输出正确。
编译链接使用当时的 Clang／libc++／ThinLTO／mold。桌面后来升级到 Qt 6.12.1，
并未因此自动等同于重新执行过这项 Qt／xmake 专项验证。这证明该基线下的 Qt 应用
可以原生使用 xmake，不表示已将 Qt 框架或 SonicDE 自身的构建系统迁移。
[Qt 官方构建说明](https://doc.qt.io/qt-6/qt6-buildsystem.html)仍使用 CMake。

已有 CMake 项目可在自己的源码目录使用：

```sh
xmake f --trybuild=cmake --ccache=n --tryconfigs="-DCMAKE_CXX_COMPILER=clang++"
CMAKE_GENERATOR=Ninja xmake
```

本机最小 C++ 项目的配置、Ninja 构建与直接运行通过；环境变量仅作用于此命令。
不要只在 `--tryconfigs` 中传 `-G Ninja`：该版本 xmake 仍按默认 Makefiles 选择
执行器，造成 CMake 生成 Ninja 文件后却调用 make。转接还可能执行后端自己的
install 阶段，应审阅项目和输出目录，不能将任意第三方项目作为 root 运行。
CMake 会把编译器、链接器与 LTO 选项缓存在 `CMakeCache.txt`；切换全局链接器策略
后，对受影响包使用干净构建目录或清除缓存后重新配置，不能沿用旧的已缓存 linker。

现用 Linux 源码包含约三千份 Makefile，顶层直接检查 GNU Make >=4.0；
LLVM 编译器支持并不等于替换 Kbuild。已独立将 `scripts/basic/fixdep.c` 用原生
xmake 编译并用依赖文件样本运行通过（需要 `scripts/include` 的 xalloc.h），
没有替换内核源码树中的工具。这只覆盖一个宿主辅助工具，不是内核镜像或模块验收。
完整内核、NVIDIA 模块、签名和 initramfs 沿用已验收的联合构建链，
不为全 xmake 目标重写 Kconfig、递归构建、链接脚本和架构生成规则。

2026-12-22 在已安装 XanMod 7.3.8 的构建树副本中，以 Clang 23.1.6、
LLD 23.1.6 和 xmake 3.1.3 分别执行同一外部模块的 Kbuild：
GNU Make 直接调用、xmake 转发和禁用转发的回退均生成 `.ko`，vermagic
与目标内核一致。模块没有加载，也未替换系统文件。将 `LD=mold` 改为
2.42.1 时，ThinLTO 对象因缺少插件而链接失败；独立非 LTO 对象的
`SECTIONS` 链接脚本测试同样被 mold 拒绝，LLD 则通过。LLVMgold 插件
不能解决该链接脚本兼容问题。

因此当前内核默认保留 Clang／Kbuild／LLD 的 Portage 配方及内核例外。新机
依照 stage3 原生链路引导，可在安装完成后部署 xmake 转发策略。
完整内核转发需要验证完整镜像、模块、签名和真实启动；外部模块测试仅证明
兼容入口可行。

同日实际启动 7.3.10 后，以新内核构建树的独立副本再次进行外部模块测试。
通过 shell 执行跟踪核实启用策略时进入 `xmake lua`，禁用时直接调用
GNU Make；两条路径均生成与 7.3.10 匹配的 vermagic 并完成 clean。
测试模块没有加载或安装，现用内核仍为 Kbuild／LLVM／LLD 正式构建。

同日补充核验 xmake 3.1.3 的 `platform.linux.module` 原生规则：
它仍调用 GNU Make 构建探测模块以提取编译和链接参数，并在配置阶段
明确要求 GCC。使用已安装 7.3.8 构建树、`set_toolchains("clang")`
和 `LLVM=1` 的独立最小模块配置实际返回 `we must use gcc compiler!`
（退出码 255），未生成模块。不要为了扩大 xmake 覆盖率而引入 GCC
或绕过此检查。可参考 Android [Kleaf 的内核构建接口](https://android.googlesource.com/kernel/build/+/refs/heads/main-kernel/kleaf/docs/impl.md)，
由上层工具管理构建目标、底层仍执行 Kbuild。Linux 官方
[LLVM 构建文档](https://docs.kernel.org/kbuild/llvm.html)支持 Clang/LLD；
本机上述 mold 链接试验仍未通过，内核继续使用 LLD。
首次安装仍使用 stage3 原生入口，已装系统若继续试验 xmake，应从保持
Kbuild 语义的整体转发开始。当前 7.3.10 的安全更新继续使用已验证链路，
不在正在进行的 Portage 构建中切换执行器。

已为 XanMod 增加独立的实验选择器。工具齐全、没有 Portage 写入进程时，
从 PC 配置根预览并启用：

```sh
python3 scripts/configure-portage-xmake.py --kernel
python3 scripts/configure-portage-xmake.py --kernel --apply
```

以后 `emerge` 更新和 `emerge -e` 的源码阶段共用同一入口，内核的
`emake` 目标、LLVM 参数、Kconfig 及签名规则继续由 Gentoo 配方管理。
`--no-kernel --apply` 可单独恢复 XanMod 的原入口，普通软件继续使用转发。
工具或 Lua 运行时不可用时，在执行构建前自动回退至原后端；后端已经开始
执行的编译错误原样传给 Portage。这样可排除问题软件后重新执行，避免在
已部分执行安装或生成规则的工作目录中自动重复构建。

隔离配置验证了新机部署、启用、保留选择、恢复和删除，以及 Portage
实际解析 XanMod 与其余核心包的不同选择。默认 FIFO 和管道 jobserver
递归 Make、禁用转发、缺少 Lua 文件、Lua 初始化错误回退和单次失败退出
均通过。更新后的转发器使用 7.3.8／7.3.10 构建树副本生成并清理了外部模块，
vermagic 匹配。

2026-12-22 在独立目录完成一次整核试编。源码为 Linux 7.3.10 加同版
XanMod、Gentoo 与 CJKTTY 补丁，配置复制自现用内核，仅把模块签名私钥路径
指向临时测试目录。shell 执行跟踪确认最终目标实际调用
`/usr/bin/xmake lua .../backend.lua make -C ... all`，再由适配器执行
Kbuild；工具为 xmake 3.1.3、Clang 23.1.6+libcxx、LLD 23.1.6、ThinLTO，
未使用 mold。产物包含 `vmlinux`、`arch/x86/boot/bzImage`、`Module.symvers`
及 6,586 个模块，`modules.order` 与模块数一致。

Kbuild 在普通 `modules` 目标生成未签名的 `.ko`，而本配置的
`CONFIG_MODULE_SIG_ALL=y` 在 `modules_install` 阶段逐项签名。随后经同一
Xmake 入口在独立 `INSTALL_MOD_PATH` 执行 `modules_install`，退出码为 0：
6,586/6,586 个模块具有 vermagic 和签名尾部，`modules.dep` 包含 6,586 条，
签名使用临时测试证书而非生产密钥。一次性实验包装器的 `status.json` 最终
记为 `failed` 且错误字段为空，其校验源码未保存，不能据此把包装器结果
称作干净的全绿通过；内核构建产物、日志和隔离安装已独立核验。该实验
没有安装到真实系统、没有进行 Secure Boot 签名或 initramfs，更没有启动
验收，所以 `--kernel` 继续保持 opt-in，不为追求覆盖率切换内核默认后端。

## Makefile 探测补丁

原 `find_file("[mM]akefile", ...)` 在该版本的本机运行时没有匹配到已有文件，
继而询问生成 xmake.lua 或报 project not found。补丁按 GNU Make 的文件名优先级
显式探测 `GNUmakefile`、`makefile`、`Makefile`，不改变 Makefile 内容或 make 参数。

GURU 的原配方已有 `default`，无需修改配方或新增 overlay；只部署源码补丁到版本目录：

```sh
# 在本目录的上两级 PC 配置根执行；以下部署与安装命令需要 root。
install -Dm0644 patchsets/xmake-trybuild/source/0001-detect-makefile-names-explicitly.patch \
  /etc/portage/patches/dev-build/xmake-3.1.3/0001-detect-makefile-names-explicitly.patch
emerge --ask --usepkg=n --oneshot dev-build/xmake
```

官方归档源码的补丁严格应用／撤回检查通过。隔离运行时已验证三种文件名的构建及清理，日志显示实际调用 `make -j...`。
系统包已在正常 Portage 沙箱中重装，相同三种文件名构建／清理回归全部通过。对于现有 Makefile 项目，可运行
`xmake f --trybuild=make`，之后 `xmake`／`xmake clean`；GNU Make 后端必须保留。

新版本不自动匹配旧版本源码补丁目录，不锁定升级；源码不同而无法严格匹配则停止复核，不强行应用。
上游文件名探测已修复且回归通过后，删除本组及部署的旧版本补丁。

## 整机效率与空间

本机已启用 `buildpkg`／`binpkg-multi-instance`，默认增加 `--usepkg`，并显式保留
`--binpkg-respect-use=y --binpkg-changed-deps=y`。只复用本机 PKGDIR，不添加外部 binhost。
定向 xmake 重装预演实际选择本机二进制包；这项检查不等于全 world 重建已执行。

修改源码补丁、编译器、CPU 参数、LTO 或链接选项后，不能假定旧二进制包自动识别这些
变化，必须对目标包使用 `emerge --oneshot --usepkg=n ...` 重新构建；新补丁的安装示例
也显式禁用 binpkg 复用。二进制包不作为跨机器／ABI 通用缓存，谨慎清理仍需复用的包。

保留 `MAKEOPTS="-j13 -l13"`、Portage `--jobs=2 --load-average=13` 和 ThinLTO
链接内部 jobs=2。32 个逻辑 CPU、约32GiB内存不适合无差别拉满全部包并行度；
逐包调整前先观察峰值内存。成功安装后 Portage 构建临时目录为空。
没有启用 ccache／sccache，保持原有“不默认编译缓存”的选择。

原生最小 C++ 与 Qt 项目二次构建均不重写二进制，单次调用约0.15–0.17秒；
这是本机热增量样本，不是与 Make/Ninja 的受控性能比较，不能外推大型包加速比例。
`emerge -e` 本来会要求重装整个依赖闭包，不作为日常维护命令；一般维护先预演
`emerge --pretend --update --deep --newuse @world`，再按需执行。只有工具链／ABI
迁移等明确需要时才安排完整源码重建，并显式关闭二进制包复用。

## Portage 优先入口

常见 Make 和 Ninja 构建通过本地 Portage 配置使用 xmake 转发，GNU Make 和 Ninja
继续执行上游构建规则。这项配置不修改 Gentoo 主树、eclass、ebuild 或软件包的 USE。
与编译无关的阶段及绕过 PATH 的绝对路径调用由配方自行处理。

在 chroot 已有 Python 时，从 PC 配置目录运行：

```sh
python3 scripts/configure-portage-xmake.py
python3 scripts/configure-portage-xmake.py --apply
```

xmake 仍是可选项。新机没有 xmake 时，Ninja 保持原搜索路径，Make 转发器直接运行
GNU Make。引导阶段可以跳过部署。首次安装 xmake、重建 Portage 自身或未启用
实验选择器的内核更新，均使用原入口。有包自行选择其他后端时也保留该选择。

本地 bashrc 只在编译、测试和安装阶段启用 PATH 入口，兼容脚本保留命令参数和退出码。
若系统已有自定义 bashrc，部署脚本会停在预检，须先检查并合并其内容。带
jobserver 的递归 GNU Make 仍绕开 Lua 转发。出现构建错误时保留原始错误与日志。

移除策略使用 `python3 scripts/configure-portage-xmake.py --remove --apply`。
从旧版迁移时要单独撤销历史 Ninja eclass 补丁。先严格检查反向应用，若文件已经
是上游版本则跳过。无法确认旧补丁时须核对差异。历史补丁存于 Git，定位提交
`b489b1b`。正常仓库同步无需重放本地构建器的配置。

2026-11-26 已在标准 Portage 沙箱用本地配置完成 QtSerialPort 和 tree 的暂存
构建，分别核验 Ninja 和 GNU Make 的实际入口。旧 eclass 补丁已严格撤回。

全量复建按清单逐项核对，1353 项均完成合并。其中 774 项合并包的日志
可见 Make 或 Ninja 转发命令。该数字是日志可观察到的覆盖量，适配器就绪日志
不计入。原生 xmake 仅做过隔离试验。整机批次采用各包上游构建规则。

2026-12-18 已按 GURU Manifest 验证 3.1.3 原始归档，仍含原先的探测实现。
同一补丁严格应用与撤回、正常源码安装、2684/2684 文件检查及三种 Makefile
文件名的构建和清理均通过。新机部署目录随已验证版本更新，后续仍须逐版核对。
