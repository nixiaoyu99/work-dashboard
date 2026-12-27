# 工作站 GitHub 自动升级（MVP）

## 规则
- 仅拉取用户确认发布后的 `https://github.com/nixiaoyu99/work-dashboard.git` 的 main；开发、预览版本不进入 main。
- 由 IT 在公司服务器一次性安装，每天北京时间 03:00 检查一次。无需开放新公网端口，无需 GitHub 写权限。
- 自动升级只用于向后兼容的代码/静态资源版本。数据库结构破坏性变更、权限配置、服务器环境变更须单独人工评审，不放入自动发布流程。
- 不接触 CRM 数据源、用户密码、私有账号包、现有 Nginx 配置和工作站数据目录。不会修改或重新初始化数据目录；服务自身的正常启动逻辑保持原样。
- 检查前序版本、干净工作树、版本单向前进、静态资源与必要模块、当前服务健康、实际数据库位置；任一失败不部署。校验 SQLite 在线备份；代码升级后重启当前服务并检查本机 /health。失败自动回滚**代码**并重启旧版本（绝不自动覆盖实时数据库）；相同失败版本停止自动重试。
- 如果机器异常关机/进程被杀导致状态 updating，暂停后续自动升级，管理员先核查当前版本及服务、按下文恢复。

## 1. 一次性前提
服务器原部署目录 `/apps/work`；服务 `shixu-work.service`；本地后端 `127.0.0.1:18083`；数据库必须位于 Git 工作目录之外（现有建议为 `/var/lib/shixu-work`）。CRM 同服务器不影响本机制。实际部署与这些配置不一致时请先与工作站维护人核对，不直接执行。

在生产服务器确认原数据、账号、服务与预览版本正确，再核验：
```sh
sudo git -C /apps/work remote get-url origin
sudo git -C /apps/work branch --show-current
sudo git -C /apps/work status --short
curl -fsS http://127.0.0.1:18083/health
```
期望 origin 是上述 URL、分支 main、工作树干净，`health` 返回 `{"ok":true}`。Git 目录及代码由 root 或受控管理员维护，不可由网站服务用户写入。数据必须保留在独立目录，不能放入 Git 或公用网页目录。

如果原来是 ZIP 部署、不是 Git 工作树：**不要在现有生产目录执行 git init、git reset 或覆盖原文件**。请 IT 在独立目录克隆批准版本，核对当前生产版本、服务运行路径和外置数据库，备份原代码后，在批准的维护窗口做一次源码目录切换，保持 `/apps/work` 路径及数据目录不变，重启并核对原有数据和登录。失败立即切回原代码。随后执行下面的一次安装。若服务器无法访问 GitHub，先解决服务器自己的出站访问；不要放开数据库公网权限。

## 2. 安装（一次）
以下文件来自用户批准的升级包，先检查文件和 SHA-256。假设已解压到 `/tmp/shixu-work-upgrade`：
```sh
cd /tmp/shixu-work-upgrade
sudo install -m 0755 update_workstation.py /usr/local/sbin/shixu-work-update
sudo install -m 0644 shixu-work-update.service /etc/systemd/system/
sudo install -m 0644 shixu-work-update.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo /usr/local/sbin/shixu-work-update check
```
检查返回 available 或 unchanged 后，可先执行一次手工升级、复核后启用每日北京时间 03:00 定时：
```sh
sudo /usr/local/sbin/shixu-work-update apply
sudo /usr/local/sbin/shixu-work-update status
curl -fsS http://127.0.0.1:18083/health
sudo systemctl enable --now shixu-work-update.timer
sudo systemctl list-timers shixu-work-update.timer
```
人工验收：原授权管理员和同事可以登录，原任务、销售目标/完成率、已有数据无丢失；反馈给维护人当前 Git commit、check/apply/status 结果和定时任务状态，不提供凭据。没有新版本时不会重启。后续维护人在原站预览经负责人确认后发布 GitHub main 即可，服务器自动检查；禁止在 main 提交私有数据。

## 3. 检查、关闭、回退
```sh
sudo /usr/local/sbin/shixu-work-update status
sudo journalctl -u shixu-work-update.service -n 30 --no-pager
sudo systemctl disable --now shixu-work-update.timer
```
- 上次同版本自动回退后，检查日志，修复发布版本或经 IT 确认后 `sudo /usr/local/sbin/shixu-work-update apply --retry-failed`。
- 状态为 updating 或服务回退失败：先暂停计时器，核对状态文件中的 previous / candidate 和当前 HEAD。由 IT 在维护窗口恢复之前已核实的 commit 并重启、验证，不要自动清除状态或覆盖数据库。恢复健康后由 IT 归档状态文件并重新启用计时器。
- 版本升级前的 SQLite 一致性备份位于管理员专用 `/var/lib/shixu-work-updater/pre-upgrade.sqlite3`（只在服务器上，下一次升级前替换）。不能在运行中的服务器覆盖原库；仅发生独立的数据故障时，由 IT 按备份恢复流程评估是否需要恢复。旧版本本身若依赖新增结构，必须人工处理。
- 千万不要把凭据、CRM记录、真实销售数据、身份名册、数据库或备份提交公开 GitHub。
