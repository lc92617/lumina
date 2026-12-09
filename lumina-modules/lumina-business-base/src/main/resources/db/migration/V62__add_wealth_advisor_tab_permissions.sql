-- 持久化变更说明书
-- 变更: 原地重命名 Wealth Pilot 权限并新增六个工作台 Tab 权限。
-- 回滚: 恢复 Wealth Pilot 的旧编码及菜单类型，删除新增权限前先解除其角色关联。
-- 影响: 保留 Wealth Pilot 的 permission_id 和角色关联，新增六项授权给系统超级管理员，其余角色由管理员分配。

UPDATE lumina_permission
SET permission_code = 'wealth:app:wealth-pilot', permission_type = 3, path = NULL, icon = NULL
WHERE permission_code = 'wealth:app:access';

INSERT IGNORE INTO lumina_permission
    (parent_id, permission_code, permission_name, permission_type)
VALUES
    (0, 'wealth:app:agent', '智能体', 3),
    (0, 'wealth:app:fund-qa', '投顾助手', 3),
    (0, 'wealth:app:wealth-kb', '财富智库', 3),
    (0, 'wealth:app:research', '投研分析', 3),
    (0, 'wealth:app:wealth-advisor', '财富顾问', 3),
    (0, 'wealth:app:fear-greed', '恐贪指数', 3),
    (0, 'wealth:app:wealth-pilot', 'Wealth Pilot', 3);

INSERT IGNORE INTO lumina_role_permission (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM lumina_role r
JOIN lumina_permission p ON p.permission_code IN (
    'wealth:app:agent', 'wealth:app:fund-qa', 'wealth:app:wealth-kb',
    'wealth:app:research', 'wealth:app:wealth-advisor', 'wealth:app:fear-greed'
)
WHERE r.tenant_id = 0 AND r.role_code = 'SUPER_ADMIN';
