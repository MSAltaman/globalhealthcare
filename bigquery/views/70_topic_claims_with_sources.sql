SELECT
  c.topic_id,
  c.section,
  c.claim_id,
  c.statement,
  c.valence,
  c.data_year,
  c.passage_found,
  c.supports,
  s.source_id,
  s.title AS source_title,
  s.publisher,
  s.year AS source_year,
  s.tier,
  s.url,
  s.funding_note
FROM {{topic_claims}} AS c
LEFT JOIN {{topic_sources}} AS s
  ON c.topic_id = s.topic_id AND c.source_id = s.source_id
