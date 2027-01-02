# Wild 0.11.0 正式版本与 musl 线程栈

本补丁组以正式发布归档导入 `sys-devel/wild-0.11.0`，用于 Phase 2 的
原生 musl／LLVM 隔离验证，并在 Phase 3 接入统一链接器策略。当前活动系统的
默认链接器尚未切换，不加入 world、不新增 overlay；mold 与 LLD 继续保留。

## 配方、Manifest 与应用

参考 Gentoo 现有 `wild-0.8.0`／`wild-9999` 配方，从上游正式 tag `0.11.0`
（commit `e856d81f6683cad80b9fe0ebf1a0c3c403c6fe11`）准备版本限定配方，
不使用浮动 live 版本。归档 `wild-0.11.0.tar.gz` 为 1,199,487 bytes，SHA512
`777181c4e56ed9bbd93e4f63053c90c9542723a2315633875efbb337c4efbadf9635262681c760cdc0ab5216e39ddae0874b183bfc79bec4a6d1eb08bab2dca6`，
BLAKE2B
`c2328e8a8f3e60900591692236a727d659edb9cd251e53d517b4ec264f09eedb68907e0033b6994ded89ba2b0fa8d296c12893e774a877e74222d64a9f24730c`。
配方沿用上游许可证 `|| ( Apache-2.0 MIT )`，保留正常 Portage 沙箱、签名库与
Manifest 完整性检查。

`repository/0001-add-wild-0.11.0-ebuild.patch` 定义 `EAPI=8`、
`LLVM_COMPAT=( {20..23} )`、`RUST_MIN_VER="1.99.0"`、
`IUSE="+lto mimalloc test"`。上游 `plugins` feature 才提供 LLVM LTO 插件支持，
因此配方把默认开启的 `lto` USE 映射到 `plugins`，而不是沿用旧版本可能不同的
feature 组合；其余 feature 为 `fork`、`wasm`、`zstd`，`mimalloc` 保持可选且默认
关闭。`RDEPEND` 仅为 `app-arch/zstd:=`，不引入额外全局依赖。

`repository/0002-add-wild-0.11.0-manifest.patch` 只增量合并本版本所需记录。
Cargo.lock 对应的 231 个 crates.io 依赖与上游校验值已逐项核对；相对仓库原有
Manifest 新增 150 条 DIST（149 个 crate 与 Wild 归档），保留其余 331 条旧版本
记录，合并后共 481 条。恢复脚本按归档文件名合并，同名冲突拒绝继续；不删除
上游其他版本记录。

从 `gentoo_setting/pc` 运行统一入口：

```sh
python3 scripts/restore-repository-patches.py
python3 scripts/restore-repository-patches.py --apply
```

工具先只读预检、备份；上游出现相同 0.11.0 配方时自动跳过 ebuild 导入，仅补齐
Manifest；上游出现不同实现时停止并报告。默认链接器保持不变时，先在已有 Gentoo
仓库部署上述补丁，再预演并安装：

```sh
emerge --pretend =sys-devel/wild-0.11.0
emerge --oneshot --usepkg=n =sys-devel/wild-0.11.0
```

`portage/package.accept_keywords/desktop` 使用精确测试关键字
`=sys-devel/wild-0.11.0 ~amd64`；`portage/package.env/desktop` 为本版本登记
`linker-lld`，由已验证的 LLD 引导链接 Wild 自身，不把 LLD 设为全局默认，也不把
Wild 或临时链接器配置扩散到其他包。

## 动态 musl 与 LLVMgold 适配

配方在 musl 下保持动态目标；`cargo.eclass` 为 Rust 目标追加
`-C target-feature=-crt-static` 并把 LDFLAGS 作为链接参数传入。正常 Portage
沙箱重建后的 `/usr/bin/wild` 为动态 PIE：

- ELF 解释器：`/lib/ld-musl-x86_64.so.1`。
- `NEEDED`：`libc.so`、`libzstd.so.1`、`libunwind.so.1`；没有 glibc。
- `dobin wild` 与 `dosym wild /usr/bin/ld.wild` 同时提供 `wild` 与
  `ld.wild` 入口，Clang 可直接使用 `-fuse-ld=wild`。
- 二进制含未定义符号 `dlopen`／`dlsym`；Clang 22 与 23 的 `-###` 分别传入
  `/usr/lib/llvm/22/bin/../lib/LLVMgold.so` 与
  `/usr/lib/llvm/23/bin/../lib/LLVMgold.so`，对应槽位文件均存在且由
  实际 ThinLTO／Full LTO 链接加载，未发生跨槽混用。

## musl 线程栈问题与修复

修复前仅检查 ELF 表面属性会遗漏问题：Wild 0.11.0 自身产物的
`PT_GNU_STACK` MemSiz 为 0。使用同一批 252 个对象链接 curl `libcurl.so` 时，
默认 fork 模式返回 0 却没有生成输出；强制 `-Wl,--no-fork` 则在 LLVM LTO 插件
工作线程路径触发 SIGSEGV（rc 134）。同对象由 mold／LLD 或临时 8MiB 栈副本链接
成功，与既有 [mold 的 musl 线程栈修复](../mold-musl-stack/) 根因一致：musl 默认
线程栈较小，而 LLVM LTO 插件工作线程可能深层递归。

配方在 `src_configure` 中仅对 `elibc_musl` 追加
`-Wl,-z,stack-size=8388608`，不设置全局 `ulimit`、不启用可执行栈。LLD 引导
重建后实测：

```text
GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x800000 RW  0
```

不仅依据该字段判断兼容性：使用重建后的系统 `/usr/bin/wild` 重新链接此前失败的
同一批 curl ThinLTO 对象（显式 `-Wl,--no-fork` 与 `--plugin-opt=jobs=2`）成功，
rc=0，耗时约 5.3 s，导出 100 个 `curl_*` 符号；重新构建完整 curl 8.23.0 时
libcurl 与 curl 均成功生成并可运行。111 项矩阵中 Clang 22／23 的 C、C++、
Rust ThinLTO／Full LTO／无 LTO 与多线程构建工具也全部通过。

## Phase 2 验收基线（2027-01-02）

- 正常 Portage 沙箱重建通过，`qcheck -P sys-devel/wild` 为 4/4；`wild --version`
  与 `ld.wild --version` 均为 `Wild 0.11.0 non-git-build (compatible with GNU linkers)`。
- 隔离矩阵 111/111：Clang 22／23；Wild／mold／LLD；C／C++／Rust；
  无 LTO／ThinLTO／Full LTO；多编译单元、静态归档、PIE、共享库、静态可执行文件；
  TLS、线程、C++ 异常、`dlopen`、符号版本、RELRO、`BIND_NOW`、RELR、Build ID、
  非可执行 GNU_STACK、`-Wl,-z,stack-size` 及 `--plugin-opt=jobs=2`；
  Make、Ninja、CMake、Meson、Xmake 构建均实际链接并通过运行检查，未把回退误记为
  Wild 成功。
- 隔离 Portage（正常 sandbox、userpriv、usersandbox，`--buildpkgonly --usepkg=n`）
  对 `app-text/tree-2.2.1` 与 `net-misc/curl-8.23.0-r1` 分别使用
  Wild／mold／LLD ThinLTO 环境构建通过且未安装到系统。二进制包 `.comment`
  分别确认实际链接器为 Wild 0.11.0、mold 2.42.1、LLD 23.1.6。
- 性能对照使用相同输入、Clang 23 与参数，仅作记录，不预设 Wild 更快：
  - 32 个 C++ TU 单次链接（3 次热缓存中位／2 次对象与输出 `DONTNEED` 冷条件中位）：
    ThinLTO：Wild 0.203／0.203 s，mold 0.212／0.209 s，LLD 0.209／0.190 s；
    RSS 约 63.2／62.9／77.8 MiB，产物 48,824／43,912／40,920 bytes。
    Full LTO：Wild 0.070／0.070 s，mold 0.075／0.079 s，LLD 0.074／0.065 s；
    RSS 约 63.2／63.2／75.0 MiB，产物 11,752／15,216／12,312 bytes。
  - curl 8.23.0 完整 configure+make，3 轮热文件系统单进程测量中位：
    Wild 总计 25.413 s（25.106–26.106）、mold 26.434 s（26.426–26.703）、
    LLD 24.984 s（24.264–25.550）；make 峰值进程树 RSS 约 667.5／606.8／597.1 MiB；
    `libcurl.so` 1,313,424／1,439,216／1,409,552 bytes，curl 382,080／405,272／397,240 bytes。
    三者 `curl --version` 均退出 0，完整构建并非 Wild 普遍更快或更省内存。
- 全局默认链接器未改动：`/etc/portage/make.conf` 仍为 `DEFAULT_LINKER=mold`、
  `LD=ld.mold`，基线哈希未变；mold 2.42.1、LLD 23.1.6／22.1.8、Xmake 3.1.3
  保持可用。Clang 23 的 `gentoo-linker.cfg` 仍为 `-fuse-ld=lld`，Clang 22 为
  `-fuse-ld=mold`，与 `make.conf` 的既有差异保持原样，留待 Phase 3 统一管理。

## Phase 3 策略整合（2027-01-02）

- `deploy-portage.py` 与 `configure-linker.sh` 共用 `linker_policy.py`，正式策略为
  `auto`／`wild`／`lld`；`mold` 仅保留为显式迁移恢复选项。auto 先验证 Wild，
  失败后只回退到已验证的 LLD，不自动回退 mold。
- 预检同时核对 `wild`／`ld.wild`、每个已安装 Clang 槽的动态 LTO 插件路径及槽位
  匹配，并以多编译单元 ThinLTO 程序验证编译、运行与产物实际链接器标识；Wild
  同时覆盖默认 fork 与 `-Wl,--no-fork`。
- 选中的策略统一渲染 `make.conf` 的 `DEFAULT_LINKER`／`LD`／`LDFLAGS` 与全部已发现
  槽位的 `/etc/clang/<major>/gentoo-linker.cfg`，保留现有注释；本地修改或未知活动
  选项会停止部署。部署使用备份、原子替换、回读验证和失败回滚。
- 8MiB 栈仍只由本配方在 musl 包构建时作用于 Wild 自身，没有全局 `ulimit`、
  `LD_PRELOAD` 或可执行栈。Phase 3 验证完成后活动默认仍保持不变，正式切换与 mold
  退役另行授权。

## 移除条件

上游默认产物提供等效的 8MiB 非可执行栈保证（或等价修复 LLVMgold 插件工作线程
栈）后，重新验证 GNU_STACK、curl ThinLTO 与 `--no-fork` 复现、隔离 Portage
构建，再撤回本配方补丁。Gentoo 官方仓库出现 0.11.0 正式配方时，恢复工具自动跳过
导入并继续核对 Manifest，不再需要本补丁组；若上游采用不同实现则先人工复核，
不得强打或降低校验。后续若进入默认链接器切换，另按专项阶段调整 package.env 与
全局链接器管理，不在本补丁组内擅自切换。
