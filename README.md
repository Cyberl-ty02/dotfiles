# Dotfiles

本仓库使用 chezmoi 管理可跨机器复用的用户配置，并单独保存 Gentoo 系统策略。
仓库根目录是 Gentoo PC/WSL 的 chezmoi source；Windows 使用
`windows_setting/` 作为独立 source。

## 当前状态

- **Gentoo PC**：musl／LLVM／OpenRC，RSCode 为主力编辑器。
- **Gentoo WSL**：Clang/LLVM 为主并保留 GCC 回退，侧重 CLI 与开发。
- **Windows**：RSCode 为主力编辑器，VSCodium 已退役并仅保留显式回退路径。

## 文档入口

- [`AGENTS.md`](AGENTS.md)：维护约束、补丁规则与归档要求。
- [`gentoo_setting/README.md`](gentoo_setting/README.md)：Gentoo 配置边界与分阶段恢复。
- [`gentoo_setting/pc/README.md`](gentoo_setting/pc/README.md)：实体 PC 的 musl／LLVM／OpenRC 配置。
- [`gentoo_setting/wsl/README.md`](gentoo_setting/wsl/README.md)：WSL2 Gentoo 配置与部署。
- [`gentoo_setting/development_mirrors/README.md`](gentoo_setting/development_mirrors/README.md)：国内镜像与临时切回官方源。
- [`windows_setting/README.md`](windows_setting/README.md)：Windows 宿主配置、RSCode、Magpie 与 UniGetUI。
- [`vscodium/README.md`](vscodium/README.md)：RSCode／VSCodium 扩展清单、Flatpak 与回退说明。
- [`LICENSES/README.md`](LICENSES/README.md)：仓库许可范围。

## Gentoo

- `gentoo_setting/wsl/`：WSL2 Gentoo，以 Clang/LLVM 为主并保留 GCC 回退，侧重 CLI/开发与 WSLg。
- `gentoo_setting/pc/`：实体 PC Gentoo，默认 musl／OpenRC，使用 Clang/LLVM，并包含桌面、NVIDIA 与 Secure Boot 配置。
- `gentoo_setting/manifests/`：按角色拆分的可选软件清单，不会自动安装。
- `gentoo_setting/scripts/`：只做显式预览、部署和验证的小型辅助脚本。

配置边界、排除项和分阶段恢复流程见 `gentoo_setting/README.md`。

## 国内开发镜像

Portage 镜像按机器保存在各自的 `portage/` 目录；Cargo、Go、npm/pnpm、pip、
Pixi 与 uv 的用户级镜像由根目录 chezmoi source 直接管理。镜像说明和官方源
恢复方法见 `gentoo_setting/development_mirrors/README.md`。

## Windows

`windows_setting/` 保存 Windows 与 WSL 的宿主侧配置。Linux 与 Windows 均使用
同一份 Doom Emacs 私有配置；Windows 框架与生成状态留在 Emacs 默认的
`%APPDATA%\.emacs.d`，仓库只保存可迁移的个人配置和部署入口。

RSCode 的可迁移用户设置由各端 chezmoi source 部署；通用与平台扩展清单
集中在 `vscodium/`（目录名为兼容历史路径保留）。Gentoo PC 以 RSCode 为主力，
Windows 也已切换到 RSCode；VSCodium 已退役并仅保留回退说明，避免依赖编辑器内的
第三方 Settings Sync 插件。

## 其他配置

仓库根目录中的 `dot_*` 文件保存 Gentoo PC/WSL 共用的 Shell、Git 通用选项与
开发工具配置；`dot_config/doom/` 保存 PC、WSL、Windows 与 root 共用的 Doom
Emacs 私有配置。Git 身份、SSH 密钥和主机凭据不受管理。

Fcitx5 使用 `dot_config/fcitx5/profile`、`dot_config/fcitx5/config` 和
`private_dot_local/share/fcitx5/rime/default.custom.yaml` 管理输入法与简体明月拼音方案。
`config` 将左右 Shift 单击设为中英文临时切换键（250 ms），并保留 Ctrl+Space。
RSCode 1.151.0.6 的 GPUI 不向 WebView 转发单独修饰键，因此 Codex 对话框内暂用
Ctrl+Space 切换；Shift 在终端和其他 GTK/Qt 应用中继续有效。
Rime 0.31 的简体转换由 `zh_hans` 控制；旧配置若用 `simplification` 覆盖整个
`switches`，须在保留个人词库的前提下备份并移除该旧补丁后重新部署 Rime。
词库、构建缓存和其他机器状态不进入仓库。

用户级开发入口同样由根 chezmoi source 管理：`private_dot_local/bin/executable_lean`
与 `symlink_lake` 部署为 `~/.local/bin/lean` 和指向它的 `lake`，在用户级
`org.gnome.Sdk//50` Flatpak 运行时中隔离执行
`~/.local/share/lean-toolchains/lean-4.37.1-linux` 的官方 Lean 4.37.1；
`executable_chromium-svg-audit` 部署为 `~/.local/bin/chromium-svg-audit`，供博客
SVG 门禁通过用户级 `org.chromium.Chromium` 调用。仓库只保存启动封装，不包含工具链、
Flatpak 运行时、浏览器配置或临时 profile；安装与验证步骤见博客仓库的
`MAINTENANCE.md` 和 `proofs/README.md`。

先预览用户配置，不会写入 `$HOME`：

```sh
gentoo_setting/scripts/bootstrap-user.sh
```

确认差异后再交互式应用：

```sh
gentoo_setting/scripts/bootstrap-user.sh --apply
```

## License

The root [AGPL-3.0 license](LICENSE) remains the repository default. The
original personal configuration paths listed in
[LICENSES/README.md](LICENSES/README.md) are licensed instead under the
[MIT + NO CLAUDE License (MITNC-1.0)](LICENSES/MITNC-1.0.txt), SPDX
identifier `LicenseRef-MITNC-1.0`. Third-party patches, rEFInd icons, and other
files with their own notices remain under their respective licenses. Earlier
versions retain the permissions granted by their historical notices.
