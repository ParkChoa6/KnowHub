-- Local smoke tests only. Fixed content IDs make the fixture reusable across runs.
INSERT INTO users (email, nickname)
SELECT 'feed-fixture@example.invalid', 'KnowHub fixture'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE email = 'feed-fixture@example.invalid');

INSERT IGNORE INTO know_posts (id, creator_id, title, description, status, visible, publish_time)
SELECT 870000000 + seq.n, u.id, CONCAT('KnowHub fixture ', seq.n),
       'Local integration test', 'published', 'public',
       TIMESTAMPADD(SECOND, seq.n, '2025-01-01 00:00:00')
FROM users u
CROSS JOIN (
  SELECT 1 n UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
  UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8
  UNION ALL SELECT 9 UNION ALL SELECT 10 UNION ALL SELECT 11 UNION ALL SELECT 12
) seq
WHERE u.email = 'feed-fixture@example.invalid';
