# Firefox ESR：musl Rust 构建脚本修复

Gentoo 主仓库现在原生提供 Firefox ESR 配方，并使用 `llvm-r2`。历史上用于导入
153.7 配方／Manifest 和恢复 `llvm-r1` 的两份仓库补丁已经删除；需要追溯原始
证据时从 Git 历史读取，不在当前树或新机部署中重放。

当前只保留一份动态适配的仓库补丁：

```text
repository/0001-musl-rust-build-scripts-dlopen.patch
```

补丁针对实际存在的每个 `MOZ_ESR=yes` 配方生成路径适配，只替换配方文件名，
源码上下文仍由 `git apply` 严格检查。共享 wrapper 只添加一次，支持重复执行；
任一配方不兼容时整个仓库补丁组停止，不部分写入。

上游 rust-bin 默认生成静态 musl 构建脚本，构建脚本无法 `dlopen(libclang)`。
仅设置 target `RUSTFLAGS` 不会覆盖 Cargo `--target` 下的宿主构建脚本，因此配方
在临时目录建立 rustc wrapper，对宿主和目标编译均追加
`-C target-feature=-crt-static`，不修改全局 Rust、libc 或 GCC 配置。已有
`RUSTC_WRAPPER` 时明确停止，需先核对组合方式；不启用 ccache。

统一入口先恢复仓库补丁，再预演和构建：

```sh
python3 gentoo_setting/pc/scripts/restore-repository-patches.py
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --apply
emerge --pretend --verbose --update --deep --newuse --autounmask=n @world
```

验证记录：

- 2026-11-30：默认静态探针复现 `dlopen(libclang)` 失败，动态探针成功；离线 Cargo
  显式 `--target=x86_64-unknown-linux-musl` 的真实宿主 `build.rs` 也通过。
- 2026-12-11：Firefox ESR 153.9.0 在正常 Portage UID 250 沙箱中，由
  Clang/LLD/LLVM 22、Rust 1.98.1、ThinLTO 和 mold 从源码构建安装；中文语言包、
  `firefox --version`、VDB、保留库和 world 预演通过。独立无头截图因软件合成器
  等待超时，未据此宣称 GPU、输入法、旧 profile 或 Widevine DRM 已验收。
- 后续 ESR 更新仍由同一入口为实际配方生成路径适配。版本更新后需重新预演和
  源码构建；不把旧版本的预演当作新版本已安装或已运行验收。

移除条件：上游 musl 构建脚本默认动态加载 libclang，或配方原生提供等价 wrapper，
并经完整源码构建、安装和运行检查后，可删除这一份补丁及恢复脚本调用。不要为
保留历史版本而固定 ESR 版本或降低补丁校验。
