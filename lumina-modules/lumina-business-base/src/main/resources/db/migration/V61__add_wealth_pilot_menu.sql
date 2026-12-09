-- 持久化变更说明书
-- 变更: 注册 Wealth Pilot 应用的唯一菜单及访问权限。
-- 回滚: 删除对应角色授权后，按 permission_code 删除该菜单。
-- 影响: 不自动给既有角色授权。

INSERT IGNORE INTO lumina_permission
    (parent_id, permission_code, permission_name, permission_type, path, icon)
VALUES (0, 'wealth:app:access', 'Wealth Pilot', 1, '/apps/wealth-pilot', 'TrendCharts');
