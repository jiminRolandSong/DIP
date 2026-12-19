# Sourced once by the official MySQL image on an empty synthetic volume.
observer=$(cat /dev/shm/mysql_observer)
runner=$(cat /dev/shm/mysql_lab)
[[ $observer =~ ^[0-9a-f]{64}$ && $runner =~ ^[0-9a-f]{64}$ ]] || exit 1
docker_process_sql <<SQL
CREATE DATABASE lab;
CREATE DATABASE dip_synthetic_marker;
CREATE TABLE dip_synthetic_marker.lab_v2 (id INT PRIMARY KEY);
INSERT INTO dip_synthetic_marker.lab_v2 VALUES (1);
CREATE USER 'observer'@'%' IDENTIFIED BY '$observer' REQUIRE SSL;
GRANT SELECT (EVENT_NAME, COUNT_STAR) ON performance_schema.events_statements_summary_global_by_event_name TO 'observer'@'%';
GRANT SELECT (VARIABLE_NAME, VARIABLE_VALUE) ON performance_schema.global_status TO 'observer'@'%';
GRANT SELECT (SCHEMA_NAME,DIGEST,COUNT_STAR,SUM_TIMER_WAIT,FIRST_SEEN)
 ON performance_schema.events_statements_summary_by_digest TO 'observer'@'%';
CREATE USER 'runner'@'%' IDENTIFIED BY '$runner' REQUIRE SSL;
GRANT CREATE TEMPORARY TABLES ON lab.* TO 'runner'@'%';
GRANT SELECT ON dip_synthetic_marker.lab_v2 TO 'runner'@'%';
SQL
unset observer runner
