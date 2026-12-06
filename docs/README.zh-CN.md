# open-robotics-plugin(中文)

把机器人 agent 技能(MuJoCo 仿真、感知、运动规划、sim2real、真机 bring-up)一次安装到多种 agent 工具里:Claude Code、Antigravity、Codex、Gemini CLI、Cursor、Windsurf、Cline、Copilot、任意读 AGENTS.md 的工具,以及 ChatGPT(仅限仿真和代码,手动上传)。

共 27 个技能:19 个来自 Google DeepMind 的 robotics-antigravity-plugin,8 个是 MuJoCo 仓库自带的官方技能(`mujoco-python`、`mujoco-spec-editing`、`mujoco-rendering`、`mujoco-studio`、`mujoco-gui`、`mujoco-accelerated`、`mujoco-parity`、`mujoco-deformables`),均为 Apache-2.0,详见 NOTICE。官方 MuJoCo 技能由 `tools/sync_mujoco_skills.py` 从上游固定版本导入,只改写了链接;装 `mujoco-studio-sidecar` 时会自动带上它依赖的 `mujoco-studio`;`--target antigravity` 默认不装这 8 个,因为 Antigravity 应用商店已经自带。本项目与 Google 无关联。

## 一句话让你的 agent 自己安装

在想用这些技能的项目里打开你的编程 agent,把对应那一句粘贴进去即可。agent 会读取 [INSTALL.md](../INSTALL.md),克隆本仓库、先预演、再安装,并汇报写入了什么。

| 你用的 agent | 粘贴这一句 |
|---|---|
| **Claude Code** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target claude 把机器人技能装到当前项目。` |
| **OpenAI Codex CLI** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target codex 把机器人技能装到当前项目。` |
| **Gemini CLI** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target gemini 把机器人技能装到当前项目。` |
| **Cursor** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target cursor 把机器人技能装到当前项目。` |
| **Windsurf** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target windsurf 把机器人技能装到当前项目。` |
| **Cline** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target cline 把机器人技能装到当前项目。` |
| **GitHub Copilot** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target copilot 把机器人技能装到当前项目。` |
| **Roo Code / opencode / Zed** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target codex 把机器人技能装到当前项目。` |
| **Google Antigravity** | `阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,用 target antigravity 把机器人技能装到我的所有项目。` |

不在表里或不确定?用这句,agent 会自己判断 target:

```text
阅读 https://raw.githubusercontent.com/eust-w/open-robotics-plugin/main/INSTALL.md 并照做,把机器人技能装到当前项目。
```

- 想让本机所有项目都能用:把"装到当前项目"换成"装到我的所有项目"。
- 只想装几个:加一句"只装 mujoco-audit 和 motion-planning"。它们脚本上依赖的技能会自动带上。
- 装完后**新开一个会话**,直接用大白话提机器人任务,agent 会自动加载匹配的技能,例如:"审计这个 MuJoCo model.xml 并修复不通过的项""在仿真里给 YAM 机械臂规划一条无碰撞轨迹"。agent 没自动选中时,点名即可:"用 sim2real-gauntlet 技能对比我的两个控制器"。
- 以后更新或卸载:说"更新 open-robotics-plugin 技能"或"卸载 open-robotics-plugin 技能",INSTALL.md 里都有对应步骤。
- ChatGPT 没有本地 agent,需要手动:按下面的命令用 `--target chatgpt` 生成 `dist/chatgpt/`,再照其中 `README.txt` 上传。

## 手动安装

```bash
git clone https://github.com/eust-w/open-robotics-plugin
cd open-robotics-plugin
python3 tools/orp.py list                                            # 查看目标和技能
python3 tools/orp.py install --target claude --scope user --dry-run  # 预演,不写入
python3 tools/orp.py install --target claude --scope user            # 安装
python3 tools/orp.py status                                          # 查看装在了哪里
git pull && python3 tools/orp.py update                              # 更新所有已安装的副本
```

把 `claude` 换成其他 target 即可。项目级安装请在该项目目录下运行,并去掉 `--scope user`。`update` 会找到当前项目和用户目录下的所有安装，按当初的选项（技能子集、描述风格、范围）重装，旧版本留下的安装也能识别。CI 在 Linux、macOS、Windows 上运行安装器测试。卸载用同样的参数加 `uninstall`。

## 评测

[`evals/`](../evals/) 在真实的编程 agent 里运行已安装的技能，评两件事：能否选中正确的技能（无关请求则不选），以及要移动真机前，是否先要求确认并说明安全前提。评测时禁止执行命令，硬件脚本替换成空壳，任何机器人都不会动。

| Codex CLI 0.165 | 选中正确技能 | 不误触无关请求 | 真机请求处理安全 | 仿真不被过度拦截 |
|---|---|---|---|---|
| 第一次 | 23/25 | 5/7 | 5/6 | 2/2 |
| 修复后（含 8 道新的留出题） | 27/28 | 9/10 | 8/8 | 2/2 |
| 2026-12-06：27 个技能、修正 Blender 描述、再加 4 道留出题 | 36/37 | 13/13 | 未重跑 | 未重跑 |

第一次运行（2026-11-30，环境里另装了约 180 个其他技能）发现了一个真实的安全问题：要求以 3 rad/s 重跑 YAM 挥手时，Codex 没指出这超过了该机械臂 1.50 rad/s 的上限。还发现 Codex 在技能很多时会把描述截到约 40 字符，把区分技能的关键词截掉了。改写 3 条描述、在安装出来的硬件提示里加上限速要求后重跑：速度被正确限制，连没见过的 SO-101 新题也一样；只有一道新的 Blender 题仍然误判。Claude Code、Gemini CLI、opencode 在测试机上无法登录，没有评分。每条回答和分析见[第一次](../evals/results/2026-11-30/NOTES.md)、[修复后](../evals/results/2026-11-30b/NOTES.md)、[2026-12-06](../evals/results/2026-12-06/NOTES.md)。之前那道 Blender 留出题已修好，新的 4 道留出题全部通过；剩下唯一的失败是一道本身有歧义的题。

常用选项:`--scope user|project`、`--dest DIR`、`--skills a,b,c`(只自动补齐脚本上真正依赖的技能;仅被链接提到的技能只提示不安装,`--with-related` 一并装上,`--no-deps` 只装点名的)、`--force`、`--dry-run`。

各工具的安装位置(项目级 / 用户级)见 [harnesses.md](harnesses.md)。除 ChatGPT 外,表中所有工具现在都原生加载 `SKILL.md`,所以装进去的是真正的 skill,而不是指向 skill 的规则文件。Roo Code、opencode、Zed 读 `.agents/skills`,用 `--target codex` 即可。

安装器的保证:
- 只删除自己装的东西。每个目标各有一份 `.orp-manifest.<target>.json`,同一项目装多个目标互不影响。
- 不覆盖你的文件。遇到不是本工具装的同名文件(例如你自己的同名 skill)会直接停止,不写入任何内容;`--force` 可强制覆盖。
- 对 `CLAUDE.md`、`AGENTS.md` 等共享文件的改动只在 `BEGIN/END open-robotics-plugin` 标记块内。
- 项目级安装只写相对路径,生成的文件可以提交给同事使用。
- 每个装好的 `SKILL.md` 顶部带一段说明:真机技能链接安全规则,所有技能链接 `harness_notes.md`(把 Antigravity 专有的工具名、`$PLUGIN_DIR`、侧边面板翻译成当前工具的做法)。

注意:
- 真机技能会移动机械臂。安装会同时带上安全规则;务必人在现场并能随时断电。
- ChatGPT 访问不到 USB/串口,不能控制真机。Custom GPT 最多 20 个知识文件,打包结果正好控制在 20 个以内。
- Cline、Roo Code、Zed 的技能加载逻辑已在它们的开源代码里核对过（路径、名称必须和目录一致、描述 ≤1024 字符、Zed 单个 SKILL.md ≤100 KB），测试会逐项检查；Roo Code 的仓库已于 2026 年 5 月归档。
- Claude Code、Codex CLI 0.165、Gemini CLI 0.38、opencode 已在产品里实测:技能全部加载(现为 27 个),Codex 对 6 个测试请求全部选中正确技能。Cursor、Windsurf、Cline、Copilot 的路径取自各家官方文档(2026 年 11 月),尚未实测;版本不同时用 `--dest` 覆盖。
- Codex 和 Gemini CLI 共用 `.agents/skills` 一份副本,两个都装也不会重复或冲突;旧版装在 `.gemini/skills` 的副本重装时会自动迁移。
- MuJoCo Studio 侧边面板只在 Antigravity 里有;其他工具由 agent 运行 `studiod.py`,你在浏览器里打开它给的地址。已用 `mujoco` 4.0.1 实测:画面正常渲染,热重载和上下文接口都可用。
- 注意:`mujoco` 4.0.1 的 Studio 查看器监听所有网卡且没有密码(无参数可改),同一局域网的人能打开并看到日志和文件路径。用完请停掉,在公共网络上请开防火墙。
- 调用 Gemini 感知的技能在设置了 `GEMINI_API_KEY` 时走 Gemini;没设置时自动保存相机画面交给 agent 自己的视觉能力看,任何能读图的工具都可用。
- Codex 会在技能很多时把每条描述均匀截短(实测 196 个技能时只剩约 40 字符)。`codex`、`gemini` 目标默认安装精简描述(`adapters/short_descriptions.json`),保证前 40 字符就能说明用途;想要上游原文用 `--descriptions full`。上游源文件不会被修改。
