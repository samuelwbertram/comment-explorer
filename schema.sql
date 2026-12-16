-- Loads the three tables. The web page and the tests both run this file,
-- with {dir} replaced by where the .csv.gz files are.
CREATE TABLE brands AS
SELECT * FROM read_csv('{dir}brands.csv.gz', header = true, columns = {
  'brand_id': 'INTEGER', 'brand': 'VARCHAR', 'category': 'VARCHAR'});

CREATE TABLE videos AS
SELECT * FROM read_csv('{dir}videos.csv.gz', header = true, columns = {
  'video_id': 'INTEGER', 'brand_id': 'INTEGER', 'channel_type': 'VARCHAR',
  'published_at': 'TIMESTAMP', 'views': 'BIGINT'});

CREATE TABLE comments AS
SELECT * FROM read_csv('{dir}comments.csv.gz', header = true, columns = {
  'comment_id': 'INTEGER', 'video_id': 'INTEGER', 'parent_comment_id': 'INTEGER',
  'posted_at': 'TIMESTAMP', 'text': 'VARCHAR', 'sentiment_score': 'DOUBLE',
  'sentiment_label': 'VARCHAR', 'is_ai_callout': 'BOOLEAN', 'likes': 'INTEGER'});
