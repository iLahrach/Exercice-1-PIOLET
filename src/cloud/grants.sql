-- Apply as the database owner after creating the login roles.
DO $$
DECLARE
 d text := current_database();
BEGIN
 IF d <> 'orders' THEN RAISE EXCEPTION 'Unexpected database'; END IF;
 EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', d);
 EXECUTE format('GRANT CONNECT ON DATABASE %I TO inbox_%s, publish_%s, work_%s', d,d,d,d);
 EXECUTE format('GRANT USAGE ON SCHEMA public TO inbox_%s, publish_%s, work_%s', d,d,d);
 EXECUTE format('GRANT INSERT ON outbox TO inbox_%s',d);
 EXECUTE format('GRANT SELECT(event) ON outbox TO inbox_%s',d);
 EXECUTE format('GRANT SELECT(seq,token,channel,attempts,finished,published,created),UPDATE(published,attempts) ON outbox TO publish_%s',d);
 EXECUTE format('GRANT SELECT,UPDATE(body,finished) ON outbox TO work_%s',d);
 EXECUTE format('GRANT SELECT,INSERT,UPDATE ON events TO work_%s',d);

   GRANT SELECT,UPDATE ON stock TO work_orders;
   GRANT SELECT,INSERT,UPDATE ON quotes,history,sales TO work_orders;
   GRANT SELECT,INSERT,DELETE ON drafts TO work_orders;

END $$;
