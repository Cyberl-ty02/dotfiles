# Thunderbird 153.9 ESR：musl Rust 构建脚本修复

**状态：正常 Portage UID 250 沙箱由 musl／Clang 22、Rust 1.98.1、
ThinLTO 和 mold 完整构建并安装通过；`thunderbird` 与
`thunderbird-l10n` 均为 153.9.0，原生命令入口、桌面文件及现有配置档可见性
已验证。GUI、账号登录、收发邮件与音视频交互尚未验收。**

## 问题与补丁

Thunderbird 的 Rust `pkcs11-bindings` 构建脚本在 musl 沙箱中调用项目自带的
静态 rustc 工具链，`bindgen` 动态加载 `libclang.so` 时失败：

```text
Unable to find libclang: ... could not be opened: Dynamic loading not supported
```

仅向目标架构传 `RUSTFLAGS` 不能覆盖 Cargo `--target` 下的宿主构建脚本；
Firefox ESR 配方已有同类动态 musl rustc wrapper，但 Thunderbird 配方尚未包含。

`repository/0001-musl-rust-build-scripts-dlopen.patch` 只修改现有 ESR 的
`src_configure()`：

- 在 `elibc_musl` 时把 `RUSTC_WRAPPER` 指向随配方安装的
  `thunderbird-musl-rustc-wrapper`，若已有非空 `RUSTC_WRAPPER` 则明确停止。
- wrapper 保留 Cargo 传入的全部参数，追加 `-C target-feature=-crt-static`，
  使宿主构建脚本与目标编译均改用可动态加载 `libclang` 的 musl 链接方式。
- 不修改全局 Rust、libc、Portage 沙箱或系统编译器配置。

`scripts/restore-repository-patches.py` 中的 `thunderbird_patches()` 会匹配
仓库内所有含 `MOZ_ESR=yes` 的 Thunderbird 配方：对每份配方只替换补丁头中的
ebuild 文件名，保留完整上下文校验；共享 wrapper 只添加一次。任一配方不兼容时，
整组补丁在写入前停止，不部分应用。当前仓库只匹配 153.9.0 ESR；162.0 不是 ESR，
不会被改写。

## 验证

2026-12-26 在当前 Gentoo 基线（`gentoo` 提交
`d88c8ba104c07929e1f3d1b75f9b62767629b521`）上完成：

- 仓库补丁严格预检通过，实际仓库已应用；重复检查保持幂等。
- `python3 -m unittest discover -s gentoo_setting/scripts/tests -p 'test_*.py'`
  22 项通过，覆盖所有 ESR 配方应用、重复执行与不兼容配方不部分写入。
- 正常 Portage 沙箱从源码完整编译 `thunderbird-153.9.0`，构建命令实际使用
  Clang 22、Rust 1.98.1、ThinLTO 与 mold；`RUSTC_WRAPPER` 使宿主脚本参数包含
  `-C target-feature=-crt-static`，此前 `libclang` 失败不再出现。
  ebuild 的 mold+ThinLTO `ulimit -n` 提示为非致命提示，构建与安装完成。
- `qlist -ICv` 显示 `mail-client/thunderbird-153.9.0` 与
  `mail-client/thunderbird-l10n-153.9.0`；`qcheck -P` 分别检查 93/93 与 5/5
  个包文件均通过。
- 普通用户执行 `thunderbird --version` 输出 `Mozilla Thunderbird 153.9.0esr`；
  `/usr/share/applications/thunderbird-esr.desktop` 存在且 `Exec=thunderbird %u`。
  现有 `~/.thunderbird/profiles.ini` 与 `zi478dtm.default-esr` 配置档保持原位，
  未迁移或重建个人邮件数据。

旧 Flatpak Thunderbird 的用户级桌面入口和 MIME 关联已迁移到原生
`thunderbird-esr.desktop`，备份保存在
`~/.local/state/thunderbird-native-migration-20261226/`。旧的
`userapp-Thunderbird-*.desktop` 启动器只包含 Flatpak 启动命令，已按内容核对后
移除；桌面上的 `org.mozilla.thunderbird_esr.desktop` 链接改为指向原生入口。
系统级 Flatpak `org.mozilla.thunderbird_esr` 已卸载；`freedesktop-sdk-25.08`
仍被 Wemeet 使用而保留。不要删除 `~/.thunderbird` 配置档来“清理” Flatpak 残留。

## 移除条件

上游 Gentoo／Thunderbird 配方已经为 musl 构建脚本提供等效动态链接，或确认
rust-bin 构建脚本不再静态链接且能加载 `libclang` 时，先完整重建并验证
`pkcs11-bindings` 与运行入口，再删除本目录并从 `restore-repository-patches.py`
移除 `thunderbird_patches()` 调用。升级到新 ESR 时先读取上游配方并检查补丁是否
仍适用；不强制应用、不放宽补丁上下文，也不把旧固定版本导入到更新配方。
