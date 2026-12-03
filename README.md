# 养蜂巢脾蜜检台 · cc-waxcomb-lab

蜂场摇蜜灌装抽检合规台（养蜂巢脾蜜检垂类）。

- 端口：**13600**
- 栈：Pyramid + Waitress；多 HTML 真翻页 + 底栏琥珀蜂蜡风
- 主链：蜂群册 → 采蜜班次 → 巢脾抽检 → 摇蜜落桶 → 水分折射 → 掺假筛查 → 灌装批 → 标签封存
- 登录：`dispatcher` / `waxcomb`（最高权限，登录页已预填）；`observer` / `waxcomb`（只读）

```powershell
cd claude-workspace/scripts
python _smoke_lab_access.py --dir ..\cc-waxcomb-lab --keep-up
```
