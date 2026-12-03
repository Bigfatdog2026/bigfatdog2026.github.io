# Pages 发布与回滚

## 提交变更

PR 的 `Pages CI` 检查 Git 跟踪的静态文件和 `.github/pages-baseline.json` 是否逐字节匹配，同时验证站内链接、锚点和归档恢复。改动站点文件后，先暂存新增或删除的文件，再运行 `python3 .github/scripts/pages.py update-baseline`，把清单与内容一起提交。清单包含公开的 `README.md`，排除点文件和 `AGENTS.md`、`LICENSE`。

## 首次启用

1. 仓库管理员在 **Settings → General → Releases** 启用 **Enable release immutability**。
2. 为 `main` 建立分支规则，要求通过 PR 合并、通过 `Pages CI` 并阻止强推和删除。`github-pages` 环境只允许 `main` 部署。
3. 合并后在 **Settings → Pages** 将 **Source** 切为 **GitHub Actions**。在 **Actions → Pages → Run workflow** 选择 `main`，留空两个输入，生成首个可回滚版本。切换前线上由原有的分支发布流程提供服务。

此后合并到 `main` 会验证并上传产物，再串行部署。上线后逐文件复验，通过才在 Releases 发布 `pages-<运行ID>-<重试次数>`。每个快照有 `site.zip`、`baseline.json` 和 `deployment.json`。从 `deployment.json` 可查源提交、工作流提交、操作者、运行、校验结果和 SHA-256。失败记录在 Actions 和 Deployments，临时产物按 Actions 保留期清理。若上线通过但 Release 归档失败，修复设置后从 `main` 重跑或重新发起对应的回滚，直到生成不可变快照。

## 回滚

1. 在 Releases 选定已验证的 `pages-…` 标签，查看 `deployment.json` 确认目标。进入 **Actions → Pages → Run workflow**，选择 `main`，填写 `rollback_tag` 和 `reason`。原因会写入公开审计记录。
2. 工作流验证 Release 的签名、资产摘要、源提交中的基线和归档逐文件哈希，再重发该产物并复验线上。成功后会生成新快照，并在 `rollback_of` 中记录原标签。
3. 回滚只切换线上内容。若需要同步退回源码或工作流，用 `git revert` 开 PR，使 `main` 和基线一起恢复。后续 `main` 的正常发布会再次以最新源码为准。
