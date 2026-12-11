-- 持久化变更说明书
-- 变更: 为 lumina_permission 添加 module_code，将 wealth:app: 权限归入 ai-wealth-advisor-agent。
-- 回滚: 先导出 permission_id 和 module_code，再执行 ALTER TABLE lumina_permission DROP COLUMN module_code。
-- 影响: 其余存量权限和未指定模块的新权限默认归入 lumina，权限编码与角色关联保持原值。

-- MySQL 8.0 的 ADD COLUMN 语法通过检查列是否存在来保护。
SET @permission_module_ddl = (
    SELECT IF(COUNT(*) = 0,
        'ALTER TABLE lumina_permission ADD COLUMN module_code VARCHAR(32) NOT NULL DEFAULT ''lumina'' COMMENT ''所属模块编码''',
        'SELECT 1')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'lumina_permission'
      AND COLUMN_NAME = 'module_code'
);
PREPARE permission_module_stmt FROM @permission_module_ddl;
EXECUTE permission_module_stmt;
DEALLOCATE PREPARE permission_module_stmt;

UPDATE lumina_permission
SET module_code = 'ai-wealth-advisor-agent'
WHERE permission_code LIKE 'wealth:app:%';
