SET ROLE migrator;
INSERT INTO tenancy.organization(name) VALUES ('synthetic') RETURNING id AS org \gset
INSERT INTO tenancy.installation(organization_id,label,token_hash)
VALUES (:'org','demo',repeat('a',64)) RETURNING id AS agent,revision \gset
