# PC 兼容补丁索引

每个目录对应一个软件或明确版本。`repository/` 修改仓库里的 ebuild 元数据；
`source/` 修改解包后的上游源码。Portage 用户补丁不能补上缺失的 `DEPEND`，
因此这两层分开保存，不再维护一份完整本地 overlay/ebuild 副本。

| 补丁组 | 适用范围 | 当前状态 | 移除条件 |
| --- | --- | --- | --- |
| [Magpie 原生 GUI](magpie-native-0.1.7041/) | 0.1.7041 官方源码；Gentoo-Zh 本地配方 | musl 源码安装、文件校验、隔离 GUI 与真实 Codex 网关接管通过 | 上游提供适用于 musl 的同等源码配方，复查后撤回本地导入 |
| [Sonic 图像编辑](sonic-quick-image-editor/) | 0.7.0.1；SonicDE overlay `a5e6600f3dbd67b02ca61a095e036c8a908fe0cc` | 全新 musl 根使用配方补丁和用户源码补丁编译安装通过 | 配方声明 Highway，源码改用可用的 CMake 包 |
| [Sonic Terminal 窗口与绘制（归档）](sonic-terminal/) | 26.08.3 历史四补丁；26.12.0 上游替代 | 26.12.0 正常沙箱安装、448/448 文件、四组 ARGB 透明绘制通过 | 已从新机部署移除，历史由 Git 保留 |
| [Sonic 登录管理器](sonic-login-manager/) | 6.8.4 源码；POSIX 类型补丁为包级目录，securebits 补丁随 6.8.4 上下文适配 | 两份补丁严格应用检查通过；6.8.4 正常 Portage 沙箱构建、207/207 文件完整性通过，真实重新登录待验 | POSIX 类型定义；X11／elogind 桌面会话恢复 setuid 能力修正 |
| [Sonic Workspace 光标主题头文件](../portage/patches/sonicde-base/sonic-workspace-6.8.4/) | 6.8.4 源码基线；精确版本目录 | 严格应用检查、正常 Portage 沙箱构建安装及 6869/6869 文件完整性通过；真实重新登录待验 | 上游直接包含 `<vector>` 或等价声明，撤回后构建通过 |
| [Sonic Text Editor readtags](../portage/patches/sonicde-base/sonic-text-editor/) | 26.12.0.1；musl/Clang 严格 C 模式 | 严格应用检查、正常 Portage 沙箱完整构建安装及 2553/2553 文件完整性通过；编辑器交互待正常重开验收 | 上游改用直接可见的标准头声明、等价分配实现或不再需要 `strdup` 时移除 |
| [Telegram musl／libc++ 兼容](telegram-desktop/) | 7.4.7 musl 验收基线；包级用户补丁 | x32 标记、`<iterator>`、`<cstdlib>` 三项严格检查；整包结果见 PC 根记录 | 上游直接包含所需定义或等价实现，撤回后构建／沙箱通过 |
| [Intel VA-API 头文件](intel-media-driver/) | 26.3.5-r2 musl／Clang 23 复现基线；包级用户补丁 | 补齐 `errno` 声明；完整安装与硬件结果见 PC 根记录 | 上游直接包含 `<errno.h>` 或等价修复，撤回后构建／查询通过 |
| [ClamTk 翻译目录](clamtk-6.18/) | 6.18-r2 源码 | 独立应用/撤回、用户补丁重建和私有显示中文界面通过 | 程序显式绑定正确的 gettext 目录 |
| [KWayland 与 SonicDE ECM](kwayland-sonic-ecm/) | KWayland 6.7.6、SonicDE ECM 6.31.0 验收基线 | Manifest、补丁精确预检、CMake 配置及正常 Portage 沙箱安装通过 | 系统重新提供两个 Wayland 查找模块时自动跳过回退；上游接口修复并重建通过后删除 |
| [xmake 兼容优先入口](xmake-trybuild/) | Portage 本地配置 | Make 与 Ninja 转发保留后端，缺 xmake 时使用原工具 | 撤销本地策略，无需重放仓库补丁 |
| [lowdown 配置宏](lowdown-3.1.1/) | 3.1.1 源码 | 上游修复回补；应用/撤回及全新根沙箱编译安装通过 | 目标版本包含上游 cc78c692 |
| [ipset 导出表](ipset-7.24/) | 7.24-r1 源码 | 本地补丁；全新根沙箱编译安装及帮助命令通过 | 上游导出表不再要求不存在的符号 |
| [nftables 头文件顺序](nftables-1.1.7/) | 1.1.7 源码，启用 xtables | 本地补丁；全新根沙箱编译安装通过 | 上游解决 libc/UAPI Ethernet 定义的包含顺序 |
| [mold 的 musl 线程栈（归档）](mold-musl-stack/) | mold 2.42.1 配方验收基线，musl 条件分支 | PC 已切换 Wild 0.11.0 并卸载 mold，本组退出活动恢复流程；历史由 Git 保留 | 仅保留离线恢复与排错参考；恢复 mold 或上游提供等效栈保证时重新复核 |
| [Wild 0.11.0 正式配方与 musl 栈](wild-0.11.0/) | 上游 0.11.0 正式归档；LLD 引导构建 | 正常沙箱重建、111/111 隔离矩阵、Phase 3 策略整合与 Phase 4 活动切换通过；Portage curl 构建及 mold 退役后 Wild／LLD 回归通过；完整 world、Qt／Firefox／Thunderbird 尚未全面验收 | 上游配方已包含等效 musl 栈保证，复验后撤回本地导入；长期稳定性待后续维护周期观察 |
| [Neomacs musl 兼容](neomacs-aacf292/) | 上游 aacf292；Gentoo live 配方 | 保留 `source/` 两项 musl 编译与栈测量修复；2026-12-31 已删除被上游原生 SQLite／资源布局取代的两份仓库补丁 | 上游覆盖对应源码修复后，重新验收并删除剩余源码补丁 |
| [Dragonwell Standard 21 LTS](dragonwell-21.0.13/) | 21.0.13.0.13+9，amd64 musl；现有 Gentoo-Zh/Gentoo 仓库 | 原生安装及编译／中文检查通过；可选同版私有 glibc 构建也由该包管理，不注册第二个 VM，无原生 GCC/glibc | 上游提供等价 Standard musl 配方、Java 21 provider 与所需私有运行时后复验 |
| [Firefox ESR musl](firefox-153.7/) | 当前 Gentoo 原生 ESR 配方 | 历史配方导入与 `llvm-r1` 适配已删除；只保留动态生成的 musl Rust 构建脚本修复，153.9 完整源码构建通过 | 上游提供动态构建脚本或配方自带 wrapper，重建复验后删除 |
| [Thunderbird ESR 153.9](thunderbird-153.9/) | 现有 Gentoo ESR 配方；musl 条件分支 | 严格预检／幂等测试、正常沙箱完整源码构建、语言包及原生入口检查通过；GUI／账号待验收 | 上游提供等效动态 musl 构建脚本或配方自带 wrapper 并完成重建复验 |
| [FlClash 私有 glibc 前端](flclash-private-runtime/) | 0.9.7 单一配方补丁，现有 Gentoo-Zh；FDO 26.08／Standard 21 | 已移除 0.9.3 的保留配方和两份旧适配补丁；0.9.7 正常沙箱安装、385/385 文件检查及 `--check-runtime` 15 个 ELF 依赖检查通过，GUI 重启与 TUN 回归待完成 | 上游提供等价 musl 界面／配方及权限路线后复验 |
| [CUDA 数学调用、数据包与托管核心 SDK](cuda-13.4/) | CUDA 13.4 核心／Clang 数据层，独立 SDK venv 管理 CUDA13.0 Python 库 | 新内核 CUDA/NVML、NVCC/CMake/CTest/RDC、八项 PyTorch 数学及600秒有限负载通过；不等于长期生产或多 GPU 验收 | 官方支持本目标或已有等价包；按对应路线分别复验撤回 |

优先读取各组 README，再决定是否应用。CUDA 组保留原有零上下文补丁内容，不自动
推广到其他版本。NVIDIA 私有加载器／核心库已按现有仓库补丁正常安装并通过普通用户 GPU 检查；完整显示会话仍待验收。

当前仍在使用的补丁系列从 `0001` 连续编号；删除被上游等价实现取代的旧补丁后，
同步重排文件编号和恢复脚本引用。NVIDIA 的 `0000` 是仅在整版被上游删除时才应用
的保留配方前置步骤，因此保留这一编号。

上游同步后先检查本地 `git diff`、目标配方及源码，再检查补丁是否已合入或失效。
不通过降低 patch 校验、强制覆盖或忽略失败维持旧补丁。修改仓库 ebuild 后，后续
`emerge --sync` 可能清除本地差异，需要重新检查；本目录不安装自动重放钩子。

这里保存可审核的基线补丁与应用条件，不保存实验根、私有配方快照或临时运行报告。
musl 已为默认 PC 方案；真实会话、硬件与业务操作的验收边界见 PC 根 README。
直接位于 `portage/patches/` 的源码补丁随配置部署，其对应补丁组只维护说明，不再复制一份源码差异。

[NVIDIA 620.70.06 模块、GSP 与私有核心用户态](nvidia-620.70.06/)分别针对已有 Gentoo／Gentoo-Zh：
五模块公钥验签、四固件载荷校验、私有前缀 EGL/CUDA/NVML 及可选 DDX/GLX 正常安装通过；
新内核已真机启动，XLibre 桌面与日常使用已人工确认。PRIME、外接显示、休眠等具体场景
仍按需要验证；无 GPU dummy 会话结果不代替这些测试。

## 随上游升级维护

目录名、固定提交和精确安装命令记录已验收基线，不表示日常配置必须一直停在该版本。
普通关键词／许可／USE 尽量跟随包或 slot；真正只影响旧代码的例外采用受影响范围。
新发布归档仍需新的 Manifest 校验值，不能把固定 URL 改成未经校验的 latest。

在目标仓库或已解包源码目录内，可对每份补丁依次运行（默认只检查）：

```bash
python3 scripts/apply-patch-if-needed.py --root /path/to/source --patch /path/to/fix.patch
python3 scripts/apply-patch-if-needed.py --root /path/to/source --patch /path/to/fix.patch --apply
```

后续补丁会修改前一份涉及的文件时，用多个 `--patch` 按顺序检查完整组：

```bash
python3 scripts/apply-patch-if-needed.py --root /path/to/source \
    --patch /path/to/0001.patch --patch /path/to/0002.patch --apply
```

工具先在临时副本反向识别完整已应用状态，再预检需要的正向差异，最后一次性
应用最终差异。可补齐已应用的前缀；第二份不兼容时不会向真实目标写入第一份。
FlClash、Dragonwell 同仓库的 `0001`／`0003` 已通过完整、部分、
重复及不兼容状态验证；候选根原生 Python 也已验证完整组重复时跳过。
不同仓库的补丁必须分别执行；涉及重命名／符号链接的组停止并要求单独复核。

命令从实验目录执行。检查通过才应用；反向检查通过表示相同修改已经存在，自动跳过。
正反检查都不通过时返回 2、保持文件不变，要求复核上游，绝不强打或忽略失败。
上游采用了不同的等效实现时，需要按各组移除条件人工验证，不能仅凭补丁冲突宣称
已经修复。先前零上下文补丁须按原组说明复核，本工具不会放宽 git apply 校验。

这是升级前检查入口，不是已经接入所有 ebuild 的自动更新器；Portage 原有用户补丁
仍按部署目录匹配版本。同步仓库后逐组检查、部署需要的补丁，再预演和构建。
修改源码补丁或编译／链接选项后，对受影响包显式使用 `--usepkg=n` 重建，
避免复用未包含新修复的旧二进制包；默认二进制复用不代替源码补丁验收。
内核／模块／GSP 的配套版本、签名权限与 Dragonwell Standard 21 策略继续单独管理。


## 同步后恢复仓库配方

2026-11-19 真机复查发现，当前独立仓库已同步到新提交，本地配方补丁未恢复；
安装 VDB 仍在，不能据此认为更新与新机重装路径完整。历史构建提交和当前核验 HEAD
分别保存在 `portage/repository-baseline.tsv`，不回退整仓库或给软件增加永久版本锁。

从实验目录执行：

```sh
python3 scripts/restore-repository-patches.py
# 全部仓库预检通过、审核修改范围后，root/chroot 中显式写入：
python3 scripts/restore-repository-patches.py --apply
emerge --pretend --update --deep --newuse --autounmask=n @world
```

该入口在写入任何仓库前先检查全部有序补丁组；已包含则跳过，不兼容则停止。
Manifest 的 DIST 条目按归档文件名合并，保留同步后新增的上游版本；已有同名
归档必须具有相同大小与完整哈希，冲突即停止。这里只对经过校验的 Manifest
记录作结构化合并，源码／ebuild 补丁仍完整检查上下文，不启用模糊应用。
FlClash 已删去 0.9.3 基线保留与两份旧适配补丁，当前由单一 0.9.7 私有运行时
补丁管理；Bun 已于 2026-12-26 退役，对应 musl 补丁组、Portage 门槛与私有
运行库已从现行配置移除，历史补丁保留在 Git 记录中。Firefox 已删去历史配方导入
与 `llvm-r1` 适配，只保留面向当前 ESR 的动态 musl wrapper；同版 NVIDIA revision
仅适配路径，具体门槛见各补丁组说明。
它不同步仓库、安装包、启动服务或修改签名材料。新机 chroot 使用相同路径，也可通过
`--repos-root` 指定源码仓库根。Neomacs 的两个旧仓库补丁已从当前树删除，
`source/` 补丁仍由 Portage 解包时校验；live 源码变化可能使其失效，届时停止复核，
不自动锁回旧提交。未安装且无调用者的 gcompat 配方草案与对应关键词／unmask 门槛
也已从当前树移除。

恢复仓库配方时，应用子进程使用 `umask 022`，确保新增或重写的公开 ebuild 和目录
可由 Portage 的普通构建用户读取。调用者自己的私有备份权限保持不变。
升级预演必须同时检查日志中的错误，不能只依据退出码；配方不可读时，Portage
可能仍返回 0 并给出不完整计划。不要通过关闭 userpriv 或沙箱绕过此类权限问题。
