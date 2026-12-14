-- Empty output means the pinned snapshot meets these expectations.
SELECT 'missing operator profile', name FROM operators WHERE profile IS NULL;
SELECT 'missing effects', name FROM covenants WHERE effects IS NULL;
SELECT 'unexpected empty membership', name FROM covenants
 WHERE name <> '绝技' AND name NOT IN (SELECT covenant FROM membership);
SELECT 'missing route', name FROM maps WHERE routes IS NULL;
SELECT 'missing boss', name FROM bosses WHERE id NOT IN (SELECT id FROM enemies);
SELECT 'income estimate flag', round FROM income WHERE estimated <> (round >= 7);
SELECT 'missing target mode', 'mode count' WHERE
 (SELECT count(*) FROM modes WHERE name IN ('规程等级20','终极模拟')) <> 2;
PRAGMA foreign_key_check;
